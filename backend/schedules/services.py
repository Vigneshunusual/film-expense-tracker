"""
Schedule Module authoritative business logic and calculation service layer.

Responsibilities:
- Tenant-isolated locking and status validation (Production & Schedule).
- Schedule creation with user-defined Day 1..N (shoot_date initially NULL).
- Concurrency-safe sequential schedule_number and day_number assignment.
- Optional Shooting Information management (zero financial side effects).
- Authoritative Python Decimal calculations for all 6 calculation modes,
  including structured MULTI_COMPONENT child records.
- Multi-day Shared Cost allocation preventing double-counting.
- Append-only immutable ScheduleEstimateRevision snapshots.
- Read-only Estimate vs Actual comparison via ScheduleActualExpenseAdapter.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch, Q
from django.db.models.functions import Lower, Trim
from rest_framework.exceptions import NotFound, ValidationError

from budgets.models import DepartmentBudget, DepartmentTemplate
from budgets.services import (
    get_builtin_description_map,
    is_department_identity_active,
    resolve_department_description,
)
from productions.models import Production

from .models import (
    Schedule,
    ScheduleCustomSubcategory,
    ScheduleDayDepartment,
    ScheduleEstimateItem,
    ScheduleEstimateItemComponent,
    ScheduleEstimateRevision,
    ScheduleSharedCost,
    ScheduleSharedCostAllocation,
    ScheduleSubcategory,
    ScheduleSubcategoryTemplate,
    ShootingDay,
    ShootingDayArtist,
    ShootingDayCallSheet,
    ShootingDayEquipmentRequirement,
    ShootingDayLocation,
    ShootingDayScene,
)

ZERO = Decimal("0.00")
MAX_AMOUNT = Decimal("9999999999999999.99")
MAX_QUANTITY = Decimal("9999999999.99")

READ_ONLY_PRODUCTION_STATUSES = frozenset(
    {
        Production.Status.COMPLETED,
        Production.Status.ARCHIVED,
    }
)

RATE_CALCULATION_MODES = frozenset(
    {
        ScheduleEstimateItem.CalculationMode.QUANTITY_RATE,
        ScheduleEstimateItem.CalculationMode.DAYS_RATE,
        ScheduleEstimateItem.CalculationMode.HOURS_RATE,
        ScheduleEstimateItem.CalculationMode.CALL_SHEET_RATE,
    }
)

RATE_MODE_DEFAULT_UNITS = {
    ScheduleEstimateItem.CalculationMode.QUANTITY_RATE: "Nos",
    ScheduleEstimateItem.CalculationMode.DAYS_RATE: "Day",
    ScheduleEstimateItem.CalculationMode.HOURS_RATE: "Hour",
    ScheduleEstimateItem.CalculationMode.CALL_SHEET_RATE: "Call Sheet",
}


# ============================================================
# INTERNAL VALIDATION & EXCEPTION HELPERS
# ============================================================

def _validation_error(message, code="INVALID_SCHEDULE_OPERATION", field=None):
    if field:
        return ValidationError({field: [message]}, code=code)
    return ValidationError({"detail": message}, code=code)


def _to_non_negative_decimal(
    value,
    *,
    field_name="amount",
    max_value=MAX_AMOUNT,
    allow_none=False,
    default_if_blank=None,
):
    if value is None or value == "":
        if default_if_blank is not None:
            return default_if_blank
        if allow_none:
            return None
        raise _validation_error(
            f"{field_name} is required.",
            code="FIELD_REQUIRED",
            field=field_name,
        )

    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise _validation_error(
            f"Enter a valid numeric value for {field_name}.",
            code="INVALID_NUMBER",
            field=field_name,
        )

    if not dec.is_finite():
        raise _validation_error(
            f"{field_name} must be a finite number.",
            code="INVALID_NUMBER",
            field=field_name,
        )

    if dec < ZERO:
        raise _validation_error(
            f"{field_name} cannot be negative.",
            code="NEGATIVE_VALUE",
            field=field_name,
        )

    if dec > max_value:
        raise _validation_error(
            f"{field_name} cannot exceed {max_value}.",
            code="VALUE_TOO_LARGE",
            field=field_name,
        )

    if dec.as_tuple().exponent < -2:
        raise _validation_error(
            f"{field_name} cannot have more than 2 decimal places.",
            code="INVALID_DECIMAL_PRECISION",
            field=field_name,
        )

    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _get_unique_violation_constraint(exc):
    cause = getattr(exc, "__cause__", None)
    pgcode = getattr(cause, "pgcode", None) or getattr(cause, "sqlstate", None)
    if pgcode != "23505":
        return None
    diag = getattr(cause, "diag", None)
    return getattr(diag, "constraint_name", None) if diag else None


def _normalized_name(value):
    return (value or "").strip().lower()


# ============================================================
# TENANT ISOLATION & LOCKING HELPERS
# ============================================================

def _get_production_or_404(production_id, organization, *, lock=False):
    qs = Production.objects.filter(pk=production_id, organization=organization)
    if lock:
        qs = qs.select_for_update()
    production = qs.first()
    if production is None:
        raise NotFound("Production not found.")
    return production


def _lock_writable_production(production_id, organization):
    production = _get_production_or_404(
        production_id,
        organization,
        lock=True,
    )
    if production.status == Production.Status.ARCHIVED:
        raise _validation_error(
            "Archived productions are read-only. Restore the production before "
            "modifying its schedules.",
            code="ARCHIVED_READ_ONLY",
        )
    if production.status == Production.Status.COMPLETED:
        raise _validation_error(
            "Completed productions are read-only and their schedules cannot be "
            "modified.",
            code="COMPLETED_READ_ONLY",
        )
    return production


def _get_schedule_or_404(production, schedule_id, *, lock=False):
    qs = Schedule.objects.filter(pk=schedule_id, production=production)
    if lock:
        qs = qs.select_for_update()
    schedule = qs.first()
    if schedule is None:
        raise NotFound("Schedule not found in this production.")
    return schedule


def _lock_writable_schedule(
    production_id,
    schedule_id,
    organization,
    *,
    allow_completed_metadata=False,
):
    production = _lock_writable_production(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id, lock=True)

    if schedule.status == Schedule.Status.ARCHIVED:
        raise _validation_error(
            "Archived schedules are read-only. Restore the schedule before modifying it.",
            code="SCHEDULE_ARCHIVED_READ_ONLY",
        )
    if (
        schedule.status == Schedule.Status.COMPLETED
        and not allow_completed_metadata
    ):
        raise _validation_error(
            "Completed schedules are read-only. Reopen the schedule status before "
            "editing days or estimates.",
            code="SCHEDULE_COMPLETED_READ_ONLY",
        )
    return production, schedule


def _get_shooting_day_or_404(schedule, day_id, *, lock=False):
    qs = ShootingDay.objects.filter(pk=day_id, schedule=schedule)
    if lock:
        qs = qs.select_for_update()
    day = qs.first()
    if day is None:
        raise NotFound("Shooting day not found in this schedule.")
    return day


def _ensure_day_writable(day):
    if day.status == ShootingDay.Status.CANCELLED:
        raise _validation_error(
            f"Day {day.day_number} is cancelled and read-only. Restore the day "
            f"status before editing shooting info or estimates.",
            code="CANCELLED_DAY_READ_ONLY",
        )


def _get_day_department_or_404(shooting_day, day_dept_id, *, lock=False):
    qs = (
        ScheduleDayDepartment.objects.filter(
            pk=day_dept_id,
            shooting_day=shooting_day,
        )
        .select_related("department_budget__custom_department__department_template")
    )
    if lock:
        qs = qs.select_for_update(of=("self",))
    day_dept = qs.first()
    if day_dept is None:
        raise NotFound("Department not found on this shooting day.")
    return day_dept


# ============================================================
# CALCULATION ENGINE & SNAPSHOT HELPERS
# ============================================================

def _compute_single_mode_base(
    mode,
    *,
    quantity=None,
    unit="",
    rate=None,
    fixed_amount=None,
    allow_zero_fixed_default=False,
):
    if mode == ScheduleEstimateItem.CalculationMode.FIXED:
        parsed_fixed = _to_non_negative_decimal(
            fixed_amount,
            field_name="fixed_amount",
            default_if_blank=ZERO if allow_zero_fixed_default else None,
        )
        return {
            "quantity": None,
            "unit": (unit or "").strip() or "Fixed",
            "rate": None,
            "fixed_amount": parsed_fixed,
            "base_amount": parsed_fixed,
        }

    if mode in RATE_CALCULATION_MODES:
        parsed_qty = _to_non_negative_decimal(
            quantity,
            field_name="quantity",
            max_value=MAX_QUANTITY,
        )
        parsed_rate = _to_non_negative_decimal(
            rate,
            field_name="rate",
            max_value=MAX_AMOUNT,
        )
        base_amount = (parsed_qty * parsed_rate).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if base_amount > MAX_AMOUNT:
            raise _validation_error(
                f"Calculated amount cannot exceed {MAX_AMOUNT}.",
                code="VALUE_TOO_LARGE",
                field="rate",
            )
        resolved_unit = (unit or "").strip() or RATE_MODE_DEFAULT_UNITS[mode]
        return {
            "quantity": parsed_qty,
            "unit": resolved_unit,
            "rate": parsed_rate,
            "fixed_amount": None,
            "base_amount": base_amount,
        }

    raise _validation_error(
        f"Unsupported calculation mode: {mode}.",
        code="INVALID_CALCULATION_MODE",
        field="calculation_mode",
    )


def compute_estimate_item_amounts(payload):
    """
    Validate inputs and compute authoritative Decimal amounts for all 6
    estimate calculation modes, returning normalized fields + component rows.
    """
    mode = payload.get("calculation_mode")
    raw_components = payload.get("components") or []

    if mode != ScheduleEstimateItem.CalculationMode.MULTI_COMPONENT:
        if raw_components:
            raise _validation_error(
                "Additional components are only allowed when calculation_mode is "
                "MULTI_COMPONENT.",
                code="COMPONENTS_NOT_ALLOWED",
                field="components",
            )
        base = _compute_single_mode_base(
            mode,
            quantity=payload.get("quantity"),
            unit=payload.get("unit", ""),
            rate=payload.get("rate"),
            fixed_amount=payload.get("fixed_amount"),
            allow_zero_fixed_default=False,
        )
        return {
            "calculation_mode": mode,
            "base_mode": None,
            **base,
            "components_total": ZERO,
            "estimated_amount": base["base_amount"],
            "components": [],
        }

    # MULTI_COMPONENT calculation mode
    base_mode = payload.get("base_mode") or ScheduleEstimateItem.BaseMode.FIXED
    valid_base_modes = {c[0] for c in ScheduleEstimateItem.BaseMode.choices}
    if base_mode not in valid_base_modes:
        raise _validation_error(
            f"Unsupported base_mode: {base_mode}.",
            code="INVALID_BASE_MODE",
            field="base_mode",
        )

    if not raw_components:
        raise _validation_error(
            "MULTI_COMPONENT items require at least one structured component.",
            code="COMPONENTS_REQUIRED",
            field="components",
        )

    base = _compute_single_mode_base(
        base_mode,
        quantity=payload.get("quantity"),
        unit=payload.get("unit", ""),
        rate=payload.get("rate"),
        fixed_amount=payload.get("fixed_amount"),
        allow_zero_fixed_default=True,
    )

    valid_comp_types = {
        c[0] for c in ScheduleEstimateItemComponent.ComponentType.choices
    }
    normalized_components = []
    components_total = ZERO

    for idx, comp in enumerate(raw_components, start=1):
        comp_type = (
            comp.get("component_type")
            or ScheduleEstimateItemComponent.ComponentType.OTHER
        )
        if comp_type not in valid_comp_types:
            raise _validation_error(
                f"Invalid component_type: {comp_type}.",
                code="INVALID_COMPONENT_TYPE",
                field="components",
            )

        label = (comp.get("label") or "").strip()
        if not label:
            raise _validation_error(
                "Each component must have a label.",
                code="COMPONENT_LABEL_REQUIRED",
                field="components",
            )

        amount = _to_non_negative_decimal(
            comp.get("amount"),
            field_name="component amount",
        )
        components_total = (components_total + amount).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if components_total > MAX_AMOUNT:
            raise _validation_error(
                f"Components total cannot exceed {MAX_AMOUNT}.",
                code="VALUE_TOO_LARGE",
                field="components",
            )

        normalized_components.append(
            {
                "component_type": comp_type,
                "label": label,
                "amount": amount,
                "sort_order": comp.get("sort_order") or idx * 10,
            }
        )

    estimated_amount = (base["base_amount"] + components_total).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    if estimated_amount > MAX_AMOUNT:
        raise _validation_error(
            f"Estimated amount cannot exceed {MAX_AMOUNT}.",
            code="VALUE_TOO_LARGE",
            field="estimated_amount",
        )

    return {
        "calculation_mode": ScheduleEstimateItem.CalculationMode.MULTI_COMPONENT,
        "base_mode": base_mode,
        **base,
        "components_total": components_total,
        "estimated_amount": estimated_amount,
        "components": normalized_components,
    }


def build_estimate_item_snapshot(item):
    """Capture full calculation inputs and components for immutable revision history."""
    components = [
        {
            "component_type": comp.component_type,
            "label": comp.label,
            "amount": str(comp.amount),
            "sort_order": comp.sort_order,
        }
        for comp in item.components.order_by("sort_order", "id")
    ]
    return {
        "item_name": item.item_name,
        "group_label": item.group_label,
        "calculation_mode": item.calculation_mode,
        "base_mode": item.base_mode,
        "quantity": str(item.quantity) if item.quantity is not None else None,
        "unit": item.unit,
        "rate": str(item.rate) if item.rate is not None else None,
        "fixed_amount": str(item.fixed_amount) if item.fixed_amount is not None else None,
        "base_amount": str(item.base_amount),
        "components": components,
        "components_total": str(item.components_total),
        "estimated_amount": str(item.estimated_amount),
        "notes": item.notes,
    }


def _next_revision_number(*, estimate_item=None, schedule=None):
    if estimate_item is not None:
        current = ScheduleEstimateRevision.objects.filter(
            estimate_item=estimate_item
        ).aggregate(max_rev=Max("revision_number"))["max_rev"]
        return (current or 0) + 1

    if schedule is not None:
        current = ScheduleEstimateRevision.objects.filter(
            schedule=schedule,
            estimate_item__isnull=True,
        ).aggregate(max_rev=Max("revision_number"))["max_rev"]
        return (current or 0) + 1

    return 1


def create_estimate_revision(
    *,
    production,
    schedule,
    shooting_day=None,
    day_department=None,
    estimate_item=None,
    department_name="",
    subcategory_name="",
    item_name="",
    action_type,
    previous_amount=None,
    new_amount=None,
    previous_state=None,
    new_state=None,
    reason="",
    changed_by=None,
):
    rev_num = _next_revision_number(
        estimate_item=estimate_item,
        schedule=schedule,
    )
    return ScheduleEstimateRevision.objects.create(
        production=production,
        schedule=schedule,
        shooting_day=shooting_day,
        day_department=day_department,
        estimate_item=estimate_item,
        estimate_item_id_snapshot=(estimate_item.pk if estimate_item is not None else None),
        department_name_snapshot=department_name,
        subcategory_name_snapshot=subcategory_name,
        item_name_snapshot=item_name,
        revision_number=rev_num,
        action_type=action_type,
        previous_amount=previous_amount,
        new_amount=new_amount,
        previous_state=previous_state,
        new_state=new_state,
        reason=(reason or "").strip(),
        changed_by=changed_by,
    )


# ============================================================
# LIBRARY & AVAILABLE PRODUCTION DEPARTMENTS (FROM BUDGET)
# ============================================================

def get_schedule_library(department_template_id=None):
    """
    Return active global DepartmentTemplates with nested ScheduleSubcategoryTemplates.
    Optionally filtered to a single department_template_id.
    """
    subcat_qs = ScheduleSubcategoryTemplate.objects.filter(
        is_active=True
    ).order_by("sort_order", "name")

    dept_qs = DepartmentTemplate.objects.filter(is_active=True)
    if department_template_id is not None:
        dept_qs = dept_qs.filter(pk=department_template_id)

    departments = list(
        dept_qs.prefetch_related(
            Prefetch("schedule_subcategory_templates", queryset=subcat_qs)
        ).order_by("sort_order", "name")
    )

    return [
        {
            "id": dept.id,
            "name": dept.name,
            "code": dept.code,
            "description": dept.description,
            "sort_order": dept.sort_order,
            "subcategories": [
                {
                    "id": sub.id,
                    "department_template_id": dept.id,
                    "name": sub.name,
                    "code": sub.code,
                    "default_unit": sub.default_unit,
                    "description": sub.description,
                    "sort_order": sub.sort_order,
                }
                for sub in dept.schedule_subcategory_templates.all()
            ],
        }
        for dept in departments
    ]


def _is_schedule_department_budget_active(dept_budget):
    if dept_budget is None or not dept_budget.is_active:
        return False
    return is_department_identity_active(dept_budget.custom_department)


def _ensure_department_budget_active_for_schedule_write(
    dept_budget,
    *,
    field="day_department_id",
):
    if not _is_schedule_department_budget_active(dept_budget):
        dept_label = dept_budget.name if dept_budget is not None else "Department"
        raise _validation_error(
            f'"{dept_label}" is inactive in Budget and cannot be modified or reused in Schedule. Restore it in Budget first.',
            code="INACTIVE_DEPARTMENT",
            field=field,
        )


def _active_schedule_department_budgets_qs(production):
    """
    Return DepartmentBudget rows eligible for new Schedule operations:
    allocation is active, production matches, and underlying department identity
    (custom ProductionCustomDepartment or global DepartmentTemplate) is active.
    """
    return (
        DepartmentBudget.objects.filter(
            production=production,
            is_active=True,
            custom_department__is_active=True,
        )
        .filter(
            Q(custom_department__department_template__isnull=True)
            | Q(custom_department__department_template__is_active=True)
        )
        .select_related("custom_department__department_template")
    )


def list_available_schedule_departments(production_id, organization):
    """
    Retrieve all active production departments (built-in and custom) from
    budgets.DepartmentBudget without reading or modifying allocated_amount.
    Excludes departments whose underlying identity has been deactivated.
    """
    production = _get_production_or_404(production_id, organization)
    dept_budgets = list(
        _active_schedule_department_budgets_qs(production).order_by(
            "sort_order", "id"
        )
    )
    dept_budgets.sort(
        key=lambda dept: (dept.sort_order, (dept.name or "").lower(), dept.id)
    )
    return [
        {
            "id": dept.id,
            "department_budget_id": dept.id,
            "production_id": dept.production_id,
            "department_template_id": dept.department_template_id,
            "is_custom": dept.department_template_id is None,
            "name": dept.name,
            "code": dept.code,
            "description": resolve_department_description(dept),
            "sort_order": dept.sort_order,
        }
        for dept in dept_budgets
    ]


# ============================================================
# PRODUCTION CUSTOM SUBCATEGORY LIBRARY
# ============================================================

def _serialize_custom_subcategory(custom_subcat):
    dept_budget = custom_subcat.department_budget
    return {
        "id": custom_subcat.id,
        "production_id": custom_subcat.production_id,
        "department_budget_id": custom_subcat.department_budget_id,
        "department_name": dept_budget.name,
        "department_template_id": dept_budget.department_template_id,
        "name": custom_subcat.name,
        "code": custom_subcat.code,
        "is_active": custom_subcat.is_active,
        "sort_order": custom_subcat.sort_order,
        "created_at": custom_subcat.created_at,
        "updated_at": custom_subcat.updated_at,
    }


def list_production_custom_subcategories(
    production_id,
    organization,
    *,
    department_budget_id=None,
    include_inactive=False,
):
    """
    List production-scoped reusable custom subcategories, optionally filtered
    to one active Budget department of that production.
    """
    production = _get_production_or_404(production_id, organization)
    qs = ScheduleCustomSubcategory.objects.filter(
        production=production,
    ).select_related("department_budget__custom_department__department_template")

    if not include_inactive:
        qs = qs.filter(is_active=True)

    if department_budget_id is not None:
        dept_budget = DepartmentBudget.objects.filter(
            pk=department_budget_id,
            production=production,
        ).first()
        if dept_budget is None:
            raise NotFound("Budget department not found in this production.")
        qs = qs.filter(department_budget=dept_budget)

    return [
        _serialize_custom_subcategory(csub)
        for csub in qs.order_by("department_budget__sort_order", "sort_order", "name", "id")
    ]


def _ensure_no_builtin_subcategory_collision(department_budget, cleaned_name):
    if department_budget.department_template_id is None:
        return
    norm = _normalized_name(cleaned_name)
    if (
        ScheduleSubcategoryTemplate.objects.filter(
            department_template_id=department_budget.department_template_id,
            is_active=True,
        )
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=norm)
        .exists()
    ):
        raise _validation_error(
            f'"{cleaned_name}" is already a built-in subcategory for {department_budget.name}.',
            code="DUPLICATE_SUBCATEGORY_TEMPLATE",
            field="name",
        )


def _get_or_create_custom_subcategory_locked(
    production,
    department_budget,
    name,
    *,
    sort_order=None,
    user=None,
):
    cleaned_name = (name or "").strip()
    if not cleaned_name:
        raise _validation_error(
            "Subcategory name is required.",
            code="SUBCATEGORY_NAME_REQUIRED",
            field="name",
        )

    _ensure_no_builtin_subcategory_collision(department_budget, cleaned_name)

    norm = _normalized_name(cleaned_name)
    existing = (
        ScheduleCustomSubcategory.objects.select_for_update()
        .filter(
            production=production,
            department_budget=department_budget,
        )
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=norm)
        .first()
    )
    if existing is not None:
        update_fields = []
        if not existing.is_active:
            existing.is_active = True
            update_fields.append("is_active")
        if sort_order is not None and existing.sort_order != sort_order:
            existing.sort_order = sort_order
            update_fields.append("sort_order")
        if update_fields:
            update_fields.append("updated_at")
            existing.save(update_fields=update_fields)
        return existing, False

    resolved_sort = sort_order
    if resolved_sort is None:
        max_order = (
            ScheduleCustomSubcategory.objects.filter(
                production=production,
                department_budget=department_budget,
            ).aggregate(m=Max("sort_order"))["m"]
            or 200
        )
        resolved_sort = max_order + 10

    obj = ScheduleCustomSubcategory.objects.create(
        production=production,
        department_budget=department_budget,
        name=cleaned_name,
        code="",
        is_active=True,
        sort_order=resolved_sort,
        created_by=user,
    )
    return obj, True


@transaction.atomic
def create_production_custom_subcategory(
    production_id,
    organization,
    *,
    department_budget_id,
    name,
    sort_order=None,
    user=None,
):
    """
    Create (or reactivate) a production-level reusable custom subcategory under
    an active DepartmentBudget of the current production.
    """
    production = _lock_writable_production(production_id, organization)
    dept_budget = (
        _active_schedule_department_budgets_qs(production)
        .filter(pk=department_budget_id)
        .first()
    )
    if dept_budget is None:
        raise _validation_error(
            "Selected Budget department was not found or is inactive in this production.",
            code="DEPARTMENT_BUDGET_NOT_FOUND",
            field="department_budget_id",
        )

    cleaned_name = (name or "").strip()
    if not cleaned_name:
        raise _validation_error(
            "Custom subcategory name is required.",
            code="SUBCATEGORY_NAME_REQUIRED",
            field="name",
        )

    existing_active = (
        ScheduleCustomSubcategory.objects.select_for_update()
        .filter(
            production=production,
            department_budget=dept_budget,
            is_active=True,
        )
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=_normalized_name(cleaned_name))
        .first()
    )
    if existing_active is not None:
        raise _validation_error(
            f'Custom subcategory "{cleaned_name}" already exists for '
            f'{dept_budget.name} in this production.',
            code="DUPLICATE_CUSTOM_SUBCATEGORY",
            field="name",
        )

    obj, _ = _get_or_create_custom_subcategory_locked(
        production,
        dept_budget,
        cleaned_name,
        sort_order=sort_order,
        user=user,
    )
    return _serialize_custom_subcategory(obj)


@transaction.atomic
def update_production_custom_subcategory(
    production_id,
    custom_subcat_id,
    organization,
    *,
    name=None,
    is_active=None,
    sort_order=None,
):
    production = _lock_writable_production(production_id, organization)
    obj = (
        ScheduleCustomSubcategory.objects.select_for_update(of=("self",))
        .select_related("department_budget__custom_department__department_template")
        .filter(pk=custom_subcat_id, production=production)
        .first()
    )
    if obj is None:
        raise NotFound("Custom subcategory not found in this production.")

    if name is not None or sort_order is not None or is_active is True:
        _ensure_department_budget_active_for_schedule_write(
            obj.department_budget,
            field="department_budget_id",
        )

    update_fields = ["updated_at"]
    if name is not None:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise _validation_error(
                "Custom subcategory name is required.",
                code="SUBCATEGORY_NAME_REQUIRED",
                field="name",
            )
        _ensure_no_builtin_subcategory_collision(obj.department_budget, cleaned_name)
        if (
            ScheduleCustomSubcategory.objects.filter(
                production=production,
                department_budget=obj.department_budget,
            )
            .exclude(pk=obj.pk)
            .annotate(norm=Lower(Trim("name")))
            .filter(norm=_normalized_name(cleaned_name))
            .exists()
        ):
            raise _validation_error(
                f'Custom subcategory "{cleaned_name}" already exists for '
                f"{obj.department_budget.name}.",
                code="DUPLICATE_CUSTOM_SUBCATEGORY",
                field="name",
            )
        obj.name = cleaned_name
        update_fields.append("name")

    if is_active is not None:
        obj.is_active = bool(is_active)
        update_fields.append("is_active")

    if sort_order is not None:
        obj.sort_order = sort_order
        update_fields.append("sort_order")

    obj.save(update_fields=update_fields)
    if name is not None:
        for linked_sub in ScheduleSubcategory.objects.filter(custom_subcategory=obj):
            if not (
                ScheduleSubcategory.objects.filter(day_department=linked_sub.day_department)
                .exclude(pk=linked_sub.pk)
                .annotate(norm=Lower(Trim("name")))
                .filter(norm=_normalized_name(obj.name))
                .exists()
            ):
                linked_sub.name = obj.name
                linked_sub.save(update_fields=["name", "updated_at"])

    return _serialize_custom_subcategory(obj)


@transaction.atomic
def delete_production_custom_subcategory(
    production_id,
    custom_subcat_id,
    organization,
):
    production = _lock_writable_production(production_id, organization)
    obj = (
        ScheduleCustomSubcategory.objects.select_for_update()
        .filter(pk=custom_subcat_id, production=production)
        .first()
    )
    if obj is None:
        raise NotFound("Custom subcategory not found in this production.")

    if obj.schedule_subcategories.exists() or obj.schedule_shared_costs.exists():
        raise _validation_error(
            f'Cannot delete custom subcategory "{obj.name}" because it is currently '
            f"used in one or more shooting days or shared costs. Deactivate it instead.",
            code="CUSTOM_SUBCATEGORY_IN_USE",
        )
    obj.delete()


# ============================================================
# SCHEDULE TOTALS & QUERIES
# ============================================================

def _load_schedule_tree(schedule):
    """Load days -> day_departments -> subcategories -> active items efficiently."""
    active_items_qs = (
        ScheduleEstimateItem.objects.filter(is_active=True)
        .prefetch_related("components")
        .select_related("shared_cost_allocation__shared_cost")
        .order_by("sort_order", "id")
    )
    subcats_qs = ScheduleSubcategory.objects.prefetch_related(
        Prefetch("items", queryset=active_items_qs)
    ).order_by("sort_order", "name", "id")
    day_depts_qs = (
        ScheduleDayDepartment.objects.select_related(
            "department_budget__custom_department__department_template",
        )
        .prefetch_related(Prefetch("subcategories", queryset=subcats_qs))
        .order_by("sort_order", "name", "id")
    )
    return list(
        ShootingDay.objects.filter(schedule=schedule)
        .prefetch_related(Prefetch("day_departments", queryset=day_depts_qs))
        .order_by("day_number", "id")
    )


def _compute_schedule_metrics(schedule):
    days = _load_schedule_tree(schedule)

    day_summaries = []
    dept_rollup = {}
    active_total = ZERO
    cancelled_total = ZERO
    assigned_dates = []

    for day in days:
        day_total = ZERO
        dept_count = 0

        for day_dept in day.day_departments.all():
            dept_count += 1
            dept_total = ZERO
            for sub in day_dept.subcategories.all():
                for item in sub.items.all():
                    dept_total += item.estimated_amount

            day_total += dept_total

            if day.status != ShootingDay.Status.CANCELLED:
                dept_budget = day_dept.department_budget
                dept_key = f"DB:{dept_budget.id}"
                entry = dept_rollup.setdefault(
                    dept_key,
                    {
                        "department_key": dept_key,
                        "department_budget_id": dept_budget.id,
                        "department_template_id": dept_budget.department_template_id,
                        "is_custom": dept_budget.department_template_id is None,
                        "name": day_dept.name,
                        "code": day_dept.code,
                        "sort_order": day_dept.sort_order,
                        "estimated_total": ZERO,
                        "day_count": 0,
                    },
                )
                entry["estimated_total"] += dept_total
                entry["day_count"] += 1

        if day.shoot_date is not None:
            assigned_dates.append(day.shoot_date)

        if day.status == ShootingDay.Status.CANCELLED:
            cancelled_total += day_total
        else:
            active_total += day_total

        day_summaries.append(
            {
                "id": day.id,
                "day_number": day.day_number,
                "is_extension": day.is_extension,
                "shoot_date": day.shoot_date,
                "status": day.status,
                "notes": day.notes,
                "department_count": dept_count,
                "estimated_total": day_total,
                "updated_at": day.updated_at,
            }
        )

    dept_summary_list = sorted(
        dept_rollup.values(),
        key=lambda d: (d["sort_order"], d["name"].lower()),
    )

    return {
        "shooting_days_count": len(days),
        "extension_days_count": sum(1 for d in days if d.is_extension),
        "scheduled_dates_count": len(assigned_dates),
        "date_range_start": min(assigned_dates) if assigned_dates else None,
        "date_range_end": max(assigned_dates) if assigned_dates else None,
        "estimated_total": active_total,
        "cancelled_historical_total": cancelled_total,
        "days": day_summaries,
        "summary_by_department": dept_summary_list,
    }


def _serialize_schedule_summary(schedule, metrics):
    return {
        "id": schedule.id,
        "production_id": schedule.production_id,
        "schedule_number": schedule.schedule_number,
        "name": schedule.name,
        "status": schedule.status,
        "notes": schedule.notes,
        "shooting_days_count": metrics["shooting_days_count"],
        "extension_days_count": metrics["extension_days_count"],
        "scheduled_dates_count": metrics["scheduled_dates_count"],
        "date_range_start": metrics["date_range_start"],
        "date_range_end": metrics["date_range_end"],
        "estimated_total": metrics["estimated_total"],
        "cancelled_historical_total": metrics["cancelled_historical_total"],
        "created_at": schedule.created_at,
        "updated_at": schedule.updated_at,
    }


def list_production_schedules(
    production_id,
    organization,
    *,
    include_archived=False,
):
    production = _get_production_or_404(production_id, organization)
    qs = Schedule.objects.filter(production=production)
    if not include_archived:
        qs = qs.exclude(status=Schedule.Status.ARCHIVED)

    schedules = list(qs.order_by("schedule_number", "id"))
    result = []
    for sched in schedules:
        metrics = _compute_schedule_metrics(sched)
        result.append(_serialize_schedule_summary(sched, metrics))

    return {
        "production_id": production.id,
        "production_name": production.name,
        "production_code": production.code,
        "production_status": production.status,
        "is_read_only": production.status in READ_ONLY_PRODUCTION_STATUSES,
        "schedules": result,
    }


def get_schedule_detail(production_id, schedule_id, organization):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    metrics = _compute_schedule_metrics(schedule)
    shared_costs = list_shared_costs(production_id, schedule_id, organization)

    is_schedule_read_only = schedule.status in {
        Schedule.Status.COMPLETED,
        Schedule.Status.ARCHIVED,
    }

    payload = _serialize_schedule_summary(schedule, metrics)
    payload.update(
        {
            "production_name": production.name,
            "production_code": production.code,
            "production_status": production.status,
            "is_read_only": (
                production.status in READ_ONLY_PRODUCTION_STATUSES
                or is_schedule_read_only
            ),
            "days": metrics["days"],
            "summary_by_department": metrics["summary_by_department"],
            "shared_costs_count": len(shared_costs),
        }
    )
    return payload


@transaction.atomic
def create_schedule(
    production_id,
    organization,
    *,
    name,
    planned_days_count=7,
    status=Schedule.Status.PLANNED,
    notes="",
    user=None,
):
    """
    Create a Schedule under an exclusive Production lock and generate
    Day 1 through Day N with shoot_date=None.
    """
    production = _lock_writable_production(production_id, organization)

    cleaned_name = (name or "").strip()
    if not cleaned_name:
        raise _validation_error(
            "Schedule name is required.",
            code="NAME_REQUIRED",
            field="name",
        )

    if planned_days_count is None or planned_days_count < 1:
        raise _validation_error(
            "Number of shooting days must be at least 1.",
            code="INVALID_DAY_COUNT",
            field="planned_days_count",
        )

    if planned_days_count > 365:
        raise _validation_error(
            "Number of shooting days cannot exceed 365 in a single creation.",
            code="DAY_COUNT_TOO_LARGE",
            field="planned_days_count",
        )

    if status == Schedule.Status.ARCHIVED:
        raise _validation_error(
            "Cannot create a schedule directly in ARCHIVED status.",
            code="INVALID_INITIAL_STATUS",
            field="status",
        )

    if (
        Schedule.objects.filter(production=production)
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=_normalized_name(cleaned_name))
        .exists()
    ):
        raise _validation_error(
            f'A schedule named "{cleaned_name}" already exists in this production.',
            code="DUPLICATE_SCHEDULE_NAME",
            field="name",
        )

    max_num = (
        Schedule.objects.filter(production=production).aggregate(
            max_num=Max("schedule_number")
        )["max_num"]
        or 0
    )

    try:
        with transaction.atomic():
            schedule = Schedule.objects.create(
                production=production,
                schedule_number=max_num + 1,
                name=cleaned_name,
                status=status,
                notes=(notes or "").strip(),
                created_by=user,
                updated_by=user,
            )
    except IntegrityError as exc:
        if _get_unique_violation_constraint(exc) == "unique_schedule_name_ci":
            raise _validation_error(
                f'A schedule named "{cleaned_name}" already exists in this production.',
                code="DUPLICATE_SCHEDULE_NAME",
                field="name",
            ) from exc
        raise

    ShootingDay.objects.bulk_create(
        [
            ShootingDay(
                schedule=schedule,
                day_number=day_num,
                is_extension=False,
                shoot_date=None,
                status=ShootingDay.Status.PLANNED,
            )
            for day_num in range(1, planned_days_count + 1)
        ]
    )

    return get_schedule_detail(production.id, schedule.id, organization)


@transaction.atomic
def update_schedule(
    production_id,
    schedule_id,
    organization,
    *,
    name=None,
    status=None,
    notes=None,
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
        allow_completed_metadata=True,
    )

    update_fields = ["updated_at", "updated_by"]
    schedule.updated_by = user

    if name is not None:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise _validation_error(
                "Schedule name is required.",
                code="NAME_REQUIRED",
                field="name",
            )
        if (
            Schedule.objects.filter(production=production)
            .exclude(pk=schedule.pk)
            .annotate(norm=Lower(Trim("name")))
            .filter(norm=_normalized_name(cleaned_name))
            .exists()
        ):
            raise _validation_error(
                f'A schedule named "{cleaned_name}" already exists in this production.',
                code="DUPLICATE_SCHEDULE_NAME",
                field="name",
            )
        schedule.name = cleaned_name
        update_fields.append("name")

    if status is not None:
        if status == Schedule.Status.ARCHIVED:
            raise _validation_error(
                "Use the archive endpoint to archive a schedule.",
                code="USE_ARCHIVE_ENDPOINT",
                field="status",
            )
        schedule.status = status
        update_fields.append("status")

    if notes is not None:
        schedule.notes = notes.strip()
        update_fields.append("notes")

    schedule.save(update_fields=update_fields)
    return get_schedule_detail(production.id, schedule.id, organization)


@transaction.atomic
def archive_schedule(production_id, schedule_id, organization, *, user=None):
    production = _lock_writable_production(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id, lock=True)

    if schedule.status == Schedule.Status.ARCHIVED:
        raise _validation_error(
            "Schedule is already archived.",
            code="ALREADY_ARCHIVED",
        )

    schedule.status = Schedule.Status.ARCHIVED
    schedule.updated_by = user
    schedule.save(update_fields=["status", "updated_by", "updated_at"])
    return get_schedule_detail(production.id, schedule.id, organization)


@transaction.atomic
def restore_schedule(production_id, schedule_id, organization, *, user=None):
    production = _lock_writable_production(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id, lock=True)

    if schedule.status != Schedule.Status.ARCHIVED:
        raise _validation_error(
            "Only archived schedules can be restored.",
            code="NOT_ARCHIVED",
        )

    schedule.status = Schedule.Status.PLANNED
    schedule.updated_by = user
    schedule.save(update_fields=["status", "updated_by", "updated_at"])
    return get_schedule_detail(production.id, schedule.id, organization)


@transaction.atomic
def delete_schedule(production_id, schedule_id, organization):
    """
    Safely delete a Schedule only when it is DRAFT/PLANNED and has no estimate
    items, shared costs, or revision history. Otherwise require archiving.
    """
    production = _lock_writable_production(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id, lock=True)

    if schedule.status not in {Schedule.Status.DRAFT, Schedule.Status.PLANNED}:
        raise _validation_error(
            "Only draft or planned schedules can be deleted. Archive this "
            "schedule instead.",
            code="SCHEDULE_DELETE_FORBIDDEN",
        )

    has_financials = (
        ScheduleEstimateItem.objects.filter(
            subcategory__day_department__shooting_day__schedule=schedule
        ).exists()
        or schedule.shared_costs.exists()
        or schedule.estimate_revisions.exists()
    )
    if has_financials:
        raise _validation_error(
            "Cannot delete a schedule with estimates, shared costs, or revision "
            "history. Archive it instead.",
            code="SCHEDULE_HAS_FINANCIAL_HISTORY",
        )

    schedule.shooting_days.all().delete()
    schedule.delete()


# ============================================================
# SHOOTING DAYS & EXTENSION DAYS
# ============================================================

def _copy_day_structure(source_day, target_day, *, include_amounts=False, user=None):
    """
    Copy non-shared departments, subcategories, and item structure from source_day
    into target_day. Amounts default to 0.00 unless include_amounts=True.
    """
    source_depts = (
        ScheduleDayDepartment.objects.filter(shooting_day=source_day)
        .select_related("department_budget__custom_department__department_template")
        .prefetch_related(
            Prefetch(
                "subcategories",
                queryset=ScheduleSubcategory.objects.prefetch_related(
                    Prefetch(
                        "items",
                        queryset=ScheduleEstimateItem.objects.filter(
                            is_active=True,
                            shared_cost_allocation__isnull=True,
                        ).prefetch_related("components"),
                    )
                ),
            )
        )
        .order_by("sort_order", "id")
    )

    production = target_day.schedule.production
    schedule = target_day.schedule

    for src_dept in source_depts:
        if not _is_schedule_department_budget_active(src_dept.department_budget):
            continue
        dst_dept = ScheduleDayDepartment.objects.create(
            shooting_day=target_day,
            department_budget=src_dept.department_budget,
            name=src_dept.name,
            code=src_dept.code,
            sort_order=src_dept.sort_order,
            notes=src_dept.notes,
        )
        for src_sub in src_dept.subcategories.all():
            dst_sub = ScheduleSubcategory.objects.create(
                day_department=dst_dept,
                subcategory_template=src_sub.subcategory_template,
                custom_subcategory=src_sub.custom_subcategory,
                name=src_sub.name,
                code=src_sub.code,
                sort_order=src_sub.sort_order,
            )
            for src_item in src_sub.items.all():
                if include_amounts:
                    qty = src_item.quantity
                    rate = src_item.rate
                    fixed_amt = src_item.fixed_amount
                    base_amt = src_item.base_amount
                    comps_total = src_item.components_total
                    est_amt = src_item.estimated_amount
                else:
                    qty = src_item.quantity
                    rate = ZERO if src_item.rate is not None else None
                    fixed_amt = ZERO if src_item.fixed_amount is not None else None
                    base_amt = ZERO
                    comps_total = ZERO
                    est_amt = ZERO

                dst_item = ScheduleEstimateItem.objects.create(
                    subcategory=dst_sub,
                    item_name=src_item.item_name,
                    group_label=src_item.group_label,
                    calculation_mode=src_item.calculation_mode,
                    base_mode=src_item.base_mode,
                    quantity=qty,
                    unit=src_item.unit,
                    rate=rate,
                    fixed_amount=fixed_amt,
                    base_amount=base_amt,
                    components_total=comps_total,
                    estimated_amount=est_amt,
                    original_estimated_amount=est_amt,
                    sort_order=src_item.sort_order,
                    notes=src_item.notes,
                    created_by=user,
                    updated_by=user,
                )

                for src_comp in src_item.components.all():
                    ScheduleEstimateItemComponent.objects.create(
                        estimate_item=dst_item,
                        component_type=src_comp.component_type,
                        label=src_comp.label,
                        amount=src_comp.amount if include_amounts else ZERO,
                        sort_order=src_comp.sort_order,
                    )

                if est_amt > ZERO:
                    create_estimate_revision(
                        production=production,
                        schedule=schedule,
                        shooting_day=target_day,
                        day_department=dst_dept,
                        estimate_item=dst_item,
                        department_name=dst_dept.name,
                        subcategory_name=dst_sub.name,
                        item_name=dst_item.item_name,
                        action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
                        previous_amount=None,
                        new_amount=dst_item.estimated_amount,
                        previous_state=None,
                        new_state=build_estimate_item_snapshot(dst_item),
                        reason="Copied from previous shooting day",
                        changed_by=user,
                    )


@transaction.atomic
def add_extension_shooting_days(
    production_id,
    schedule_id,
    organization,
    *,
    count=1,
    copy_structure_from_day_id=None,
    include_amounts=False,
    user=None,
):
    """
    Sequentially append extension ShootingDays (Day 8, Day 9, ...) under
    exclusive Production -> Schedule row locks. shoot_date always starts NULL.
    """
    _, schedule = _lock_writable_schedule(production_id, schedule_id, organization)

    if count is None or count < 1 or count > 30:
        raise _validation_error(
            "Extension day count must be between 1 and 30.",
            code="INVALID_EXTENSION_COUNT",
            field="count",
        )

    source_day = None
    if copy_structure_from_day_id is not None:
        source_day = _get_shooting_day_or_404(
            schedule,
            copy_structure_from_day_id,
        )

    max_day_num = (
        ShootingDay.objects.filter(schedule=schedule).aggregate(
            max_day=Max("day_number")
        )["max_day"]
        or 0
    )

    created_days = []
    for offset in range(1, count + 1):
        new_day = ShootingDay.objects.create(
            schedule=schedule,
            day_number=max_day_num + offset,
            is_extension=True,
            shoot_date=None,
            status=ShootingDay.Status.PLANNED,
        )
        if source_day is not None:
            _copy_day_structure(
                source_day,
                new_day,
                include_amounts=include_amounts,
                user=user,
            )
        created_days.append(new_day)

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return [
        get_shooting_day_detail(production_id, schedule.id, day.id, organization)
        for day in created_days
    ]


@transaction.atomic
def update_shooting_day(
    production_id,
    schedule_id,
    day_id,
    organization,
    *,
    shoot_date_provided=False,
    shoot_date=None,
    status=None,
    notes=None,
    reason="",
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)

    previous_status = day.status
    update_fields = ["updated_at"]

    if shoot_date_provided:
        day.shoot_date = shoot_date
        update_fields.append("shoot_date")

    if status is not None:
        day.status = status
        update_fields.append("status")

    if notes is not None:
        day.notes = notes.strip()
        update_fields.append("notes")

    day.save(update_fields=update_fields)

    if status is not None and status != previous_status:
        if status == ShootingDay.Status.CANCELLED:
            create_estimate_revision(
                production=production,
                schedule=schedule,
                shooting_day=day,
                action_type=ScheduleEstimateRevision.ActionType.DAY_CANCELLED,
                reason=reason or f"Day {day.day_number} marked cancelled",
                changed_by=user,
            )
        elif previous_status == ShootingDay.Status.CANCELLED:
            create_estimate_revision(
                production=production,
                schedule=schedule,
                shooting_day=day,
                action_type=ScheduleEstimateRevision.ActionType.DAY_RESTORED,
                reason=reason or f"Day {day.day_number} restored from cancelled",
                changed_by=user,
            )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_shooting_day_detail(production.id, schedule.id, day.id, organization)


# ============================================================
# SHOOTING DAY DETAIL & OPTIONAL SHOOTING INFORMATION
# ============================================================

def _serialize_shooting_info(day):
    try:
        call_sheet_obj = day.call_sheet
    except ShootingDayCallSheet.DoesNotExist:
        call_sheet_obj = None

    call_sheet = (
        {
            "call_time_label": call_sheet_obj.call_time_label,
            "special_makeup": call_sheet_obj.special_makeup,
            "juniors_note": call_sheet_obj.juniors_note,
            "rental_costumes_note": call_sheet_obj.rental_costumes_note,
            "special_props": call_sheet_obj.special_props,
            "action_vehicles": call_sheet_obj.action_vehicles,
            "passing_vehicles": call_sheet_obj.passing_vehicles,
            "stunt_requirements": call_sheet_obj.stunt_requirements,
            "remarks": call_sheet_obj.remarks,
            "updated_at": call_sheet_obj.updated_at,
        }
        if call_sheet_obj is not None
        else {
            "call_time_label": "",
            "special_makeup": "",
            "juniors_note": "",
            "rental_costumes_note": "",
            "special_props": "",
            "action_vehicles": "",
            "passing_vehicles": "",
            "stunt_requirements": "",
            "remarks": "",
            "updated_at": None,
        }
    )

    locations = [
        {
            "id": loc.id,
            "location_name": loc.location_name,
            "address_or_notes": loc.address_or_notes,
            "sort_order": loc.sort_order,
        }
        for loc in day.locations.order_by("sort_order", "id")
    ]

    scenes = [
        {
            "id": sc.id,
            "location_id": sc.location_id,
            "location_name": sc.location.location_name if sc.location else "",
            "setup_label": sc.setup_label,
            "scene_number": sc.scene_number,
            "time_of_day": sc.time_of_day,
            "scene_description": sc.scene_description,
            "shoot_timing": sc.shoot_timing,
            "characters_text": sc.characters_text,
            "scene_status": sc.scene_status,
            "sort_order": sc.sort_order,
        }
        for sc in day.scenes.select_related("location").order_by("sort_order", "id")
    ]

    artists = [
        {
            "id": art.id,
            "artist_name": art.artist_name,
            "artist_category": art.artist_category,
            "character_name": art.character_name,
            "makeup_time": art.makeup_time,
            "on_set_time": art.on_set_time,
            "sort_order": art.sort_order,
        }
        for art in day.artists.order_by("artist_category", "sort_order", "id")
    ]

    equipment = [
        {
            "id": eq.id,
            "equipment_type": eq.equipment_type,
            "equipment_name": eq.equipment_name,
            "quantity": eq.quantity,
            "notes": eq.notes,
            "sort_order": eq.sort_order,
        }
        for eq in day.equipment_requirements.order_by("sort_order", "id")
    ]

    return {
        "call_sheet": call_sheet,
        "locations": locations,
        "scenes": scenes,
        "artists": artists,
        "equipment_requirements": equipment,
    }


def get_shooting_day_detail(production_id, schedule_id, day_id, organization):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    day = _get_shooting_day_or_404(schedule, day_id)

    active_items_qs = ScheduleEstimateItem.objects.filter(is_active=True)
    subcats_qs = ScheduleSubcategory.objects.prefetch_related(
        Prefetch("items", queryset=active_items_qs)
    )
    day_depts = list(
        ScheduleDayDepartment.objects.filter(shooting_day=day)
        .select_related("department_budget__custom_department__department_template")
        .prefetch_related(Prefetch("subcategories", queryset=subcats_qs))
        .order_by("sort_order", "name", "id")
    )

    departments_payload = []
    daily_estimated_total = ZERO

    for dd in day_depts:
        dept_total = ZERO
        item_count = 0
        sub_count = 0
        for sub in dd.subcategories.all():
            sub_count += 1
            for item in sub.items.all():
                item_count += 1
                dept_total += item.estimated_amount

        daily_estimated_total += dept_total
        dept_budget = dd.department_budget
        departments_payload.append(
            {
                "id": dd.id,
                "department_budget_id": dept_budget.id,
                "department_template_id": dept_budget.department_template_id,
                "is_custom": dept_budget.department_template_id is None,
                "name": dd.name,
                "code": dd.code,
                "sort_order": dd.sort_order,
                "notes": dd.notes,
                "subcategory_count": sub_count,
                "item_count": item_count,
                "estimated_total": dept_total,
            }
        )

    is_schedule_read_only = schedule.status in {
        Schedule.Status.COMPLETED,
        Schedule.Status.ARCHIVED,
    }

    return {
        "id": day.id,
        "schedule_id": schedule.id,
        "schedule_name": schedule.name,
        "schedule_status": schedule.status,
        "production_id": production.id,
        "production_name": production.name,
        "production_status": production.status,
        "is_read_only": (
            production.status in READ_ONLY_PRODUCTION_STATUSES
            or is_schedule_read_only
        ),
        "day_number": day.day_number,
        "is_extension": day.is_extension,
        "shoot_date": day.shoot_date,
        "status": day.status,
        "notes": day.notes,
        "daily_estimated_total": daily_estimated_total,
        "shooting_info": _serialize_shooting_info(day),
        "departments": departments_payload,
        "created_at": day.created_at,
        "updated_at": day.updated_at,
    }


@transaction.atomic
def update_shooting_day_info(
    production_id,
    schedule_id,
    day_id,
    organization,
    *,
    payload,
    user=None,
):
    """
    Update optional Shooting Information (Call Sheet, Locations, Scenes, Artists,
    Equipment Requirements) under ShootingDay. Produces zero financial side effects.
    """
    _, schedule = _lock_writable_schedule(production_id, schedule_id, organization)
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    if "call_sheet" in payload and payload["call_sheet"] is not None:
        cs_data = payload["call_sheet"]
        call_sheet_obj, _ = ShootingDayCallSheet.objects.get_or_create(
            shooting_day=day
        )
        for field in (
            "call_time_label",
            "special_makeup",
            "juniors_note",
            "rental_costumes_note",
            "special_props",
            "action_vehicles",
            "passing_vehicles",
            "stunt_requirements",
            "remarks",
        ):
            if field in cs_data:
                setattr(call_sheet_obj, field, (cs_data[field] or "").strip())
        call_sheet_obj.save()

    if "locations" in payload and payload["locations"] is not None:
        raw_locations = payload["locations"]
        seen_names = set()
        locations_to_create = []
        for idx, loc in enumerate(raw_locations, start=1):
            loc_name = (loc.get("location_name") or "").strip()
            if not loc_name:
                raise _validation_error(
                    "Location name cannot be blank.",
                    code="LOCATION_NAME_REQUIRED",
                    field="locations",
                )
            norm = _normalized_name(loc_name)
            if norm in seen_names:
                raise _validation_error(
                    f'Duplicate location "{loc_name}" on this shooting day.',
                    code="DUPLICATE_LOCATION",
                    field="locations",
                )
            seen_names.add(norm)
            locations_to_create.append(
                ShootingDayLocation(
                    shooting_day=day,
                    location_name=loc_name,
                    address_or_notes=(loc.get("address_or_notes") or "").strip(),
                    sort_order=loc.get("sort_order") or idx * 10,
                )
            )

        day.locations.all().delete()
        ShootingDayLocation.objects.bulk_create(locations_to_create)

    if "scenes" in payload and payload["scenes"] is not None:
        loc_map_by_id = {loc.id: loc for loc in day.locations.all()}
        loc_map_by_name = {
            _normalized_name(loc.location_name): loc
            for loc in loc_map_by_id.values()
        }
        scenes_to_create = []
        for idx, sc in enumerate(payload["scenes"], start=1):
            scene_num = (sc.get("scene_number") or "").strip()
            if not scene_num:
                raise _validation_error(
                    "Scene number cannot be blank.",
                    code="SCENE_NUMBER_REQUIRED",
                    field="scenes",
                )
            loc_obj = None
            loc_id = sc.get("location_id")
            loc_name = (sc.get("location_name") or "").strip()
            if loc_id is not None:
                loc_obj = loc_map_by_id.get(loc_id)
                if loc_obj is None:
                    raise _validation_error(
                        f"Location #{loc_id} does not belong to this shooting day.",
                        code="INVALID_SCENE_LOCATION",
                        field="scenes",
                    )
            elif loc_name:
                loc_obj = loc_map_by_name.get(_normalized_name(loc_name))
                if loc_obj is None:
                    loc_obj = ShootingDayLocation.objects.create(
                        shooting_day=day,
                        location_name=loc_name,
                        sort_order=(len(loc_map_by_id) + 1) * 10,
                    )
                    loc_map_by_id[loc_obj.id] = loc_obj
                    loc_map_by_name[_normalized_name(loc_name)] = loc_obj

            scenes_to_create.append(
                ShootingDayScene(
                    shooting_day=day,
                    location=loc_obj,
                    setup_label=(sc.get("setup_label") or "").strip(),
                    scene_number=scene_num,
                    time_of_day=(
                        sc.get("time_of_day") or ShootingDayScene.TimeOfDay.DAY
                    ),
                    scene_description=(sc.get("scene_description") or "").strip(),
                    shoot_timing=(sc.get("shoot_timing") or "").strip(),
                    characters_text=(sc.get("characters_text") or "").strip(),
                    scene_status=(
                        sc.get("scene_status") or ShootingDayScene.SceneStatus.PLANNED
                    ),
                    sort_order=sc.get("sort_order") or idx * 10,
                )
            )

        day.scenes.all().delete()
        ShootingDayScene.objects.bulk_create(scenes_to_create)

    if "artists" in payload and payload["artists"] is not None:
        artists_to_create = []
        for idx, art in enumerate(payload["artists"], start=1):
            artist_name = (art.get("artist_name") or "").strip()
            if not artist_name:
                raise _validation_error(
                    "Artist name cannot be blank.",
                    code="ARTIST_NAME_REQUIRED",
                    field="artists",
                )
            artists_to_create.append(
                ShootingDayArtist(
                    shooting_day=day,
                    artist_name=artist_name,
                    artist_category=(
                        art.get("artist_category")
                        or ShootingDayArtist.ArtistCategory.PRIMARY
                    ),
                    character_name=(art.get("character_name") or "").strip(),
                    makeup_time=(art.get("makeup_time") or "").strip(),
                    on_set_time=(art.get("on_set_time") or "").strip(),
                    sort_order=art.get("sort_order") or idx * 10,
                )
            )
        day.artists.all().delete()
        ShootingDayArtist.objects.bulk_create(artists_to_create)

    if (
        "equipment_requirements" in payload
        and payload["equipment_requirements"] is not None
    ):
        eq_to_create = []
        for idx, eq in enumerate(payload["equipment_requirements"], start=1):
            eq_name = (eq.get("equipment_name") or "").strip()
            if not eq_name:
                raise _validation_error(
                    "Equipment name cannot be blank.",
                    code="EQUIPMENT_NAME_REQUIRED",
                    field="equipment_requirements",
                )
            qty = eq.get("quantity", 1)
            if qty < 1:
                raise _validation_error(
                    "Equipment quantity must be at least 1.",
                    code="INVALID_EQUIPMENT_QUANTITY",
                    field="equipment_requirements",
                )
            eq_to_create.append(
                ShootingDayEquipmentRequirement(
                    shooting_day=day,
                    equipment_type=(
                        eq.get("equipment_type")
                        or ShootingDayEquipmentRequirement.EquipmentType.CAMERA
                    ),
                    equipment_name=eq_name,
                    quantity=qty,
                    notes=(eq.get("notes") or "").strip(),
                    sort_order=eq.get("sort_order") or idx * 10,
                )
            )
        day.equipment_requirements.all().delete()
        ShootingDayEquipmentRequirement.objects.bulk_create(eq_to_create)

    day.save(update_fields=["updated_at"])
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_shooting_day_detail(production_id, schedule_id, day_id, organization)


# ============================================================
# DAY DEPARTMENTS & SCREEN 4 ESTIMATE EDITOR
# ============================================================

def _get_or_create_day_department(day, *, department_budget):
    existing = ScheduleDayDepartment.objects.filter(
        shooting_day=day,
        department_budget=department_budget,
    ).first()
    if existing is not None:
        return existing, False
    day_dept = ScheduleDayDepartment.objects.create(
        shooting_day=day,
        department_budget=department_budget,
        name=department_budget.name,
        code=department_budget.code,
        sort_order=department_budget.sort_order,
    )
    return day_dept, True


@transaction.atomic
def add_department_to_shooting_day(
    production_id,
    schedule_id,
    day_id,
    organization,
    *,
    department_budget_id,
    notes="",
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)

    dept_budget = (
        _active_schedule_department_budgets_qs(production)
        .filter(pk=department_budget_id)
        .first()
    )
    if dept_budget is None:
        raise _validation_error(
            "Department was not found in this production's active Budget departments.",
            code="DEPARTMENT_BUDGET_NOT_FOUND",
            field="department_budget_id",
        )

    day_dept, created = _get_or_create_day_department(
        day,
        department_budget=dept_budget,
    )
    if not created:
        raise _validation_error(
            f'"{day_dept.name}" is already added to Day {day.day_number}.',
            code="DUPLICATE_DAY_DEPARTMENT",
        )

    if notes:
        day_dept.notes = notes.strip()
        day_dept.save(update_fields=["notes", "updated_at"])

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_day_department_estimate(
        production.id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )


@transaction.atomic
def remove_department_from_shooting_day(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    organization,
    *,
    user=None,
):
    """
    Safely remove a department from a shooting day only when it has no saved
    active estimate items or shared-cost allocations.
    """
    _, schedule = _lock_writable_schedule(production_id, schedule_id, organization)
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)

    has_items = ScheduleEstimateItem.objects.filter(
        subcategory__day_department=day_dept,
        is_active=True,
    ).exists()
    if has_items:
        raise _validation_error(
            f'Cannot remove "{day_dept.name}" while it contains estimate items. '
            f"Delete its items or manage linked shared costs first.",
            code="DAY_DEPARTMENT_HAS_ITEMS",
        )

    day_dept.delete()
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])


def get_day_department_estimate(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    organization,
):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    day = _get_shooting_day_or_404(schedule, day_id)
    day_dept = _get_day_department_or_404(day, day_dept_id)

    # Sibling departments for left navigation rail + Day Total
    active_items_qs = (
        ScheduleEstimateItem.objects.filter(is_active=True)
        .prefetch_related("components")
        .select_related("shared_cost_allocation__shared_cost")
        .order_by("sort_order", "id")
    )
    subcats_qs = ScheduleSubcategory.objects.prefetch_related(
        Prefetch("items", queryset=active_items_qs)
    ).order_by("sort_order", "name", "id")

    all_day_depts = list(
        ScheduleDayDepartment.objects.filter(shooting_day=day)
        .select_related("department_budget__custom_department__department_template")
        .prefetch_related(Prefetch("subcategories", queryset=subcats_qs))
        .order_by("sort_order", "name", "id")
    )

    day_departments_nav = []
    day_total = ZERO
    target_subcategories = []
    department_total = ZERO

    for dd in all_day_depts:
        dd_total = ZERO
        dd_subcats = []
        for sub in dd.subcategories.all():
            sub_total = ZERO
            sub_items = []
            for item in sub.items.all():
                sub_total += item.estimated_amount
                if dd.id == day_dept.id:
                    shared_alloc = item.shared_cost_allocation
                    sub_items.append(
                        {
                            "id": item.id,
                            "item_name": item.item_name,
                            "group_label": item.group_label,
                            "calculation_mode": item.calculation_mode,
                            "base_mode": item.base_mode,
                            "quantity": item.quantity,
                            "unit": item.unit,
                            "rate": item.rate,
                            "fixed_amount": item.fixed_amount,
                            "base_amount": item.base_amount,
                            "components_total": item.components_total,
                            "estimated_amount": item.estimated_amount,
                            "original_estimated_amount": item.original_estimated_amount,
                            "is_shared_allocation": shared_alloc is not None,
                            "shared_cost_id": (
                                shared_alloc.shared_cost_id if shared_alloc else None
                            ),
                            "shared_cost_title": (
                                shared_alloc.shared_cost.title if shared_alloc else None
                            ),
                            "sort_order": item.sort_order,
                            "notes": item.notes,
                            "components": [
                                {
                                    "id": comp.id,
                                    "component_type": comp.component_type,
                                    "label": comp.label,
                                    "amount": comp.amount,
                                    "sort_order": comp.sort_order,
                                }
                                for comp in item.components.all()
                            ],
                        }
                    )

            dd_total += sub_total
            if dd.id == day_dept.id:
                dd_subcats.append(
                    {
                        "id": sub.id,
                        "subcategory_template_id": sub.subcategory_template_id,
                        "custom_subcategory_id": sub.custom_subcategory_id,
                        "is_custom": sub.custom_subcategory_id is not None,
                        "name": sub.name,
                        "code": sub.code,
                        "sort_order": sub.sort_order,
                        "subtotal": sub_total,
                        "items": sub_items,
                    }
                )

        day_total += dd_total
        day_departments_nav.append(
            {
                "id": dd.id,
                "department_budget_id": dd.department_budget_id,
                "name": dd.name,
                "code": dd.code,
                "is_custom": dd.department_budget.department_template_id is None,
                "estimated_total": dd_total,
            }
        )
        if dd.id == day_dept.id:
            target_subcategories = dd_subcats
            department_total = dd_total

    dept_budget = day_dept.department_budget
    dept_template_id = dept_budget.department_template_id

    available_subcategories = []
    if dept_template_id is not None:
        available_subcategories = [
            {
                "id": tmpl.id,
                "name": tmpl.name,
                "code": tmpl.code,
                "default_unit": tmpl.default_unit,
                "sort_order": tmpl.sort_order,
            }
            for tmpl in ScheduleSubcategoryTemplate.objects.filter(
                department_template_id=dept_template_id,
                is_active=True,
            ).order_by("sort_order", "name")
        ]

    available_custom_subcategories = [
        {
            "id": csub.id,
            "department_budget_id": csub.department_budget_id,
            "name": csub.name,
            "code": csub.code,
            "sort_order": csub.sort_order,
        }
        for csub in ScheduleCustomSubcategory.objects.filter(
            production=production,
            department_budget=dept_budget,
            is_active=True,
        ).order_by("sort_order", "name", "id")
    ]

    is_schedule_read_only = schedule.status in {
        Schedule.Status.COMPLETED,
        Schedule.Status.ARCHIVED,
    }

    return {
        "id": day_dept.id,
        "shooting_day_id": day.id,
        "day_number": day.day_number,
        "shoot_date": day.shoot_date,
        "day_status": day.status,
        "schedule_id": schedule.id,
        "schedule_name": schedule.name,
        "production_id": production.id,
        "production_name": production.name,
        "is_read_only": (
            production.status in READ_ONLY_PRODUCTION_STATUSES
            or is_schedule_read_only
        ),
        "department_budget_id": dept_budget.id,
        "department_template_id": dept_template_id,
        "is_custom": dept_template_id is None,
        "name": day_dept.name,
        "code": day_dept.code,
        "notes": day_dept.notes,
        "department_total": department_total,
        "day_total": day_total,
        "day_departments": day_departments_nav,
        "available_subcategory_templates": available_subcategories,
        "available_custom_subcategories": available_custom_subcategories,
        "subcategories": target_subcategories,
    }


def _shared_item_unchanged(existing_item, incoming):
    """Verify a shared-cost item in bulk save payload was not modified."""
    incoming_amount = incoming.get("estimated_amount")
    if incoming_amount is not None:
        parsed_inc = _to_non_negative_decimal(
            incoming_amount,
            field_name="estimated_amount",
        )
        if parsed_inc != existing_item.estimated_amount:
            return False

    if (
        "calculation_mode" in incoming
        and incoming["calculation_mode"] != existing_item.calculation_mode
    ):
        return False

    if (
        "fixed_amount" in incoming
        and incoming["fixed_amount"] is not None
        and _to_non_negative_decimal(
            incoming["fixed_amount"],
            field_name="fixed_amount",
        )
        != existing_item.fixed_amount
    ):
        return False

    if (
        "item_name" in incoming
        and incoming["item_name"].strip() != existing_item.item_name
    ):
        return False

    return True


@transaction.atomic
def save_day_department_estimate(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    organization,
    *,
    subcategories,
    notes=None,
    reason="",
    user=None,
):
    """
    Atomically replace the complete Screen 4 department estimate (subcategories,
    line items, and MULTI_COMPONENT children) for a ScheduleDayDepartment.

    Replacement semantics: callers must submit the complete current estimate
    structure; any omitted existing subcategories or non-shared estimate items
    are deleted atomically, and any validation failure rolls back the entire save.
    """
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    if notes is not None:
        day_dept.notes = notes.strip()
        day_dept.save(update_fields=["notes", "updated_at"])

    existing_subcats = {
        sub.id: sub
        for sub in ScheduleSubcategory.objects.filter(
            day_department=day_dept
        ).prefetch_related("items__components")
    }

    existing_items = {}
    for sub in existing_subcats.values():
        for item in sub.items.filter(is_active=True):
            existing_items[item.id] = item

    seen_subcat_ids = set()
    seen_subcat_names = set()
    seen_tmpl_ids = set()
    seen_custom_ids = set()
    seen_item_ids = set()
    kept_subcat_ids = set()

    for sub_idx, sub_payload in enumerate(subcategories, start=1):
        sub_id = sub_payload.get("id")
        tmpl_id = sub_payload.get("subcategory_template_id")
        custom_subcat_id = sub_payload.get("custom_subcategory_id")
        raw_sub_name = (sub_payload.get("name") or "").strip()
        sub_sort = sub_payload.get("sort_order") or sub_idx * 10

        if tmpl_id is not None and custom_subcat_id is not None:
            raise _validation_error(
                "Provide either subcategory_template_id or custom_subcategory_id, not both.",
                code="INVALID_SUBCATEGORY_SOURCE",
                field="subcategories",
            )

        sub_tmpl = None
        custom_subcat = None
        dept_budget = day_dept.department_budget
        dept_template_id = dept_budget.department_template_id
        if tmpl_id is not None:
            if dept_template_id is None:
                raise _validation_error(
                    "Built-in subcategory templates cannot be used on a custom "
                    "department.",
                    code="INVALID_SUBCATEGORY_TEMPLATE",
                    field="subcategories",
                )
            sub_tmpl = ScheduleSubcategoryTemplate.objects.filter(
                pk=tmpl_id,
                department_template_id=dept_template_id,
                is_active=True,
            ).first()
            if sub_tmpl is None:
                raise _validation_error(
                    f"Subcategory template #{tmpl_id} does not belong to {day_dept.name}.",
                    code="SUBCATEGORY_TEMPLATE_NOT_FOUND",
                    field="subcategories",
                )
            if tmpl_id in seen_tmpl_ids:
                raise _validation_error(
                    f'Duplicate subcategory template "{sub_tmpl.name}".',
                    code="DUPLICATE_SUBCATEGORY",
                    field="subcategories",
                )
            seen_tmpl_ids.add(tmpl_id)
            if not raw_sub_name:
                raw_sub_name = sub_tmpl.name
        elif custom_subcat_id is not None:
            custom_subcat = ScheduleCustomSubcategory.objects.filter(
                pk=custom_subcat_id,
                production=production,
                department_budget=dept_budget,
                is_active=True,
            ).first()
            if custom_subcat is None:
                raise _validation_error(
                    f"Custom subcategory #{custom_subcat_id} does not belong to "
                    f"{day_dept.name} in this production.",
                    code="CUSTOM_SUBCATEGORY_NOT_FOUND",
                    field="subcategories",
                )
            if custom_subcat_id in seen_custom_ids:
                raise _validation_error(
                    f'Duplicate custom subcategory "{custom_subcat.name}".',
                    code="DUPLICATE_SUBCATEGORY",
                    field="subcategories",
                )
            seen_custom_ids.add(custom_subcat_id)
            if not raw_sub_name:
                raw_sub_name = custom_subcat.name

        if sub_id is not None:
            sub_obj = existing_subcats.get(sub_id)
            if sub_obj is None:
                raise _validation_error(
                    f"Subcategory #{sub_id} does not belong to this department.",
                    code="SUBCATEGORY_NOT_FOUND",
                    field="subcategories",
                )
            if sub_id in seen_subcat_ids:
                raise _validation_error(
                    f"Duplicate subcategory #{sub_id} in payload.",
                    code="DUPLICATE_SUBCATEGORY",
                    field="subcategories",
                )
            seen_subcat_ids.add(sub_id)

            # Verify existing subcategory source matches submitted source & department
            if sub_obj.subcategory_template_id is not None:
                if (
                    dept_template_id is None
                    or sub_obj.subcategory_template.department_template_id != dept_template_id
                ):
                    raise _validation_error(
                        f"Existing subcategory #{sub_id} template does not belong to "
                        f"{day_dept.name}.",
                        code="SUBCATEGORY_SOURCE_MISMATCH",
                        field="subcategories",
                    )
                if custom_subcat is not None or (
                    tmpl_id is not None and tmpl_id != sub_obj.subcategory_template_id
                ):
                    raise _validation_error(
                        f'Subcategory "{sub_obj.name}" uses built-in template '
                        f"#{sub_obj.subcategory_template_id} and cannot be reassigned "
                        f"to a different source.",
                        code="SUBCATEGORY_SOURCE_MISMATCH",
                        field="subcategories",
                    )
                if tmpl_id is None:
                    if sub_obj.subcategory_template_id in seen_tmpl_ids:
                        raise _validation_error(
                            f'Duplicate subcategory template "{sub_obj.name}".',
                            code="DUPLICATE_SUBCATEGORY",
                            field="subcategories",
                        )
                    seen_tmpl_ids.add(sub_obj.subcategory_template_id)
            elif sub_obj.custom_subcategory_id is not None:
                if (
                    sub_obj.custom_subcategory.production_id != production.id
                    or sub_obj.custom_subcategory.department_budget_id != dept_budget.id
                ):
                    raise _validation_error(
                        f"Existing custom subcategory #{sub_id} does not belong to "
                        f"{day_dept.name} in this production.",
                        code="SUBCATEGORY_SOURCE_MISMATCH",
                        field="subcategories",
                    )
                if sub_tmpl is not None or (
                    custom_subcat_id is not None
                    and custom_subcat_id != sub_obj.custom_subcategory_id
                ):
                    raise _validation_error(
                        f'Subcategory "{sub_obj.name}" uses custom subcategory '
                        f"#{sub_obj.custom_subcategory_id} and cannot be reassigned "
                        f"to a different source.",
                        code="SUBCATEGORY_SOURCE_MISMATCH",
                        field="subcategories",
                    )
                if custom_subcat_id is None:
                    if sub_obj.custom_subcategory_id in seen_custom_ids:
                        raise _validation_error(
                            f'Duplicate custom subcategory "{sub_obj.name}".',
                            code="DUPLICATE_SUBCATEGORY",
                            field="subcategories",
                        )
                    seen_custom_ids.add(sub_obj.custom_subcategory_id)
            else:
                raise _validation_error(
                    f"Existing subcategory #{sub_id} has no valid source reference.",
                    code="SUBCATEGORY_SOURCE_MISMATCH",
                    field="subcategories",
                )

            if not raw_sub_name:
                raw_sub_name = sub_obj.name
            norm_sub_name = _normalized_name(raw_sub_name)
            if norm_sub_name in seen_subcat_names:
                raise _validation_error(
                    f'Duplicate subcategory "{raw_sub_name}" in save payload.',
                    code="DUPLICATE_SUBCATEGORY",
                    field="subcategories",
                )
            seen_subcat_names.add(norm_sub_name)
            sub_obj.name = raw_sub_name
            sub_obj.sort_order = sub_sort
            sub_obj.save(update_fields=["name", "sort_order", "updated_at"])
        else:
            if not raw_sub_name:
                raise _validation_error(
                    "Subcategory name is required.",
                    code="SUBCATEGORY_NAME_REQUIRED",
                    field="subcategories",
                )
            norm_sub_name = _normalized_name(raw_sub_name)
            if norm_sub_name in seen_subcat_names:
                raise _validation_error(
                    f'Duplicate subcategory "{raw_sub_name}" in save payload.',
                    code="DUPLICATE_SUBCATEGORY",
                    field="subcategories",
                )
            seen_subcat_names.add(norm_sub_name)
            if sub_tmpl is None and custom_subcat is None:
                custom_subcat, _ = _get_or_create_custom_subcategory_locked(
                    production,
                    dept_budget,
                    raw_sub_name,
                    user=user,
                )
                if custom_subcat.id in seen_custom_ids:
                    raise _validation_error(
                        f'Duplicate custom subcategory "{custom_subcat.name}".',
                        code="DUPLICATE_SUBCATEGORY",
                        field="subcategories",
                    )
                seen_custom_ids.add(custom_subcat.id)
                raw_sub_name = custom_subcat.name
            sub_obj = ScheduleSubcategory.objects.create(
                day_department=day_dept,
                subcategory_template=sub_tmpl,
                custom_subcategory=custom_subcat,
                name=raw_sub_name,
                code="",
                sort_order=sub_sort,
            )

        kept_subcat_ids.add(sub_obj.id)

        for item_idx, item_payload in enumerate(
            sub_payload.get("items") or [],
            start=1,
        ):
            item_id = item_payload.get("id")
            item_name = (item_payload.get("item_name") or "").strip()
            if not item_name:
                raise _validation_error(
                    "Estimate item name is required.",
                    code="ITEM_NAME_REQUIRED",
                    field="item_name",
                )
            item_sort = item_payload.get("sort_order") or item_idx * 10
            group_label = (item_payload.get("group_label") or "").strip()
            item_notes = (item_payload.get("notes") or "").strip()

            if item_id is not None:
                item_obj = existing_items.get(item_id)
                if item_obj is None:
                    raise _validation_error(
                        f"Estimate item #{item_id} not found in this department.",
                        code="ITEM_NOT_FOUND",
                    )
                if item_id in seen_item_ids:
                    raise _validation_error(
                        f"Duplicate estimate item #{item_id} in payload.",
                        code="DUPLICATE_ITEM",
                    )
                seen_item_ids.add(item_id)

                if item_obj.shared_cost_allocation_id is not None:
                    if item_obj.subcategory_id != sub_obj.id or not _shared_item_unchanged(
                        item_obj, item_payload
                    ):
                        raise _validation_error(
                            f'"{item_obj.item_name}" is linked to a multi-day Shared Cost. '
                            f"Edit or remove it through Shared Costs.",
                            code="SHARED_COST_ITEM_LOCKED",
                        )
                    continue

                prev_amount = item_obj.estimated_amount
                prev_state = build_estimate_item_snapshot(item_obj)
                calc = compute_estimate_item_amounts(item_payload)

                item_obj.subcategory = sub_obj
                item_obj.item_name = item_name
                item_obj.group_label = group_label
                item_obj.calculation_mode = calc["calculation_mode"]
                item_obj.base_mode = calc["base_mode"]
                item_obj.quantity = calc["quantity"]
                item_obj.unit = calc["unit"]
                item_obj.rate = calc["rate"]
                item_obj.fixed_amount = calc["fixed_amount"]
                item_obj.base_amount = calc["base_amount"]
                item_obj.components_total = calc["components_total"]
                item_obj.estimated_amount = calc["estimated_amount"]
                item_obj.sort_order = item_sort
                item_obj.notes = item_notes
                item_obj.updated_by = user
                item_obj.save(
                    update_fields=[
                        "subcategory",
                        "item_name",
                        "group_label",
                        "calculation_mode",
                        "base_mode",
                        "quantity",
                        "unit",
                        "rate",
                        "fixed_amount",
                        "base_amount",
                        "components_total",
                        "estimated_amount",
                        "sort_order",
                        "notes",
                        "updated_by",
                        "updated_at",
                    ]
                )

                item_obj.components.all().delete()
                if calc["components"]:
                    ScheduleEstimateItemComponent.objects.bulk_create(
                        [
                            ScheduleEstimateItemComponent(
                                estimate_item=item_obj,
                                component_type=c["component_type"],
                                label=c["label"],
                                amount=c["amount"],
                                sort_order=c["sort_order"],
                            )
                            for c in calc["components"]
                        ]
                    )

                new_state = build_estimate_item_snapshot(item_obj)
                if new_state != prev_state:
                    create_estimate_revision(
                        production=production,
                        schedule=schedule,
                        shooting_day=day,
                        day_department=day_dept,
                        estimate_item=item_obj,
                        department_name=day_dept.name,
                        subcategory_name=sub_obj.name,
                        item_name=item_obj.item_name,
                        action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
                        previous_amount=prev_amount,
                        new_amount=item_obj.estimated_amount,
                        previous_state=prev_state,
                        new_state=new_state,
                        reason=reason,
                        changed_by=user,
                    )
            else:
                calc = compute_estimate_item_amounts(item_payload)
                item_obj = ScheduleEstimateItem.objects.create(
                    subcategory=sub_obj,
                    item_name=item_name,
                    group_label=group_label,
                    calculation_mode=calc["calculation_mode"],
                    base_mode=calc["base_mode"],
                    quantity=calc["quantity"],
                    unit=calc["unit"],
                    rate=calc["rate"],
                    fixed_amount=calc["fixed_amount"],
                    base_amount=calc["base_amount"],
                    components_total=calc["components_total"],
                    estimated_amount=calc["estimated_amount"],
                    original_estimated_amount=calc["estimated_amount"],
                    sort_order=item_sort,
                    notes=item_notes,
                    created_by=user,
                    updated_by=user,
                )
                if calc["components"]:
                    ScheduleEstimateItemComponent.objects.bulk_create(
                        [
                            ScheduleEstimateItemComponent(
                                estimate_item=item_obj,
                                component_type=c["component_type"],
                                label=c["label"],
                                amount=c["amount"],
                                sort_order=c["sort_order"],
                            )
                            for c in calc["components"]
                        ]
                    )

                create_estimate_revision(
                    production=production,
                    schedule=schedule,
                    shooting_day=day,
                    day_department=day_dept,
                    estimate_item=item_obj,
                    department_name=day_dept.name,
                    subcategory_name=sub_obj.name,
                    item_name=item_obj.item_name,
                    action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
                    previous_amount=None,
                    new_amount=item_obj.estimated_amount,
                    previous_state=None,
                    new_state=build_estimate_item_snapshot(item_obj),
                    reason=reason,
                    changed_by=user,
                )

    # Handle deleted items
    for old_item_id, old_item in existing_items.items():
        if old_item_id in seen_item_ids:
            continue

        if old_item.shared_cost_allocation_id is not None:
            raise _validation_error(
                f'Cannot delete "{old_item.item_name}" because it is managed by '
                f"a Shared Cost allocation.",
                code="SHARED_COST_ITEM_LOCKED",
            )

        prev_state = build_estimate_item_snapshot(old_item)
        prev_amount = old_item.estimated_amount
        sub_name = old_item.subcategory.name

        create_estimate_revision(
            production=production,
            schedule=schedule,
            shooting_day=day,
            day_department=day_dept,
            estimate_item=old_item,
            department_name=day_dept.name,
            subcategory_name=sub_name,
            item_name=old_item.item_name,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=prev_amount,
            new_amount=None,
            previous_state=prev_state,
            new_state=None,
            reason=reason,
            changed_by=user,
        )
        old_item.delete()

    # Delete removed subcategories (after any contained items have been verified/deleted)
    for old_sub_id, old_sub in existing_subcats.items():
        if old_sub_id not in kept_subcat_ids:
            if old_sub.items.filter(
                is_active=True,
                shared_cost_allocation__isnull=False,
            ).exists():
                raise _validation_error(
                    f'Cannot remove subcategory "{old_sub.name}" because it contains '
                    f"a Shared Cost allocation.",
                    code="SHARED_COST_ITEM_LOCKED",
                )
            old_sub.delete()

    day_dept.save(update_fields=["updated_at"])
    day.save(update_fields=["updated_at"])
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_day_department_estimate(
        production.id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )


# ============================================================
# DAY SUBCATEGORY & INDIVIDUAL ITEM CRUD HELPERS
# ============================================================

def list_day_department_subcategories(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    organization,
):
    """
    Return the day department's subcategories plus available built-in templates
    (empty when DepartmentBudget is custom, i.e., department_template is NULL).
    """
    data = get_day_department_estimate(
        production_id,
        schedule_id,
        day_id,
        day_dept_id,
        organization,
    )
    return {
        "day_department_id": data["id"],
        "department_budget_id": data["department_budget_id"],
        "department_template_id": data["department_template_id"],
        "is_custom": data["is_custom"],
        "available_subcategory_templates": data["available_subcategory_templates"],
        "available_custom_subcategories": data["available_custom_subcategories"],
        "subcategories": data["subcategories"],
    }


def _resolve_subcategory_target_for_day_department(
    production,
    day_dept,
    *,
    subcategory_template_id=None,
    custom_subcategory_id=None,
    name="",
    user=None,
):
    if subcategory_template_id is not None and custom_subcategory_id is not None:
        raise _validation_error(
            "Provide either subcategory_template_id or custom_subcategory_id, not both.",
            code="INVALID_SUBCATEGORY_SOURCE",
        )

    dept_budget = day_dept.department_budget
    dept_template_id = dept_budget.department_template_id
    raw_name = (name or "").strip()
    sub_tmpl = None
    custom_subcat = None

    if subcategory_template_id is not None:
        if dept_template_id is None:
            raise _validation_error(
                "Built-in subcategory templates cannot be added to a custom "
                "Budget department.",
                code="INVALID_SUBCATEGORY_TEMPLATE",
                field="subcategory_template_id",
            )
        sub_tmpl = ScheduleSubcategoryTemplate.objects.filter(
            pk=subcategory_template_id,
            department_template_id=dept_template_id,
            is_active=True,
        ).first()
        if sub_tmpl is None:
            raise _validation_error(
                f"Subcategory template #{subcategory_template_id} does not belong "
                f"to {day_dept.name}.",
                code="SUBCATEGORY_TEMPLATE_NOT_FOUND",
                field="subcategory_template_id",
            )
        if not raw_name:
            raw_name = sub_tmpl.name
    elif custom_subcategory_id is not None:
        custom_subcat = ScheduleCustomSubcategory.objects.filter(
            pk=custom_subcategory_id,
            production=production,
            department_budget=dept_budget,
            is_active=True,
        ).first()
        if custom_subcat is None:
            raise _validation_error(
                f"Custom subcategory #{custom_subcategory_id} does not belong to "
                f"{day_dept.name} in this production.",
                code="CUSTOM_SUBCATEGORY_NOT_FOUND",
                field="custom_subcategory_id",
            )
        if not raw_name:
            raw_name = custom_subcat.name
    else:
        if not raw_name:
            raise _validation_error(
                "Subcategory name is required.",
                code="SUBCATEGORY_NAME_REQUIRED",
                field="name",
            )
        custom_subcat, _ = _get_or_create_custom_subcategory_locked(
            production,
            dept_budget,
            raw_name,
            user=user,
        )
        raw_name = custom_subcat.name

    return sub_tmpl, custom_subcat, raw_name


@transaction.atomic
def add_subcategory_to_day_department(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    organization,
    *,
    subcategory_template_id=None,
    custom_subcategory_id=None,
    name="",
    sort_order=None,
    user=None,
):
    production, schedule = _lock_writable_schedule(production_id, schedule_id, organization)
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    sub_tmpl, custom_subcat, cleaned_name = _resolve_subcategory_target_for_day_department(
        production,
        day_dept,
        subcategory_template_id=subcategory_template_id,
        custom_subcategory_id=custom_subcategory_id,
        name=name,
        user=user,
    )

    if (
        sub_tmpl is not None
        and ScheduleSubcategory.objects.filter(
            day_department=day_dept,
            subcategory_template=sub_tmpl,
        ).exists()
    ):
        raise _validation_error(
            f'Subcategory "{sub_tmpl.name}" is already added to {day_dept.name}.',
            code="DUPLICATE_SUBCATEGORY",
            field="subcategory_template_id",
        )

    if (
        custom_subcat is not None
        and ScheduleSubcategory.objects.filter(
            day_department=day_dept,
            custom_subcategory=custom_subcat,
        ).exists()
    ):
        raise _validation_error(
            f'Custom subcategory "{custom_subcat.name}" is already added to {day_dept.name}.',
            code="DUPLICATE_SUBCATEGORY",
            field="custom_subcategory_id",
        )

    if (
        ScheduleSubcategory.objects.filter(day_department=day_dept)
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=_normalized_name(cleaned_name))
        .exists()
    ):
        raise _validation_error(
            f'A subcategory named "{cleaned_name}" already exists under {day_dept.name}.',
            code="DUPLICATE_SUBCATEGORY",
            field="name",
        )

    resolved_sort = sort_order
    if resolved_sort is None:
        if sub_tmpl is not None:
            resolved_sort = sub_tmpl.sort_order
        elif custom_subcat is not None:
            max_order = (
                ScheduleSubcategory.objects.filter(day_department=day_dept).aggregate(
                    m=Max("sort_order")
                )["m"]
                or 200
            )
            resolved_sort = max(custom_subcat.sort_order, max_order + 10)

    sub_obj = ScheduleSubcategory.objects.create(
        day_department=day_dept,
        subcategory_template=sub_tmpl,
        custom_subcategory=custom_subcat,
        name=cleaned_name,
        code="",
        sort_order=resolved_sort,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    data = get_day_department_estimate(
        production_id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )
    for sub in data["subcategories"]:
        if sub["id"] == sub_obj.id:
            return sub
    return None


@transaction.atomic
def update_day_department_subcategory(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    subcategory_id,
    organization,
    *,
    name=None,
    sort_order=None,
    user=None,
):
    _, schedule = _lock_writable_schedule(production_id, schedule_id, organization)
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    sub_obj = (
        ScheduleSubcategory.objects.select_for_update()
        .filter(pk=subcategory_id, day_department=day_dept)
        .first()
    )
    if sub_obj is None:
        raise NotFound("Subcategory not found in this day department.")

    update_fields = ["updated_at"]

    if name is not None:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise _validation_error(
                "Subcategory name is required.",
                code="SUBCATEGORY_NAME_REQUIRED",
                field="name",
            )
        if (
            ScheduleSubcategory.objects.filter(day_department=day_dept)
            .exclude(pk=sub_obj.pk)
            .annotate(norm=Lower(Trim("name")))
            .filter(norm=_normalized_name(cleaned_name))
            .exists()
        ):
            raise _validation_error(
                f'A subcategory named "{cleaned_name}" already exists under {day_dept.name}.',
                code="DUPLICATE_SUBCATEGORY",
                field="name",
            )
        sub_obj.name = cleaned_name
        update_fields.append("name")

    if sort_order is not None:
        sub_obj.sort_order = sort_order
        update_fields.append("sort_order")

    sub_obj.save(update_fields=update_fields)
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    data = get_day_department_estimate(
        production_id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )
    for sub in data["subcategories"]:
        if sub["id"] == sub_obj.id:
            return sub
    return None


@transaction.atomic
def delete_day_department_subcategory(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    subcategory_id,
    organization,
    *,
    reason="",
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    sub_obj = (
        ScheduleSubcategory.objects.select_for_update()
        .filter(pk=subcategory_id, day_department=day_dept)
        .first()
    )
    if sub_obj is None:
        raise NotFound("Subcategory not found in this day department.")

    if sub_obj.items.filter(
        is_active=True,
        shared_cost_allocation__isnull=False,
    ).exists():
        raise _validation_error(
            f'Cannot remove subcategory "{sub_obj.name}" because it contains a '
            f"Shared Cost allocation.",
            code="SHARED_COST_ITEM_LOCKED",
        )

    for item in sub_obj.items.filter(is_active=True).prefetch_related("components"):
        create_estimate_revision(
            production=production,
            schedule=schedule,
            shooting_day=day,
            day_department=day_dept,
            estimate_item=item,
            department_name=day_dept.name,
            subcategory_name=sub_obj.name,
            item_name=item.item_name,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=item.estimated_amount,
            new_amount=None,
            previous_state=build_estimate_item_snapshot(item),
            new_state=None,
            reason=reason or f'Subcategory "{sub_obj.name}" removed',
            changed_by=user,
        )

    sub_obj.delete()
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])


def _create_item_and_revision(
    *,
    production,
    schedule,
    day,
    day_dept,
    sub_obj,
    item_payload,
    sort_order,
    reason="",
    user=None,
):
    item_name = (item_payload.get("item_name") or "").strip()
    if not item_name:
        raise _validation_error(
            "Estimate item name is required.",
            code="ITEM_NAME_REQUIRED",
            field="item_name",
        )
    calc = compute_estimate_item_amounts(item_payload)
    item_obj = ScheduleEstimateItem.objects.create(
        subcategory=sub_obj,
        item_name=item_name,
        group_label=(item_payload.get("group_label") or "").strip(),
        calculation_mode=calc["calculation_mode"],
        base_mode=calc["base_mode"],
        quantity=calc["quantity"],
        unit=calc["unit"],
        rate=calc["rate"],
        fixed_amount=calc["fixed_amount"],
        base_amount=calc["base_amount"],
        components_total=calc["components_total"],
        estimated_amount=calc["estimated_amount"],
        original_estimated_amount=calc["estimated_amount"],
        sort_order=sort_order,
        notes=(item_payload.get("notes") or "").strip(),
        created_by=user,
        updated_by=user,
    )
    if calc["components"]:
        ScheduleEstimateItemComponent.objects.bulk_create(
            [
                ScheduleEstimateItemComponent(
                    estimate_item=item_obj,
                    component_type=c["component_type"],
                    label=c["label"],
                    amount=c["amount"],
                    sort_order=c["sort_order"],
                )
                for c in calc["components"]
            ]
        )

    create_estimate_revision(
        production=production,
        schedule=schedule,
        shooting_day=day,
        day_department=day_dept,
        estimate_item=item_obj,
        department_name=day_dept.name,
        subcategory_name=sub_obj.name,
        item_name=item_obj.item_name,
        action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
        previous_amount=None,
        new_amount=item_obj.estimated_amount,
        previous_state=None,
        new_state=build_estimate_item_snapshot(item_obj),
        reason=reason,
        changed_by=user,
    )
    return item_obj


def _update_item_and_revision(
    *,
    production,
    schedule,
    day,
    day_dept,
    sub_obj,
    item_obj,
    item_payload,
    sort_order,
    reason="",
    user=None,
):
    item_name = (item_payload.get("item_name") or "").strip()
    if not item_name:
        raise _validation_error(
            "Estimate item name is required.",
            code="ITEM_NAME_REQUIRED",
            field="item_name",
        )

    prev_amount = item_obj.estimated_amount
    prev_state = build_estimate_item_snapshot(item_obj)
    calc = compute_estimate_item_amounts(item_payload)

    item_obj.subcategory = sub_obj
    item_obj.item_name = item_name
    item_obj.group_label = (item_payload.get("group_label") or "").strip()
    item_obj.calculation_mode = calc["calculation_mode"]
    item_obj.base_mode = calc["base_mode"]
    item_obj.quantity = calc["quantity"]
    item_obj.unit = calc["unit"]
    item_obj.rate = calc["rate"]
    item_obj.fixed_amount = calc["fixed_amount"]
    item_obj.base_amount = calc["base_amount"]
    item_obj.components_total = calc["components_total"]
    item_obj.estimated_amount = calc["estimated_amount"]
    item_obj.sort_order = sort_order
    item_obj.notes = (item_payload.get("notes") or "").strip()
    item_obj.updated_by = user
    item_obj.save(
        update_fields=[
            "subcategory",
            "item_name",
            "group_label",
            "calculation_mode",
            "base_mode",
            "quantity",
            "unit",
            "rate",
            "fixed_amount",
            "base_amount",
            "components_total",
            "estimated_amount",
            "sort_order",
            "notes",
            "updated_by",
            "updated_at",
        ]
    )

    item_obj.components.all().delete()
    if calc["components"]:
        ScheduleEstimateItemComponent.objects.bulk_create(
            [
                ScheduleEstimateItemComponent(
                    estimate_item=item_obj,
                    component_type=c["component_type"],
                    label=c["label"],
                    amount=c["amount"],
                    sort_order=c["sort_order"],
                )
                for c in calc["components"]
            ]
        )

    new_state = build_estimate_item_snapshot(item_obj)
    if new_state != prev_state:
        create_estimate_revision(
            production=production,
            schedule=schedule,
            shooting_day=day,
            day_department=day_dept,
            estimate_item=item_obj,
            department_name=day_dept.name,
            subcategory_name=sub_obj.name,
            item_name=item_obj.item_name,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            previous_amount=prev_amount,
            new_amount=item_obj.estimated_amount,
            previous_state=prev_state,
            new_state=new_state,
            reason=reason,
            changed_by=user,
        )
    return item_obj


def _delete_item_and_revision(
    *,
    production,
    schedule,
    day,
    day_dept,
    item_obj,
    reason="",
    user=None,
):
    if item_obj.shared_cost_allocation_id is not None:
        raise _validation_error(
            f'Cannot delete "{item_obj.item_name}" because it is managed by '
            f"a Shared Cost allocation.",
            code="SHARED_COST_ITEM_LOCKED",
        )

    prev_state = build_estimate_item_snapshot(item_obj)
    prev_amount = item_obj.estimated_amount
    sub_name = item_obj.subcategory.name

    create_estimate_revision(
        production=production,
        schedule=schedule,
        shooting_day=day,
        day_department=day_dept,
        estimate_item=item_obj,
        department_name=day_dept.name,
        subcategory_name=sub_name,
        item_name=item_obj.item_name,
        action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
        previous_amount=prev_amount,
        new_amount=None,
        previous_state=prev_state,
        new_state=None,
        reason=reason,
        changed_by=user,
    )
    item_obj.delete()


@transaction.atomic
def create_estimate_item(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    subcategory_id,
    organization,
    *,
    payload,
    reason="",
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    sub_obj = (
        ScheduleSubcategory.objects.select_for_update()
        .filter(pk=subcategory_id, day_department=day_dept)
        .first()
    )
    if sub_obj is None:
        raise NotFound("Subcategory not found in this day department.")

    sort_order = payload.get("sort_order")
    if sort_order is None:
        max_sort = (
            ScheduleEstimateItem.objects.filter(subcategory=sub_obj).aggregate(
                m=Max("sort_order")
            )["m"]
            or 0
        )
        sort_order = max_sort + 10

    _create_item_and_revision(
        production=production,
        schedule=schedule,
        day=day,
        day_dept=day_dept,
        sub_obj=sub_obj,
        item_payload=payload,
        sort_order=sort_order,
        reason=reason,
        user=user,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_day_department_estimate(
        production.id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )


@transaction.atomic
def update_estimate_item(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    item_id,
    organization,
    *,
    payload,
    reason="",
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    item_obj = (
        ScheduleEstimateItem.objects.select_for_update()
        .select_related("subcategory")
        .prefetch_related("components")
        .filter(
            pk=item_id,
            subcategory__day_department=day_dept,
            is_active=True,
        )
        .first()
    )
    if item_obj is None:
        raise NotFound("Estimate item not found in this day department.")

    if item_obj.shared_cost_allocation_id is not None:
        raise _validation_error(
            f'"{item_obj.item_name}" is linked to a multi-day Shared Cost. '
            f"Edit or remove it through Shared Costs.",
            code="SHARED_COST_ITEM_LOCKED",
        )

    target_sub = item_obj.subcategory
    if payload.get("subcategory_id") is not None:
        target_sub = ScheduleSubcategory.objects.filter(
            pk=payload["subcategory_id"],
            day_department=day_dept,
        ).first()
        if target_sub is None:
            raise _validation_error(
                "Target subcategory does not belong to this day department.",
                code="SUBCATEGORY_NOT_FOUND",
                field="subcategory_id",
            )

    merged_payload = {
        "item_name": item_obj.item_name,
        "group_label": item_obj.group_label,
        "calculation_mode": item_obj.calculation_mode,
        "base_mode": item_obj.base_mode,
        "quantity": item_obj.quantity,
        "unit": item_obj.unit,
        "rate": item_obj.rate,
        "fixed_amount": item_obj.fixed_amount,
        "notes": item_obj.notes,
        "components": [
            {
                "component_type": comp.component_type,
                "label": comp.label,
                "amount": comp.amount,
                "sort_order": comp.sort_order,
            }
            for comp in item_obj.components.all()
        ],
    }
    merged_payload.update(payload)

    _update_item_and_revision(
        production=production,
        schedule=schedule,
        day=day,
        day_dept=day_dept,
        sub_obj=target_sub,
        item_obj=item_obj,
        item_payload=merged_payload,
        sort_order=payload.get("sort_order", item_obj.sort_order),
        reason=reason,
        user=user,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_day_department_estimate(
        production.id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )


@transaction.atomic
def delete_estimate_item(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    item_id,
    organization,
    *,
    reason="",
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_department_budget_active_for_schedule_write(day_dept.department_budget)

    item_obj = (
        ScheduleEstimateItem.objects.select_for_update()
        .select_related("subcategory")
        .prefetch_related("components")
        .filter(
            pk=item_id,
            subcategory__day_department=day_dept,
            is_active=True,
        )
        .first()
    )
    if item_obj is None:
        raise NotFound("Estimate item not found in this day department.")

    _delete_item_and_revision(
        production=production,
        schedule=schedule,
        day=day,
        day_dept=day_dept,
        item_obj=item_obj,
        reason=reason,
        user=user,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_day_department_estimate(
        production.id,
        schedule.id,
        day.id,
        day_dept.id,
        organization,
    )


# ============================================================
# SHARED COSTS & ALLOCATION SYNC (ANTI-DOUBLE-COUNTING)
# ============================================================

def _serialize_shared_cost(shared_cost):
    dept_budget = shared_cost.department_budget
    csub = shared_cost.custom_subcategory
    subcat_name = (
        shared_cost.subcategory_template.name
        if shared_cost.subcategory_template
        else (csub.name if csub else "")
    )
    return {
        "id": shared_cost.id,
        "schedule_id": shared_cost.schedule_id,
        "title": shared_cost.title,
        "department_budget_id": dept_budget.id,
        "department_template_id": dept_budget.department_template_id,
        "is_custom_department": dept_budget.department_template_id is None,
        "department_name": dept_budget.name,
        "subcategory_template_id": shared_cost.subcategory_template_id,
        "custom_subcategory_id": shared_cost.custom_subcategory_id,
        "custom_subcategory_name": csub.name if csub else "",
        "subcategory_name": subcat_name,
        "total_amount": shared_cost.total_amount,
        "allocation_method": shared_cost.allocation_method,
        "notes": shared_cost.notes,
        "allocations": [
            {
                "id": alloc.id,
                "shooting_day_id": alloc.shooting_day_id,
                "day_number": alloc.shooting_day.day_number,
                "shoot_date": alloc.shooting_day.shoot_date,
                "allocated_amount": alloc.allocated_amount,
                "estimate_item_id": (
                    alloc.estimate_item.id
                    if hasattr(alloc, "estimate_item") and alloc.estimate_item
                    else None
                ),
            }
            for alloc in shared_cost.allocations.select_related(
                "shooting_day",
                "estimate_item",
            ).order_by("shooting_day__day_number", "id")
        ],
        "created_at": shared_cost.created_at,
        "updated_at": shared_cost.updated_at,
    }


def list_shared_costs(production_id, schedule_id, organization):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    shared_costs = (
        ScheduleSharedCost.objects.filter(schedule=schedule)
        .select_related(
            "department_budget__custom_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("allocations__shooting_day", "allocations__estimate_item")
        .order_by("-created_at", "id")
    )
    return [_serialize_shared_cost(sc) for sc in shared_costs]


def get_shared_cost_detail(production_id, schedule_id, shared_cost_id, organization):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    sc = (
        ScheduleSharedCost.objects.filter(pk=shared_cost_id, schedule=schedule)
        .select_related(
            "department_budget__custom_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("allocations__shooting_day", "allocations__estimate_item")
        .first()
    )
    if sc is None:
        raise NotFound("Shared cost not found in this schedule.")
    return _serialize_shared_cost(sc)


def _resolve_shared_cost_targets(
    production,
    schedule,
    payload,
    *,
    existing=None,
    user=None,
):
    dept_budget_id = payload.get(
        "department_budget_id",
        existing.department_budget_id if existing else None,
    )
    if dept_budget_id is None:
        raise _validation_error(
            "department_budget_id is required.",
            code="DEPARTMENT_BUDGET_REQUIRED",
            field="department_budget_id",
        )

    dept_budget = (
        _active_schedule_department_budgets_qs(production)
        .filter(pk=dept_budget_id)
        .first()
    )
    if dept_budget is None:
        raise _validation_error(
            "Department was not found in this production's active Budget departments.",
            code="DEPARTMENT_BUDGET_NOT_FOUND",
            field="department_budget_id",
        )

    has_target_input = any(
        k in payload
        for k in ("subcategory_template_id", "custom_subcategory_id", "custom_subcategory_name")
    )
    if existing is not None and not has_target_input:
        subcat_tmpl_id = existing.subcategory_template_id
        custom_subcat_id = existing.custom_subcategory_id
        custom_subcat_name = ""
    else:
        subcat_tmpl_id = payload.get("subcategory_template_id")
        custom_subcat_id = payload.get("custom_subcategory_id")
        custom_subcat_name = (payload.get("custom_subcategory_name") or "").strip()

    chosen_count = (
        int(subcat_tmpl_id is not None)
        + int(custom_subcat_id is not None)
        + int(custom_subcat_name != "")
    )
    if chosen_count != 1:
        raise _validation_error(
            "Provide exactly one of subcategory_template_id, custom_subcategory_id, "
            "or custom_subcategory_name.",
            code="INVALID_SUBCATEGORY_TARGET",
        )

    subcat_tmpl = None
    custom_subcat = None
    if subcat_tmpl_id is not None:
        if dept_budget.department_template_id is None:
            raise _validation_error(
                "Built-in subcategory templates cannot be used with a custom "
                "Budget department.",
                code="INVALID_SUBCATEGORY_TARGET",
                field="subcategory_template_id",
            )
        subcat_tmpl = ScheduleSubcategoryTemplate.objects.filter(
            pk=subcat_tmpl_id,
            department_template_id=dept_budget.department_template_id,
            is_active=True,
        ).first()
        if subcat_tmpl is None:
            raise _validation_error(
                "Subcategory template does not belong to the selected department.",
                code="SUBCATEGORY_TEMPLATE_NOT_FOUND",
                field="subcategory_template_id",
            )
    elif custom_subcat_id is not None:
        custom_subcat = ScheduleCustomSubcategory.objects.filter(
            pk=custom_subcat_id,
            production=production,
            department_budget=dept_budget,
            is_active=True,
        ).first()
        if custom_subcat is None:
            raise _validation_error(
                "Custom subcategory does not belong to the selected department "
                "in this production.",
                code="CUSTOM_SUBCATEGORY_NOT_FOUND",
                field="custom_subcategory_id",
            )
    else:
        custom_subcat, _ = _get_or_create_custom_subcategory_locked(
            production,
            dept_budget,
            custom_subcat_name,
            user=user,
        )

    return dept_budget, subcat_tmpl, custom_subcat


def _compute_equal_split_allocations(total_amount, days):
    total_paise = int((total_amount * 100).to_integral_value(rounding=ROUND_HALF_UP))
    base_paise, remainder = divmod(total_paise, len(days))
    allocations = []
    for idx, day in enumerate(days):
        paise = base_paise + (remainder if idx == len(days) - 1 else 0)
        allocations.append((day, (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"))))
    return allocations


def _get_or_create_day_subcategory_for_shared_cost(day_dept, shared_cost):
    if shared_cost.subcategory_template_id is not None:
        sub = ScheduleSubcategory.objects.filter(
            day_department=day_dept,
            subcategory_template_id=shared_cost.subcategory_template_id,
        ).first()
        if sub is not None:
            return sub
        tmpl = shared_cost.subcategory_template
        return ScheduleSubcategory.objects.create(
            day_department=day_dept,
            subcategory_template=tmpl,
            custom_subcategory=None,
            name=tmpl.name,
            code=tmpl.code,
            sort_order=tmpl.sort_order,
        )

    csub = shared_cost.custom_subcategory
    sub = ScheduleSubcategory.objects.filter(
        day_department=day_dept,
        custom_subcategory=csub,
    ).first()
    if sub is not None:
        return sub

    norm = _normalized_name(csub.name)
    sub = (
        ScheduleSubcategory.objects.filter(day_department=day_dept)
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=norm)
        .first()
    )
    if sub is not None:
        return sub

    max_order = (
        ScheduleSubcategory.objects.filter(day_department=day_dept).aggregate(
            m=Max("sort_order")
        )["m"]
        or 200
    )
    return ScheduleSubcategory.objects.create(
        day_department=day_dept,
        subcategory_template=None,
        custom_subcategory=csub,
        name=csub.name,
        code="",
        sort_order=max(csub.sort_order, max_order + 10),
    )


def _remove_linked_shared_item(
    *,
    production,
    schedule,
    alloc,
    user,
    action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
    reason="",
):
    item = getattr(alloc, "estimate_item", None)
    if item is None:
        return

    sub = item.subcategory
    day_dept = sub.day_department
    day = day_dept.shooting_day

    create_estimate_revision(
        production=production,
        schedule=schedule,
        shooting_day=day,
        day_department=day_dept,
        estimate_item=item,
        department_name=day_dept.name,
        subcategory_name=sub.name,
        item_name=item.item_name,
        action_type=action_type,
        previous_amount=item.estimated_amount,
        new_amount=None,
        previous_state=build_estimate_item_snapshot(item),
        new_state=None,
        reason=reason,
        changed_by=user,
    )
    item.delete()

    if not sub.items.filter(is_active=True).exists():
        sub.delete()


def _sync_shared_cost_allocations(
    *,
    production,
    schedule,
    shared_cost,
    day_allocations,
    is_create,
    user=None,
):
    old_allocs = {
        alloc.shooting_day_id: alloc
        for alloc in ScheduleSharedCostAllocation.objects.filter(
            shared_cost=shared_cost
        ).select_related(
            "shooting_day",
            "estimate_item__subcategory__day_department",
        )
    }

    target_day_ids = {day.id for day, _ in day_allocations}

    # Remove old allocations no longer included
    for old_day_id, old_alloc in old_allocs.items():
        if old_day_id not in target_day_ids:
            _remove_linked_shared_item(
                production=production,
                schedule=schedule,
                alloc=old_alloc,
                user=user,
                action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
                reason=f"Removed Day from shared cost '{shared_cost.title}'",
            )
            old_alloc.delete()

    # Upsert allocations and linked ScheduleEstimateItems
    for day, amount in day_allocations:
        day_dept, _ = _get_or_create_day_department(
            day,
            department_budget=shared_cost.department_budget,
        )
        subcat = _get_or_create_day_subcategory_for_shared_cost(
            day_dept,
            shared_cost,
        )

        alloc = old_allocs.get(day.id)
        if alloc is None:
            alloc = ScheduleSharedCostAllocation.objects.create(
                shared_cost=shared_cost,
                shooting_day=day,
                allocated_amount=amount,
            )
        else:
            alloc.allocated_amount = amount
            alloc.save(update_fields=["allocated_amount"])

        existing_item = ScheduleEstimateItem.objects.filter(
            shared_cost_allocation=alloc
        ).first()

        if existing_item is not None:
            prev_amount = existing_item.estimated_amount
            prev_state = build_estimate_item_snapshot(existing_item)
            old_sub = existing_item.subcategory

            existing_item.subcategory = subcat
            existing_item.item_name = shared_cost.title
            existing_item.calculation_mode = ScheduleEstimateItem.CalculationMode.FIXED
            existing_item.base_mode = None
            existing_item.quantity = None
            existing_item.unit = "Shared"
            existing_item.rate = None
            existing_item.fixed_amount = amount
            existing_item.base_amount = amount
            existing_item.components_total = ZERO
            existing_item.estimated_amount = amount
            existing_item.notes = shared_cost.notes
            existing_item.updated_by = user
            existing_item.save()

            if old_sub.id != subcat.id and not old_sub.items.filter(is_active=True).exists():
                old_sub.delete()

            new_state = build_estimate_item_snapshot(existing_item)
            if new_state != prev_state:
                create_estimate_revision(
                    production=production,
                    schedule=schedule,
                    shooting_day=day,
                    day_department=day_dept,
                    estimate_item=existing_item,
                    department_name=day_dept.name,
                    subcategory_name=subcat.name,
                    item_name=existing_item.item_name,
                    action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_UPDATED,
                    previous_amount=prev_amount,
                    new_amount=amount,
                    previous_state=prev_state,
                    new_state=new_state,
                    reason=f"Shared cost '{shared_cost.title}' updated",
                    changed_by=user,
                )
        else:
            max_sort = (
                ScheduleEstimateItem.objects.filter(subcategory=subcat).aggregate(
                    m=Max("sort_order")
                )["m"]
                or 0
            )
            new_item = ScheduleEstimateItem.objects.create(
                subcategory=subcat,
                item_name=shared_cost.title,
                calculation_mode=ScheduleEstimateItem.CalculationMode.FIXED,
                unit="Shared",
                fixed_amount=amount,
                base_amount=amount,
                components_total=ZERO,
                estimated_amount=amount,
                original_estimated_amount=amount,
                shared_cost_allocation=alloc,
                sort_order=max_sort + 10,
                notes=shared_cost.notes,
                created_by=user,
                updated_by=user,
            )
            create_estimate_revision(
                production=production,
                schedule=schedule,
                shooting_day=day,
                day_department=day_dept,
                estimate_item=new_item,
                department_name=day_dept.name,
                subcategory_name=subcat.name,
                item_name=new_item.item_name,
                action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_ALLOCATED,
                previous_amount=None,
                new_amount=amount,
                previous_state=None,
                new_state=build_estimate_item_snapshot(new_item),
                reason=(
                    f"Shared cost '{shared_cost.title}' allocated"
                    if is_create
                    else f"Day added to shared cost '{shared_cost.title}'"
                ),
                changed_by=user,
            )


def _validate_shared_cost_days_and_amounts(schedule, payload, total_amount):
    method = payload.get(
        "allocation_method",
        ScheduleSharedCost.AllocationMethod.EQUAL_SPLIT,
    )

    if method == ScheduleSharedCost.AllocationMethod.EQUAL_SPLIT:
        day_ids = payload.get("shooting_day_ids") or []
        if not day_ids:
            alloc_rows = payload.get("allocations") or []
            day_ids = [row.get("shooting_day_id") for row in alloc_rows]
        if not day_ids:
            raise _validation_error(
                "Select at least one shooting day for EQUAL_SPLIT allocation.",
                code="SHOOTING_DAYS_REQUIRED",
                field="shooting_day_ids",
            )
        if len(day_ids) != len(set(day_ids)):
            raise _validation_error(
                "Duplicate shooting days are not allowed in a shared cost.",
                code="DUPLICATE_SHOOTING_DAY",
                field="shooting_day_ids",
            )
        days = list(
            ShootingDay.objects.select_for_update()
            .filter(schedule=schedule, pk__in=day_ids)
            .order_by("day_number", "id")
        )
        if len(days) != len(day_ids):
            raise _validation_error(
                "One or more shooting days do not belong to this schedule.",
                code="INVALID_SHOOTING_DAY",
                field="shooting_day_ids",
            )
        for day in days:
            if day.status == ShootingDay.Status.CANCELLED:
                raise _validation_error(
                    f"Cannot allocate active shared costs to cancelled Day {day.day_number}.",
                    code="CANCELLED_DAY_FORBIDDEN",
                    field="shooting_day_ids",
                )
        return _compute_equal_split_allocations(total_amount, days)

    if method == ScheduleSharedCost.AllocationMethod.CUSTOM:
        raw_allocs = payload.get("allocations") or []
        if not raw_allocs:
            raise _validation_error(
                "Provide allocations for each shooting day when using CUSTOM split.",
                code="ALLOCATIONS_REQUIRED",
                field="allocations",
            )
        seen = set()
        day_ids = []
        amount_by_day_id = {}
        alloc_sum = ZERO

        for row in raw_allocs:
            did = row.get("shooting_day_id")
            if did in seen:
                raise _validation_error(
                    "Duplicate shooting_day_id in allocations.",
                    code="DUPLICATE_SHOOTING_DAY",
                    field="allocations",
                )
            seen.add(did)
            day_ids.append(did)
            amt = _to_non_negative_decimal(
                row.get("allocated_amount"),
                field_name="allocated_amount",
            )
            amount_by_day_id[did] = amt
            alloc_sum += amt

        if alloc_sum != total_amount:
            raise _validation_error(
                f"Sum of allocated amounts ({alloc_sum}) must equal total shared "
                f"cost ({total_amount}).",
                code="ALLOCATION_SUM_MISMATCH",
                field="allocations",
            )

        days = list(
            ShootingDay.objects.select_for_update()
            .filter(schedule=schedule, pk__in=day_ids)
            .order_by("day_number", "id")
        )
        if len(days) != len(day_ids):
            raise _validation_error(
                "One or more shooting days do not belong to this schedule.",
                code="INVALID_SHOOTING_DAY",
                field="allocations",
            )
        for day in days:
            if day.status == ShootingDay.Status.CANCELLED:
                raise _validation_error(
                    f"Cannot allocate active shared costs to cancelled Day {day.day_number}.",
                    code="CANCELLED_DAY_FORBIDDEN",
                    field="allocations",
                )
        return [(day, amount_by_day_id[day.id]) for day in days]

    raise _validation_error(
        f"Unsupported allocation_method: {method}.",
        code="INVALID_ALLOCATION_METHOD",
        field="allocation_method",
    )


@transaction.atomic
def create_shared_cost(
    production_id,
    schedule_id,
    organization,
    *,
    payload,
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    title = (payload.get("title") or "").strip()
    if not title:
        raise _validation_error(
            "Shared cost title is required.",
            code="TITLE_REQUIRED",
            field="title",
        )

    total_amount = _to_non_negative_decimal(
        payload.get("total_amount"),
        field_name="total_amount",
    )
    dept_budget, subcat_tmpl, custom_subcat = _resolve_shared_cost_targets(
        production,
        schedule,
        payload,
        user=user,
    )
    day_allocations = _validate_shared_cost_days_and_amounts(
        schedule,
        payload,
        total_amount,
    )

    shared_cost = ScheduleSharedCost.objects.create(
        schedule=schedule,
        department_budget=dept_budget,
        subcategory_template=subcat_tmpl,
        custom_subcategory=custom_subcat,
        title=title,
        total_amount=total_amount,
        allocation_method=payload.get(
            "allocation_method",
            ScheduleSharedCost.AllocationMethod.EQUAL_SPLIT,
        ),
        notes=(payload.get("notes") or "").strip(),
        created_by=user,
    )

    _sync_shared_cost_allocations(
        production=production,
        schedule=schedule,
        shared_cost=shared_cost,
        day_allocations=day_allocations,
        is_create=True,
        user=user,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_shared_cost_detail(
        production.id,
        schedule.id,
        shared_cost.id,
        organization,
    )


@transaction.atomic
def update_shared_cost(
    production_id,
    schedule_id,
    shared_cost_id,
    organization,
    *,
    payload,
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    shared_cost = (
        ScheduleSharedCost.objects.select_for_update()
        .filter(pk=shared_cost_id, schedule=schedule)
        .first()
    )
    if shared_cost is None:
        raise NotFound("Shared cost not found in this schedule.")

    title = (
        payload["title"].strip()
        if "title" in payload
        else shared_cost.title
    )
    if not title:
        raise _validation_error(
            "Shared cost title is required.",
            code="TITLE_REQUIRED",
            field="title",
        )

    total_amount = (
        _to_non_negative_decimal(
            payload["total_amount"],
            field_name="total_amount",
        )
        if "total_amount" in payload
        else shared_cost.total_amount
    )

    dept_budget, subcat_tmpl, custom_subcat = _resolve_shared_cost_targets(
        production,
        schedule,
        payload,
        existing=shared_cost,
        user=user,
    )

    target_changed = dept_budget != shared_cost.department_budget
    if target_changed:
        # Remove previous items if switching departments so no orphan items remain
        for old_alloc in shared_cost.allocations.select_related(
            "shooting_day",
            "estimate_item__subcategory__day_department",
        ):
            _remove_linked_shared_item(
                production=production,
                schedule=schedule,
                alloc=old_alloc,
                user=user,
                action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
                reason=f"Shared cost '{shared_cost.title}' department changed",
            )
            old_alloc.delete()

    merged_payload = dict(payload)
    if "allocation_method" not in merged_payload:
        merged_payload["allocation_method"] = shared_cost.allocation_method
    if (
        "shooting_day_ids" not in merged_payload
        and "allocations" not in merged_payload
    ):
        existing_allocs = list(
            shared_cost.allocations.order_by("shooting_day__day_number", "id")
        )
        merged_payload["shooting_day_ids"] = [
            a.shooting_day_id for a in existing_allocs
        ]
        merged_payload["allocations"] = [
            {
                "shooting_day_id": a.shooting_day_id,
                "allocated_amount": a.allocated_amount,
            }
            for a in existing_allocs
        ]

    day_allocations = _validate_shared_cost_days_and_amounts(
        schedule,
        merged_payload,
        total_amount,
    )

    shared_cost.title = title
    shared_cost.total_amount = total_amount
    shared_cost.department_budget = dept_budget
    shared_cost.subcategory_template = subcat_tmpl
    shared_cost.custom_subcategory = custom_subcat
    shared_cost.allocation_method = merged_payload["allocation_method"]
    if "notes" in payload:
        shared_cost.notes = (payload["notes"] or "").strip()
    shared_cost.save()

    _sync_shared_cost_allocations(
        production=production,
        schedule=schedule,
        shared_cost=shared_cost,
        day_allocations=day_allocations,
        is_create=False,
        user=user,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_shared_cost_detail(
        production.id,
        schedule.id,
        shared_cost.id,
        organization,
    )


@transaction.atomic
def delete_shared_cost(
    production_id,
    schedule_id,
    shared_cost_id,
    organization,
    *,
    user=None,
):
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    shared_cost = (
        ScheduleSharedCost.objects.select_for_update()
        .filter(pk=shared_cost_id, schedule=schedule)
        .first()
    )
    if shared_cost is None:
        raise NotFound("Shared cost not found in this schedule.")

    for alloc in shared_cost.allocations.select_related(
        "shooting_day",
        "estimate_item__subcategory__day_department",
    ):
        _remove_linked_shared_item(
            production=production,
            schedule=schedule,
            alloc=alloc,
            user=user,
            action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
            reason=f"Shared cost '{shared_cost.title}' deleted",
        )

    shared_cost.delete()
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])


# ============================================================
# REVISION HISTORY & READ-ONLY COMPARISON (EXPENSE BOUNDARY)
# ============================================================

def list_schedule_revisions(
    production_id,
    schedule_id,
    organization,
    *,
    shooting_day_id=None,
    day_department_id=None,
    estimate_item_id=None,
):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)

    qs = ScheduleEstimateRevision.objects.filter(schedule=schedule).select_related(
        "changed_by",
        "shooting_day",
    )
    if shooting_day_id is not None:
        qs = qs.filter(shooting_day_id=shooting_day_id)
    if day_department_id is not None:
        qs = qs.filter(day_department_id=day_department_id)
    if estimate_item_id is not None:
        qs = qs.filter(Q(estimate_item_id=estimate_item_id) | Q(estimate_item_id_snapshot=estimate_item_id))

    return [
        {
            "id": rev.id,
            "schedule_id": rev.schedule_id,
            "shooting_day_id": rev.shooting_day_id,
            "day_number": rev.shooting_day.day_number if rev.shooting_day else None,
            "day_department_id": rev.day_department_id,
            "estimate_item_id": rev.estimate_item_id,
            "department_name": rev.department_name_snapshot,
            "subcategory_name": rev.subcategory_name_snapshot,
            "item_name": rev.item_name_snapshot,
            "revision_number": rev.revision_number,
            "action_type": rev.action_type,
            "previous_amount": rev.previous_amount,
            "new_amount": rev.new_amount,
            "previous_state": rev.previous_state,
            "new_state": rev.new_state,
            "reason": rev.reason,
            "changed_by_email": rev.changed_by.email if rev.changed_by else None,
            "created_at": rev.created_at,
        }
        for rev in qs[:200]
    ]


class ScheduleActualExpenseAdapter:
    """
    Clean integration boundary for the future Expense Module.
    Until the Expense Module is implemented, returns no actuals so missing
    expenses are always reported as NOT_RECORDED and never as zero savings.
    """

    @staticmethod
    def fetch_schedule_actuals(schedule):
        return {
            "has_expense_module": False,
            "item_actuals": {},
            "unplanned_expenses": [],
        }


_COMPARISON_CREATE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.INITIAL,
        ScheduleEstimateRevision.ActionType.ITEM_CREATED,
        ScheduleEstimateRevision.ActionType.SHARED_COST_ALLOCATED,
    }
)
_COMPARISON_UPDATE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
        ScheduleEstimateRevision.ActionType.SHARED_COST_UPDATED,
    }
)
_COMPARISON_DELETE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.ITEM_DELETED,
        ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
    }
)
_COMPARISON_ITEM_ACTIONS = (
    _COMPARISON_CREATE_ACTIONS
    | _COMPARISON_UPDATE_ACTIONS
    | _COMPARISON_DELETE_ACTIONS
)


def _parse_quantized_decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not parsed.is_finite():
        return None
    exponent = parsed.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        return None
    return parsed.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _validate_revision_state_amount(state, expected_amount, *, expect_dict=True):
    if state is None:
        return not expect_dict
    if not isinstance(state, dict):
        return False
    if "estimated_amount" not in state or state["estimated_amount"] is None:
        return False
    parsed_est = _parse_quantized_decimal(state["estimated_amount"])
    if parsed_est is None or parsed_est != expected_amount:
        return False
    if (
        "base_amount" in state
        and state["base_amount"] is not None
        and "components_total" in state
        and state["components_total"] is not None
    ):
        parsed_base = _parse_quantized_decimal(state["base_amount"])
        parsed_comp = _parse_quantized_decimal(state["components_total"])
        if parsed_base is None or parsed_comp is None:
            return False
        if (parsed_base + parsed_comp).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ) != parsed_est:
            return False
    return True


def _validate_creation_revision(rev):
    if rev.revision_number is None or rev.revision_number < 1:
        return False, "Invalid revision number on creation revision."
    if rev.previous_amount is not None or rev.previous_state is not None:
        return False, "Creation revision must not contain previous amount or state."
    if rev.new_amount is None or rev.new_amount < ZERO:
        return False, "Creation revision has missing or negative initial amount."
    if not _validate_revision_state_amount(
        rev.new_state, rev.new_amount, expect_dict=True
    ):
        return False, "Creation revision amount is inconsistent with new_state."
    return True, ""


def _validate_transition_revision(prev_rev, rev):
    if rev.revision_number is None or rev.revision_number < 1:
        return False, "Invalid revision number in item history."
    if rev.revision_number != prev_rev.revision_number + 1:
        if rev.revision_number == prev_rev.revision_number:
            return False, "Duplicate revision number in item history."
        if rev.revision_number < prev_rev.revision_number:
            return False, "Incorrect revision chronology in revision numbers."
        return False, "Missing revision number gap in item history."

    if (
        prev_rev.shooting_day_id is not None
        and rev.shooting_day_id is not None
        and rev.shooting_day_id != prev_rev.shooting_day_id
    ):
        return False, "Inconsistent shooting day across item revision chain."

    if (
        prev_rev.day_department_id is not None
        and rev.day_department_id is not None
        and rev.day_department_id != prev_rev.day_department_id
    ):
        return False, "Inconsistent day department across item revision chain."

    if rev.previous_amount is None or rev.previous_amount != prev_rev.new_amount:
        return False, "Revision previous_amount does not match preceding new_amount."

    if rev.previous_state != prev_rev.new_state:
        return False, "Revision previous_state does not match preceding new_state."

    if not _validate_revision_state_amount(
        rev.previous_state, rev.previous_amount, expect_dict=True
    ):
        return False, "Revision previous_amount is inconsistent with previous_state."

    if rev.action_type in _COMPARISON_UPDATE_ACTIONS:
        if rev.new_amount is None or rev.new_amount < ZERO:
            return False, "Update revision has missing or negative new_amount."
        if not _validate_revision_state_amount(
            rev.new_state, rev.new_amount, expect_dict=True
        ):
            return False, "Update revision new_amount is inconsistent with new_state."
    elif rev.action_type in _COMPARISON_DELETE_ACTIONS:
        if rev.new_amount is not None or rev.new_state is not None:
            return False, "Deletion revision must not contain new_amount or new_state."
    else:
        return False, "Unexpected revision action type in item history."

    return True, ""


def _validate_snapshot_revision_chain(grp):
    """
    Validate the complete snapshot-ID revision chain for a deleted item:
    creation/update/deletion counts, chronology, per-item revision_number +1
    continuity, previous/new state & amount chaining, and internal consistency.
    """
    if not grp:
        return False, "Empty revision history."

    create_revs = [r for r in grp if r.action_type in _COMPARISON_CREATE_ACTIONS]
    delete_revs = [r for r in grp if r.action_type in _COMPARISON_DELETE_ACTIONS]

    if not create_revs:
        return False, "Missing creation revision for snapshot item."
    if len(create_revs) > 1:
        return False, "Duplicate creation revisions found in snapshot history."
    if not delete_revs:
        return False, "Missing deletion revision for non-active snapshot item."
    if len(delete_revs) > 1:
        return False, "Duplicate deletion revisions found in snapshot history."

    if grp[0].action_type not in _COMPARISON_CREATE_ACTIONS:
        return (
            False,
            "Incorrect revision chronology: creation must be the first revision.",
        )
    if grp[-1].action_type not in _COMPARISON_DELETE_ACTIONS:
        return (
            False,
            "Incorrect revision chronology or revision recorded after deletion.",
        )

    for mid_rev in grp[1:-1]:
        if mid_rev.action_type not in _COMPARISON_UPDATE_ACTIONS:
            return False, "Unexpected non-update revision inside snapshot history."

    non_null_day_ids = {
        r.shooting_day_id for r in grp if r.shooting_day_id is not None
    }
    if len(non_null_day_ids) > 1:
        return False, "Inconsistent shooting day across snapshot revision chain."

    non_null_dept_ids = {
        r.day_department_id for r in grp if r.day_department_id is not None
    }
    if len(non_null_dept_ids) > 1:
        return (
            False,
            "Inconsistent day department across snapshot revision chain.",
        )

    valid_create, reason = _validate_creation_revision(grp[0])
    if not valid_create:
        return False, reason

    for idx in range(1, len(grp)):
        valid_step, reason = _validate_transition_revision(grp[idx - 1], grp[idx])
        if not valid_step:
            return False, reason

    return True, ""


def _extract_revision_calc_mode(rev, fallback_rev=None):
    for candidate in (rev, fallback_rev):
        if candidate is None:
            continue
        for state in (candidate.new_state, candidate.previous_state):
            if isinstance(state, dict) and state.get("calculation_mode"):
                return state["calculation_mode"]
    return ScheduleEstimateItem.CalculationMode.FIXED


def _same_legacy_department_scope(track, rev):
    if track["shooting_day_id"] != rev.shooting_day_id:
        return False
    if track["day_department_id"] is not None or rev.day_department_id is not None:
        return track["day_department_id"] == rev.day_department_id
    return track["department_name_norm"] == _normalized_name(
        rev.department_name_snapshot
    )


def _recover_deleted_items_for_comparison(schedule, active_item_ids):
    """
    Reconstruct deleted estimate items (including pre-0007 records with
    estimate_item_id=NULL and post-0007 records with estimate_item_id_snapshot)
    from immutable ScheduleEstimateRevision history.

    Guarantees:
    - Never double-counts active items (revisions linked to active_item_ids are skipped).
    - Validates complete snapshot-ID revision chains (chronology, revision-number
      continuity, state/amount chaining, and creation/deletion consistency) before
      recovering any item.
    - Uses deterministic state/revision-number continuity for legacy (snapshot=None)
      and mixed pre/post-0007 histories.
    - Marks malformed, orphaned, or ambiguous histories explicitly and excludes them
      from financial totals instead of guessing or inventing values.
    """
    revs = list(
        ScheduleEstimateRevision.objects.filter(
            schedule=schedule,
            action_type__in=_COMPARISON_ITEM_ACTIONS,
        )
        .select_related(
            "shooting_day",
            "day_department__department_budget__custom_department__department_template",
        )
        .order_by("created_at", "id")
    )

    candidate_revs = []
    for rev in revs:
        if rev.shooting_day is not None and rev.shooting_day.status == ShootingDay.Status.CANCELLED:
            continue
        if (
            rev.estimate_item_id in active_item_ids
            or rev.estimate_item_id_snapshot in active_item_ids
        ):
            continue
        candidate_revs.append(rev)

    # 1. Partition post-0007 snapshot histories that contain a creation revision
    snapshot_groups = {}
    complete_snapshot_ids = set()
    for rev in candidate_revs:
        snap_id = rev.estimate_item_id_snapshot
        if snap_id is not None:
            snapshot_groups.setdefault(snap_id, []).append(rev)
            if rev.action_type in _COMPARISON_CREATE_ACTIONS:
                complete_snapshot_ids.add(snap_id)

    recovered_items = []
    ambiguous_histories = []

    for snap_id in sorted(complete_snapshot_ids):
        grp = snapshot_groups[snap_id]
        is_valid, invalid_reason = _validate_snapshot_revision_chain(grp)
        if not is_valid:
            ambiguous_histories.append(
                {
                    "shooting_day_id": grp[0].shooting_day_id,
                    "department_name": grp[0].department_name_snapshot,
                    "subcategory_name": grp[0].subcategory_name_snapshot,
                    "item_name": grp[-1].item_name_snapshot or grp[0].item_name_snapshot,
                    "revision_ids": [r.id for r in grp],
                    "reason": invalid_reason,
                }
            )
            continue

        initial_rev = grp[0]
        final_rev = grp[-1]
        recovered_items.append(
            {
                "id": snap_id,
                "shooting_day_id": final_rev.shooting_day_id or initial_rev.shooting_day_id,
                "day_department": final_rev.day_department or initial_rev.day_department,
                "department_name": (
                    final_rev.department_name_snapshot
                    or initial_rev.department_name_snapshot
                ),
                "subcategory_name": (
                    final_rev.subcategory_name_snapshot
                    or initial_rev.subcategory_name_snapshot
                ),
                "item_name": (
                    final_rev.item_name_snapshot or initial_rev.item_name_snapshot
                ),
                "calculation_mode": _extract_revision_calc_mode(initial_rev, final_rev),
                "original_estimate": initial_rev.new_amount,
            }
        )

    # 2. Deterministic chain matching for legacy (snapshot=None) & mixed pre/post-0007 revisions
    legacy_revs = [
        rev
        for rev in candidate_revs
        if rev.estimate_item_id_snapshot not in complete_snapshot_ids
    ]

    open_tracks = []
    closed_tracks = []
    for rev in legacy_revs:
        if rev.action_type in _COMPARISON_CREATE_ACTIONS:
            valid_create, create_reason = _validate_creation_revision(rev)
            open_tracks.append(
                {
                    "shooting_day_id": rev.shooting_day_id,
                    "day_department_id": rev.day_department_id,
                    "day_department": rev.day_department,
                    "department_name_norm": _normalized_name(rev.department_name_snapshot),
                    "snapshot_id": rev.estimate_item_id_snapshot,
                    "initial_rev": rev,
                    "initial_amount": rev.new_amount if valid_create else None,
                    "latest_rev": rev,
                    "latest_amount": rev.new_amount,
                    "latest_state": rev.new_state,
                    "next_rev_num": (rev.revision_number + 1) if rev.revision_number is not None else None,
                    "revision_ids": [rev.id],
                    "ambiguous": not valid_create,
                    "ambiguity_reason": "" if valid_create else create_reason,
                    "closed": False,
                }
            )
            continue

        # UPDATE or DELETE revision
        snap_id = rev.estimate_item_id_snapshot
        matched_tracks = []
        if snap_id is not None:
            matched_tracks = [
                t
                for t in open_tracks
                if not t["closed"] and t["snapshot_id"] == snap_id
            ]
            if not matched_tracks:
                closed_same_snap = [
                    t for t in closed_tracks if t["snapshot_id"] == snap_id
                ]
                if closed_same_snap:
                    for t in closed_same_snap:
                        t["ambiguous"] = True
                        t["revision_ids"].append(rev.id)
                        t["ambiguity_reason"] = (
                            "Revision recorded after item deletion."
                        )
                    ambiguous_histories.append(
                        {
                            "shooting_day_id": rev.shooting_day_id,
                            "department_name": rev.department_name_snapshot,
                            "subcategory_name": rev.subcategory_name_snapshot,
                            "item_name": rev.item_name_snapshot,
                            "revision_ids": [rev.id],
                            "reason": "Revision recorded after item deletion.",
                        }
                    )
                    continue

        if not matched_tracks:
            matched_tracks = [
                t
                for t in open_tracks
                if not t["closed"]
                and (t["snapshot_id"] is None or t["snapshot_id"] == snap_id)
                and _same_legacy_department_scope(t, rev)
                and t["next_rev_num"] == rev.revision_number
                and t["latest_amount"] == rev.previous_amount
                and t["latest_state"] == rev.previous_state
            ]

        if len(matched_tracks) == 1:
            track = matched_tracks[0]
            track["revision_ids"].append(rev.id)
            if track["snapshot_id"] is None and snap_id is not None:
                track["snapshot_id"] = snap_id

            valid_step, step_reason = _validate_transition_revision(
                track["latest_rev"], rev
            )
            if not valid_step:
                track["ambiguous"] = True
                if not track["ambiguity_reason"]:
                    track["ambiguity_reason"] = step_reason

            track["latest_rev"] = rev
            if track["next_rev_num"] is not None:
                track["next_rev_num"] += 1

            if rev.action_type in _COMPARISON_UPDATE_ACTIONS:
                track["latest_amount"] = rev.new_amount
                track["latest_state"] = rev.new_state
                if not valid_step:
                    ambiguous_histories.append(
                        {
                            "shooting_day_id": rev.shooting_day_id,
                            "department_name": rev.department_name_snapshot,
                            "subcategory_name": rev.subcategory_name_snapshot,
                            "item_name": rev.item_name_snapshot,
                            "revision_ids": list(track["revision_ids"]),
                            "reason": step_reason,
                        }
                    )
            else:
                track["closed"] = True
                closed_tracks.append(track)
        elif len(matched_tracks) > 1:
            for t in matched_tracks:
                t["ambiguous"] = True
                t["revision_ids"].append(rev.id)
                if not t["ambiguity_reason"]:
                    t["ambiguity_reason"] = (
                        "Multiple indistinguishable legacy item histories matched this "
                        "revision; excluded to avoid double-counting or wrong attribution."
                    )
                if rev.action_type in _COMPARISON_DELETE_ACTIONS:
                    t["closed"] = True
            ambiguous_histories.append(
                {
                    "shooting_day_id": rev.shooting_day_id,
                    "department_name": rev.department_name_snapshot,
                    "subcategory_name": rev.subcategory_name_snapshot,
                    "item_name": rev.item_name_snapshot,
                    "revision_ids": [rev.id],
                    "reason": (
                        "Multiple indistinguishable legacy item histories matched this "
                        "revision; excluded to avoid double-counting or wrong attribution."
                    ),
                }
            )
        else:
            ambiguous_histories.append(
                {
                    "shooting_day_id": rev.shooting_day_id,
                    "department_name": rev.department_name_snapshot,
                    "subcategory_name": rev.subcategory_name_snapshot,
                    "item_name": rev.item_name_snapshot,
                    "revision_ids": [rev.id],
                    "reason": "Orphaned revision without a matching initial creation revision.",
                }
            )

    for track in closed_tracks:
        final_rev = track["latest_rev"]
        init_rev = track["initial_rev"]
        if track["ambiguous"]:
            ambiguous_histories.append(
                {
                    "shooting_day_id": final_rev.shooting_day_id,
                    "department_name": final_rev.department_name_snapshot,
                    "subcategory_name": final_rev.subcategory_name_snapshot,
                    "item_name": final_rev.item_name_snapshot,
                    "revision_ids": list(track["revision_ids"]),
                    "reason": (
                        track["ambiguity_reason"]
                        or "Ambiguous or incomplete initial state in legacy revision chain."
                    ),
                }
            )
        else:
            recovered_items.append(
                {
                    "id": track["snapshot_id"],
                    "shooting_day_id": final_rev.shooting_day_id or init_rev.shooting_day_id,
                    "day_department": final_rev.day_department or init_rev.day_department,
                    "department_name": (
                        final_rev.department_name_snapshot
                        or init_rev.department_name_snapshot
                    ),
                    "subcategory_name": (
                        final_rev.subcategory_name_snapshot
                        or init_rev.subcategory_name_snapshot
                    ),
                    "item_name": (
                        final_rev.item_name_snapshot or init_rev.item_name_snapshot
                    ),
                    "calculation_mode": _extract_revision_calc_mode(init_rev, final_rev),
                    "original_estimate": track["initial_amount"],
                }
            )

    return recovered_items, ambiguous_histories


def get_schedule_comparison(production_id, schedule_id, organization):
    """
    Screen 5 read-only Estimate vs Actual comparison across departments,
    subcategories, line items, and shooting days.

    Original Estimate preserves initial estimates across active, updated, and
    deleted items (recovered deterministically from immutable revision history).
    Revised Estimate reflects active line items only.
    """
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    days = _load_schedule_tree(schedule)
    actuals_ctx = ScheduleActualExpenseAdapter.fetch_schedule_actuals(schedule)
    item_actuals = actuals_ctx["item_actuals"]
    unplanned_expenses = actuals_ctx["unplanned_expenses"]

    def _resolve_status_and_variance(revised, recorded_sum, recorded_count, total_lines):
        if recorded_count == 0:
            return None, None, "NOT_RECORDED"
        if recorded_count < total_lines:
            return recorded_sum, recorded_sum - revised, "PARTIALLY_RECORDED"
        return recorded_sum, recorded_sum - revised, "RECORDED"

    dept_map = {}
    day_stats = {}
    active_item_ids = set()
    sched_original = ZERO
    sched_revised = ZERO
    sched_actual_sum = ZERO
    sched_recorded_lines = 0
    sched_total_lines = 0

    for day in days:
        if day.status == ShootingDay.Status.CANCELLED:
            continue

        day_original = ZERO
        day_revised = ZERO
        day_actual_sum = ZERO
        day_recorded = 0
        day_lines = 0

        for dd in day.day_departments.all():
            dept_budget = dd.department_budget
            dept_key = f"DB:{dept_budget.id}"
            dept_entry = dept_map.setdefault(
                dept_key,
                {
                    "department_key": dept_key,
                    "department_budget_id": dept_budget.id,
                    "department_template_id": dept_budget.department_template_id,
                    "is_custom": dept_budget.department_template_id is None,
                    "name": dd.name,
                    "code": dd.code,
                    "sort_order": dd.sort_order,
                    "original_estimate": ZERO,
                    "revised_estimate": ZERO,
                    "actual_sum": ZERO,
                    "recorded_lines": 0,
                    "total_lines": 0,
                    "subcategories": {},
                },
            )

            for sub in dd.subcategories.all():
                sub_key = _normalized_name(sub.name)
                sub_entry = dept_entry["subcategories"].setdefault(
                    sub_key,
                    {
                        "name": sub.name,
                        "sort_order": sub.sort_order,
                        "original_estimate": ZERO,
                        "revised_estimate": ZERO,
                        "actual_sum": ZERO,
                        "recorded_lines": 0,
                        "total_lines": 0,
                        "items": [],
                    },
                )

                for item in sub.items.all():
                    active_item_ids.add(item.id)
                    orig = item.original_estimated_amount
                    rev = item.estimated_amount
                    item_actual = item_actuals.get(item.id)
                    has_actual = item_actual is not None

                    item_status = "RECORDED" if has_actual else "NOT_RECORDED"
                    item_variance = (item_actual - rev) if has_actual else None

                    sub_entry["items"].append(
                        {
                            "id": item.id,
                            "shooting_day_id": day.id,
                            "day_number": day.day_number,
                            "shoot_date": day.shoot_date,
                            "item_name": item.item_name,
                            "calculation_mode": item.calculation_mode,
                            "original_estimate": orig,
                            "revised_estimate": rev,
                            "actual_amount": item_actual,
                            "variance": item_variance,
                            "recording_status": item_status,
                        }
                    )

                    sub_entry["original_estimate"] += orig
                    sub_entry["revised_estimate"] += rev
                    sub_entry["total_lines"] += 1
                    dept_entry["original_estimate"] += orig
                    dept_entry["revised_estimate"] += rev
                    dept_entry["total_lines"] += 1
                    day_original += orig
                    day_revised += rev
                    day_lines += 1
                    sched_original += orig
                    sched_revised += rev
                    sched_total_lines += 1

                    if has_actual:
                        sub_entry["actual_sum"] += item_actual
                        sub_entry["recorded_lines"] += 1
                        dept_entry["actual_sum"] += item_actual
                        dept_entry["recorded_lines"] += 1
                        day_actual_sum += item_actual
                        day_recorded += 1
                        sched_actual_sum += item_actual
                        sched_recorded_lines += 1

        day_stats[day.id] = {
            "day": day,
            "original_estimate": day_original,
            "revised_estimate": day_revised,
            "actual_sum": day_actual_sum,
            "recorded_lines": day_recorded,
            "total_lines": day_lines,
        }

    recovered_deleted, ambiguous_histories = _recover_deleted_items_for_comparison(
        schedule,
        active_item_ids,
    )

    prod_dept_budgets_by_name = None
    for del_item in recovered_deleted:
        day_id = del_item["shooting_day_id"]
        if day_id not in day_stats:
            continue
        day_obj = day_stats[day_id]["day"]

        dd = del_item["day_department"]
        if dd is not None:
            dept_budget = dd.department_budget
            dept_key = f"DB:{dept_budget.id}"
            dept_name = dd.name
            dept_code = dd.code
            dept_sort = dd.sort_order
            dept_budget_id = dept_budget.id
            dept_tmpl_id = dept_budget.department_template_id
            is_custom = dept_tmpl_id is None
        else:
            if prod_dept_budgets_by_name is None:
                prod_dept_budgets_by_name = {
                    _normalized_name(db.name): db
                    for db in DepartmentBudget.objects.filter(
                        production=production
                    ).select_related("custom_department__department_template")
                }
            dept_name = del_item["department_name"] or "Deleted Department"
            matched_db = prod_dept_budgets_by_name.get(_normalized_name(dept_name))
            if matched_db is not None:
                dept_key = f"DB:{matched_db.id}"
                dept_name = matched_db.name
                dept_code = matched_db.code
                dept_sort = matched_db.sort_order
                dept_budget_id = matched_db.id
                dept_tmpl_id = matched_db.department_template_id
                is_custom = dept_tmpl_id is None
            else:
                dept_key = f"DEL:{_normalized_name(dept_name)}"
                dept_code = ""
                dept_sort = 9999
                dept_budget_id = None
                dept_tmpl_id = None
                is_custom = True

        dept_entry = dept_map.setdefault(
            dept_key,
            {
                "department_key": dept_key,
                "department_budget_id": dept_budget_id,
                "department_template_id": dept_tmpl_id,
                "is_custom": is_custom,
                "name": dept_name,
                "code": dept_code,
                "sort_order": dept_sort,
                "original_estimate": ZERO,
                "revised_estimate": ZERO,
                "actual_sum": ZERO,
                "recorded_lines": 0,
                "total_lines": 0,
                "subcategories": {},
            },
        )

        sub_name = del_item["subcategory_name"] or "General"
        sub_key = _normalized_name(sub_name)
        sub_entry = dept_entry["subcategories"].setdefault(
            sub_key,
            {
                "name": sub_name,
                "sort_order": 9999,
                "original_estimate": ZERO,
                "revised_estimate": ZERO,
                "actual_sum": ZERO,
                "recorded_lines": 0,
                "total_lines": 0,
                "items": [],
            },
        )

        orig = del_item["original_estimate"]
        sub_entry["items"].append(
            {
                "id": del_item["id"],
                "shooting_day_id": day_obj.id,
                "day_number": day_obj.day_number,
                "shoot_date": day_obj.shoot_date,
                "item_name": del_item["item_name"],
                "calculation_mode": del_item["calculation_mode"],
                "is_deleted": True,
                "original_estimate": orig,
                "revised_estimate": ZERO,
                "actual_amount": None,
                "variance": None,
                "recording_status": "NOT_RECORDED",
            }
        )

        # Deleted items contribute to Original Estimate only; never inflate Revised or active denominator
        sub_entry["original_estimate"] += orig
        dept_entry["original_estimate"] += orig
        day_stats[day_id]["original_estimate"] += orig
        sched_original += orig

    day_rows = []
    for day in days:
        if day.id not in day_stats:
            continue
        ds = day_stats[day.id]
        day_actual, day_var, day_status = _resolve_status_and_variance(
            ds["revised_estimate"],
            ds["actual_sum"],
            ds["recorded_lines"],
            ds["total_lines"],
        )
        day_rows.append(
            {
                "shooting_day_id": day.id,
                "day_number": day.day_number,
                "shoot_date": day.shoot_date,
                "original_estimate": ds["original_estimate"],
                "revised_estimate": ds["revised_estimate"],
                "actual_amount": day_actual,
                "variance": day_var,
                "recording_status": day_status,
            }
        )

    departments_out = []
    for dept in sorted(
        dept_map.values(),
        key=lambda d: (d["sort_order"], d["name"].lower()),
    ):
        d_actual, d_var, d_status = _resolve_status_and_variance(
            dept["revised_estimate"],
            dept["actual_sum"],
            dept["recorded_lines"],
            dept["total_lines"],
        )
        subcats_out = []
        for sub in sorted(
            dept["subcategories"].values(),
            key=lambda s: (s["sort_order"], s["name"].lower()),
        ):
            s_actual, s_var, s_status = _resolve_status_and_variance(
                sub["revised_estimate"],
                sub["actual_sum"],
                sub["recorded_lines"],
                sub["total_lines"],
            )
            subcats_out.append(
                {
                    "name": sub["name"],
                    "original_estimate": sub["original_estimate"],
                    "revised_estimate": sub["revised_estimate"],
                    "actual_amount": s_actual,
                    "variance": s_var,
                    "recording_status": s_status,
                    "items": sub["items"],
                }
            )

        departments_out.append(
            {
                "department_key": dept["department_key"],
                "name": dept["name"],
                "code": dept["code"],
                "original_estimate": dept["original_estimate"],
                "revised_estimate": dept["revised_estimate"],
                "actual_amount": d_actual,
                "variance": d_var,
                "recording_status": d_status,
                "subcategories": subcats_out,
            }
        )

    sched_actual, sched_var, sched_status = _resolve_status_and_variance(
        sched_revised,
        sched_actual_sum,
        sched_recorded_lines,
        sched_total_lines,
    )

    return {
        "schedule_id": schedule.id,
        "schedule_name": schedule.name,
        "production_id": production.id,
        "production_name": production.name,
        "has_expense_module": actuals_ctx["has_expense_module"],
        "summary": {
            "original_estimate": sched_original,
            "revised_estimate": sched_revised,
            "actual_amount": sched_actual,
            "variance": sched_var,
            "recording_status": sched_status,
            "unplanned_expenses_total": (
                sum((e["amount"] for e in unplanned_expenses), ZERO)
                if unplanned_expenses
                else None
            ),
            "has_ambiguous_history": bool(ambiguous_histories),
            "ambiguous_histories": ambiguous_histories,
        },
        "departments": departments_out,
        "shooting_days": day_rows,
        "unplanned_expenses": unplanned_expenses,
    }
