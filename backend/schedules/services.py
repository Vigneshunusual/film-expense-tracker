"""
Schedule Module authoritative business logic and calculation service layer.

Responsibilities (Estimate-only + Option A):
- Direct integration with budgets.ProductionCustomDepartment & budgets.DepartmentTemplate
  (zero dependency on DepartmentBudget allocations).
- Tenant-isolated locking and status validation (Production & Schedule).
- Schedule creation with user-defined Day 1..N (shoot_date initially NULL).
- Concurrency-safe sequential schedule_number and day_number assignment.
- Optional Shooting Information management (zero financial side effects).
- Authoritative Python Decimal calculations for all 6 calculation modes,
  including structured MULTI_COMPONENT child records.
- Multi-day Shared Cost allocation preventing double-counting.
- Append-only immutable ScheduleEstimateRevision snapshots.
- Estimate-only original vs revised summary and validated deleted-item recovery
  from immutable revision history (actuals & Estimate vs Actual live in Expense).
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch, Q
from django.db.models.functions import Lower, Trim
from rest_framework.exceptions import NotFound, ValidationError

from budgets.models import DepartmentTemplate, ProductionCustomDepartment
from budgets.services import (
    create_production_custom_department,
    is_department_identity_active,
)
from productions.models import Production

from .models import (
    Schedule,
    ScheduleCustomSubcategory,
    ScheduleDayDepartment,
    ScheduleEstimateItem,
    ScheduleEstimateItemComponent,
    ScheduleEstimateRevision,
    SchedulePeriodCost,
    SchedulePeriodCostComponent,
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


def _department_key_for_prod_dept(prod_dept):
    if prod_dept.department_template_id is not None:
        return f"DT:{prod_dept.department_template_id}"
    return f"CD:{prod_dept.id}"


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
        .select_related("production_department__department_template")
    )
    if lock:
        qs = qs.select_for_update(of=("self",))
    day_dept = qs.first()
    if day_dept is None:
        raise NotFound("Department not found on this shooting day.")
    return day_dept


# ============================================================
# SHARED PRODUCTION DEPARTMENT IDENTITY HELPERS (OPTION A)
# ============================================================

def _ensure_production_department_active_for_schedule_write(
    prod_dept,
    *,
    field="production_department_id",
):
    if not is_department_identity_active(prod_dept):
        dept_label = prod_dept.effective_name if prod_dept is not None else "Department"
        raise _validation_error(
            f'"{dept_label}" is inactive in this production and cannot be modified '
            f"or reused in Schedule. Restore it first.",
            code="INACTIVE_DEPARTMENT",
            field=field,
        )


def _get_or_create_builtin_production_department_locked(
    production,
    department_template_id,
    *,
    field="department_template_id",
):
    """
    Resolve the production-scoped ProductionCustomDepartment identity for a
    global DepartmentTemplate, creating it without any DepartmentBudget when
    first used in Schedule. Rejects templates inactive globally or in production.
    """
    template = DepartmentTemplate.objects.filter(
        pk=department_template_id,
        is_active=True,
    ).first()
    if template is None:
        raise _validation_error(
            "Selected built-in department template was not found or is inactive.",
            code="TEMPLATE_NOT_FOUND",
            field=field,
        )

    identity = (
        ProductionCustomDepartment.objects.select_for_update()
        .select_related("department_template")
        .filter(
            production=production,
            department_template=template,
        )
        .first()
    )
    if identity is not None:
        if not is_department_identity_active(identity):
            raise _validation_error(
                f'"{template.name}" is inactive in this production and cannot be '
                f"used in Schedule. Restore it first.",
                code="INACTIVE_DEPARTMENT",
                field=field,
            )
        return identity

    try:
        with transaction.atomic():
            return ProductionCustomDepartment.objects.create(
                production=production,
                department_template=template,
                name="",
                code="",
                description="",
                is_active=True,
                sort_order=template.sort_order,
            )
    except IntegrityError as exc:
        if _get_unique_violation_constraint(exc) != "unique_prod_dept_template_per_prod":
            raise
        identity = (
            ProductionCustomDepartment.objects.select_for_update()
            .select_related("department_template")
            .filter(
                production=production,
                department_template=template,
            )
            .first()
        )
        if identity is None:
            raise
        if not is_department_identity_active(identity):
            raise _validation_error(
                f'"{template.name}" is inactive in this production and cannot be '
                f"used in Schedule. Restore it first.",
                code="INACTIVE_DEPARTMENT",
                field=field,
            ) from exc
        return identity


def _resolve_production_department_for_write(
    production,
    *,
    production_department_id=None,
    department_template_id=None,
    field="production_department_id",
):
    """
    Resolve an active ProductionCustomDepartment for a Schedule write operation
    from either production_department_id or department_template_id.
    Caller must already hold an exclusive Production lock.
    """
    if production_department_id is not None and department_template_id is not None:
        raise _validation_error(
            "Provide either production_department_id or department_template_id, "
            "not both.",
            code="INVALID_DEPARTMENT_TARGET",
            field=field,
        )

    if production_department_id is None and department_template_id is None:
        raise _validation_error(
            "production_department_id or department_template_id is required.",
            code="PRODUCTION_DEPARTMENT_REQUIRED",
            field=field,
        )

    if department_template_id is not None:
        return _get_or_create_builtin_production_department_locked(
            production,
            department_template_id,
            field="department_template_id",
        )

    prod_dept = (
        ProductionCustomDepartment.objects.select_for_update(of=("self",))
        .select_related("department_template")
        .filter(
            pk=production_department_id,
            production=production,
        )
        .first()
    )
    if prod_dept is None:
        raise _validation_error(
            "Department was not found in this production.",
            code="PRODUCTION_DEPARTMENT_NOT_FOUND",
            field=field,
        )

    _ensure_production_department_active_for_schedule_write(
        prod_dept,
        field=field,
    )
    return prod_dept


# ============================================================
# CALCULATION ENGINE & SNAPSHOT HELPERS
# ============================================================

CUSTOM_FIELD_EFFECTS = frozenset({"ADDITIVE", "DEDUCTION", "INFO"})
_RESERVED_SUBCATEGORY_COLUMN_LABELS = frozenset(
    {
        "#",
        "item",
        "item / description",
        "item description",
        "person",
        "person / description",
        "unit",
        "qty",
        "quantity",
        "rate",
        "rate (₹)",
        "amount",
        "amount (₹)",
        "total",
        "total (₹)",
        "actions",
        "call sheet",
        "call sheets",
        "per call sheet",
        "per call sheet (₹)",
        "conveyance",
        "conveyance (₹)",
        "bf without",
        "bf without (₹)",
        "l without",
        "l without (₹)",
        "din without",
        "din without (₹)",
        "breakfast",
        "lunch",
        "dinner",
    }
)


def infer_subcategory_layout(name="", code="", layout_type="AUTO"):
    """Resolve effective spreadsheet layout (HIRE vs BATTA) for a subcategory."""
    if layout_type in {
        ScheduleSubcategory.LayoutType.HIRE,
        ScheduleSubcategory.LayoutType.BATTA,
    }:
        return layout_type
    name_lower = (name or "").strip().lower()
    code_lower = (code or "").strip().lower()
    if "batta" in name_lower or "batta" in code_lower:
        return ScheduleSubcategory.LayoutType.BATTA
    return ScheduleSubcategory.LayoutType.HIRE


def _generate_custom_field_key(label, existing_keys):
    base = re.sub(r"[^a-z0-9]+", "_", (label or "").strip().lower()).strip("_")
    if not base:
        base = "field"
    base = f"cf_{base[:40]}"
    candidate = base
    suffix = 2
    while candidate in existing_keys:
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


def _validate_custom_field_definition(
    *,
    label,
    effect,
    existing_fields,
    exclude_key=None,
):
    cleaned_label = (label or "").strip()
    if not cleaned_label:
        raise _validation_error(
            "Custom field name is required.",
            code="CUSTOM_FIELD_LABEL_REQUIRED",
            field="label",
        )
    if len(cleaned_label) > 60:
        raise _validation_error(
            "Custom field name cannot exceed 60 characters.",
            code="CUSTOM_FIELD_LABEL_TOO_LONG",
            field="label",
        )
    norm_label = _normalized_name(cleaned_label)
    if norm_label in _RESERVED_SUBCATEGORY_COLUMN_LABELS:
        raise _validation_error(
            f'"{cleaned_label}" conflicts with a built-in table column.',
            code="RESERVED_CUSTOM_FIELD_LABEL",
            field="label",
        )
    for field_def in existing_fields or []:
        if exclude_key and field_def.get("key") == exclude_key:
            continue
        if _normalized_name(field_def.get("label")) == norm_label:
            raise _validation_error(
                f'Custom field "{cleaned_label}" already exists on this subcategory.',
                code="DUPLICATE_CUSTOM_FIELD",
                field="label",
            )
    resolved_effect = (effect or "ADDITIVE").strip().upper()
    if resolved_effect not in CUSTOM_FIELD_EFFECTS:
        raise _validation_error(
            f"Unsupported custom field effect: {resolved_effect}.",
            code="INVALID_CUSTOM_FIELD_EFFECT",
            field="effect",
        )
    return cleaned_label, resolved_effect


def _resolve_custom_field_values_and_adjustment(custom_fields, raw_values):
    """Validate custom field values against subcategory schema and compute adjustments."""
    if raw_values is None:
        return {}, ZERO, ZERO
    if not isinstance(raw_values, dict):
        raise _validation_error(
            "custom_field_values must be an object mapping field keys to values.",
            code="INVALID_CUSTOM_FIELD_VALUES",
            field="custom_field_values",
        )

    schema_map = {
        field["key"]: field
        for field in (custom_fields or [])
        if isinstance(field, dict) and field.get("key")
    }
    for key in raw_values.keys():
        if key not in schema_map:
            raise _validation_error(
                f'Unknown custom field "{key}" on this subcategory.',
                code="UNKNOWN_CUSTOM_FIELD",
                field="custom_field_values",
            )

    normalized_values = {}
    additions = ZERO
    deductions = ZERO

    for field in (custom_fields or []):
        if not isinstance(field, dict) or not field.get("key"):
            continue
        key = field["key"]
        if key not in raw_values:
            continue
        val = raw_values[key]
        if val is None or (isinstance(val, str) and not val.strip()):
            continue

        effect = field.get("effect", "ADDITIVE")
        label = field.get("label", key)
        if effect in {"ADDITIVE", "DEDUCTION"}:
            parsed = _to_non_negative_decimal(
                val,
                field_name=label,
                max_value=MAX_AMOUNT,
            )
            if parsed > ZERO:
                normalized_values[key] = str(parsed)
                if effect == "ADDITIVE":
                    additions = (additions + parsed).quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_UP,
                    )
                else:
                    deductions = (deductions + parsed).quantize(
                        Decimal("0.01"),
                        rounding=ROUND_HALF_UP,
                    )
        else:
            cleaned = str(val).strip()
            if len(cleaned) > 120:
                raise _validation_error(
                    f'"{label}" cannot exceed 120 characters.',
                    code="CUSTOM_FIELD_VALUE_TOO_LONG",
                    field="custom_field_values",
                )
            if cleaned:
                normalized_values[key] = cleaned

    return normalized_values, additions, deductions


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


def compute_estimate_item_amounts(payload, *, custom_fields=None):
    """
    Validate inputs and compute authoritative Decimal amounts for all 6
    estimate calculation modes + persistent subcategory custom fields.
    """
    mode = payload.get("calculation_mode")
    raw_components = payload.get("components") or []
    (
        custom_field_values,
        custom_additions,
        custom_deductions,
    ) = _resolve_custom_field_values_and_adjustment(
        custom_fields,
        payload.get("custom_field_values"),
    )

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
        raw_total = base["base_amount"] + custom_additions - custom_deductions
        if raw_total < ZERO:
            raise _validation_error(
                "Custom field discounts cannot exceed the base estimate amount.",
                code="NEGATIVE_ESTIMATE_TOTAL",
                field="custom_field_values",
            )
        estimated_amount = raw_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if estimated_amount > MAX_AMOUNT:
            raise _validation_error(
                f"Estimated amount cannot exceed {MAX_AMOUNT}.",
                code="VALUE_TOO_LARGE",
                field="estimated_amount",
            )
        return {
            "calculation_mode": mode,
            "base_mode": None,
            **base,
            "components_total": ZERO,
            "estimated_amount": estimated_amount,
            "components": [],
            "custom_field_values": custom_field_values,
        }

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
                "sort_order": comp.get("sort_order") if comp.get("sort_order") is not None else idx * 10
            }
        )

    raw_total = base["base_amount"] + components_total + custom_additions - custom_deductions
    if raw_total < ZERO:
        raise _validation_error(
            "Custom field discounts cannot exceed the base amount and allowances.",
            code="NEGATIVE_ESTIMATE_TOTAL",
            field="custom_field_values",
        )
    estimated_amount = raw_total.quantize(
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
        "custom_field_values": custom_field_values,
    }


def _build_base_calculation_snapshot(obj, *, extra=None):
    """Capture full calculation inputs and components for immutable revision history."""
    components = [
        {
            "component_type": comp.component_type,
            "label": comp.label,
            "amount": str(comp.amount),
            "sort_order": comp.sort_order,
        }
        for comp in obj.components.order_by("sort_order", "id")
    ]
    snapshot = {
        "item_name": obj.item_name,
        "group_label": obj.group_label,
        "calculation_mode": obj.calculation_mode,
        "base_mode": obj.base_mode,
        "quantity": str(obj.quantity) if obj.quantity is not None else None,
        "unit": obj.unit,
        "rate": str(obj.rate) if obj.rate is not None else None,
        "fixed_amount": str(obj.fixed_amount) if obj.fixed_amount is not None else None,
        "base_amount": str(obj.base_amount),
        "components": components,
        "components_total": str(obj.components_total),
        "estimated_amount": str(obj.estimated_amount),
        "notes": obj.notes,
    }
    if extra:
        snapshot.update(extra)
    return snapshot


def build_estimate_item_snapshot(item):
    """Capture full calculation inputs and components for immutable revision history."""
    return _build_base_calculation_snapshot(
        item,
        extra={
            "is_extension_cost": bool(item.is_extension_cost),
            "custom_field_values": dict(item.custom_field_values or {}),
        },
    )


def build_period_cost_snapshot(period_cost):
    """Capture full period-cost agreement and calculation state for revision history."""
    return _build_base_calculation_snapshot(
        period_cost,
        extra={
            "period_type": period_cost.period_type,
            "chargeable_day_rule": period_cost.chargeable_day_rule,
            "is_manual_quantity_override": bool(period_cost.is_manual_quantity_override),
            "outward_travel_date": (
                period_cost.outward_travel_date.isoformat()
                if period_cost.outward_travel_date is not None
                else None
            ),
            "period_start_date": (
                period_cost.period_start_date.isoformat()
                if period_cost.period_start_date is not None
                else None
            ),
            "period_end_date": (
                period_cost.period_end_date.isoformat()
                if period_cost.period_end_date is not None
                else None
            ),
            "return_travel_date": (
                period_cost.return_travel_date.isoformat()
                if period_cost.return_travel_date is not None
                else None
            ),
            "outward_travel_days": (
                str(period_cost.outward_travel_days)
                if period_cost.outward_travel_days is not None
                else None
            ),
            "return_travel_days": (
                str(period_cost.return_travel_days)
                if period_cost.return_travel_days is not None
                else None
            ),
            "engagement_days": (
                str(period_cost.engagement_days)
                if period_cost.engagement_days is not None
                else None
            ),
            "hold_days": (
                str(period_cost.hold_days)
                if period_cost.hold_days is not None
                else None
            ),
            "hold_rate": (
                str(period_cost.hold_rate)
                if period_cost.hold_rate is not None
                else None
            ),
            "hold_amount": str(period_cost.hold_amount),
            "extension_unit_rate": (
                str(period_cost.extension_unit_rate)
                if period_cost.extension_unit_rate is not None
                else None
            ),
            "extension_days_added": str(period_cost.extension_days_added),
            "extension_amount": str(period_cost.extension_amount),
            "is_extension_cost": bool(period_cost.is_extension_cost),
            "triggered_by_shooting_day_id": period_cost.triggered_by_shooting_day_id,
        },
    )


def _next_revision_number(*, estimate_item=None, period_cost=None, schedule=None):
    if estimate_item is not None:
        current = ScheduleEstimateRevision.objects.filter(
            estimate_item=estimate_item
        ).aggregate(max_rev=Max("revision_number"))["max_rev"]
        return (current or 0) + 1

    if period_cost is not None:
        current = ScheduleEstimateRevision.objects.filter(
            period_cost=period_cost
        ).aggregate(max_rev=Max("revision_number"))["max_rev"]
        return (current or 0) + 1

    if schedule is not None:
        current = ScheduleEstimateRevision.objects.filter(
            schedule=schedule,
            estimate_item__isnull=True,
            period_cost__isnull=True,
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
    period_cost=None,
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
        period_cost=period_cost,
        schedule=schedule,
    )
    return ScheduleEstimateRevision.objects.create(
        production=production,
        schedule=schedule,
        shooting_day=shooting_day,
        day_department=day_department,
        estimate_item=estimate_item,
        estimate_item_id_snapshot=(estimate_item.pk if estimate_item is not None else None),
        period_cost=period_cost,
        period_cost_id_snapshot=(period_cost.pk if period_cost is not None else None),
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
# LIBRARY & AVAILABLE PRODUCTION DEPARTMENTS (OPTION A)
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


def list_available_schedule_departments(production_id, organization):
    """
    Retrieve all active departments available to this production across:
    1. Global built-in DepartmentTemplates (merging any production-specific
       description override or active/inactive status from ProductionCustomDepartment
       without creating database rows on read).
    2. Production-specific active custom departments (ProductionCustomDepartment
       with department_template=NULL).

    Independent of DepartmentBudget financial allocations.
    """
    production = _get_production_or_404(production_id, organization)

    templates = list(
        DepartmentTemplate.objects.filter(is_active=True).order_by("sort_order", "name")
    )
    prod_identities = list(
        ProductionCustomDepartment.objects.filter(
            production=production,
        )
        .select_related("department_template")
        .order_by("sort_order", "name", "id")
    )

    builtin_by_template_id = {}
    custom_depts = []
    for identity in prod_identities:
        if identity.department_template_id is not None:
            builtin_by_template_id[identity.department_template_id] = identity
        elif identity.is_active:
            custom_depts.append(identity)

    results = []

    for tmpl in templates:
        identity = builtin_by_template_id.get(tmpl.id)
        if identity is not None and not identity.is_active:
            continue
        results.append(
            {
                "id": identity.id if identity is not None else None,
                "production_department_id": identity.id if identity is not None else None,
                "production_id": production.id,
                "department_key": f"DT:{tmpl.id}",
                "source_type": "BUILTIN",
                "department_template_id": tmpl.id,
                "is_custom": False,
                "name": tmpl.name,
                "code": tmpl.code,
                "description": (
                    identity.effective_description
                    if identity is not None
                    else (tmpl.description or "").strip()
                ),
                "sort_order": (
                    identity.sort_order if identity is not None else tmpl.sort_order
                ),
            }
        )

    for cdept in custom_depts:
        results.append(
            {
                "id": cdept.id,
                "production_department_id": cdept.id,
                "production_id": production.id,
                "department_key": f"CD:{cdept.id}",
                "source_type": "CUSTOM",
                "department_template_id": None,
                "is_custom": True,
                "name": cdept.name,
                "code": cdept.code,
                "description": (cdept.description or "").strip(),
                "sort_order": cdept.sort_order,
            }
        )

    results.sort(
        key=lambda d: (d["sort_order"], (d["name"] or "").lower(), d["department_key"])
    )
    return results


@transaction.atomic
def create_schedule_custom_department(
    production_id,
    organization,
    *,
    name,
    code="",
    description="",
    sort_order=None,
):
    """
    Create a production-specific custom department (ProductionCustomDepartment)
    directly from the Schedule Module without creating any DepartmentBudget row.
    """
    created = create_production_custom_department(
        production_id,
        organization,
        name=name,
        code=code,
        description=description,
        initial_amount=ZERO,
        sort_order=sort_order,
    )
    return {
        "id": created["custom_department_id"],
        "production_department_id": created["custom_department_id"],
        "production_id": created["production_id"],
        "department_key": created["department_key"],
        "source_type": "CUSTOM",
        "department_template_id": None,
        "is_custom": True,
        "name": created["name"],
        "code": created["code"],
        "description": created["description"],
        "sort_order": created["sort_order"],
    }


# ============================================================
# PRODUCTION CUSTOM SUBCATEGORY LIBRARY
# ============================================================

def _serialize_custom_subcategory(custom_subcat):
    prod_dept = custom_subcat.production_department
    return {
        "id": custom_subcat.id,
        "production_id": custom_subcat.production_id,
        "production_department_id": custom_subcat.production_department_id,
        "department_name": prod_dept.effective_name,
        "department_template_id": prod_dept.department_template_id,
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
    production_department_id=None,
    department_template_id=None,
    include_inactive=False,
):
    """
    List production-scoped reusable custom subcategories, optionally filtered
    to one ProductionCustomDepartment or built-in DepartmentTemplate.
    """
    production = _get_production_or_404(production_id, organization)
    qs = ScheduleCustomSubcategory.objects.filter(
        production=production,
    ).select_related("production_department__department_template")

    if not include_inactive:
        qs = qs.filter(is_active=True)

    if production_department_id is not None:
        prod_dept = ProductionCustomDepartment.objects.filter(
            pk=production_department_id,
            production=production,
        ).first()
        if prod_dept is None:
            raise NotFound("Department not found in this production.")
        qs = qs.filter(production_department=prod_dept)

    if department_template_id is not None:
        qs = qs.filter(
            production_department__department_template_id=department_template_id
        )

    return [
        _serialize_custom_subcategory(csub)
        for csub in qs.order_by(
            "production_department__sort_order", "sort_order", "name", "id"
        )
    ]


def _ensure_no_builtin_subcategory_collision(production_department, cleaned_name):
    if production_department.department_template_id is None:
        return
    norm = _normalized_name(cleaned_name)
    if (
        ScheduleSubcategoryTemplate.objects.filter(
            department_template_id=production_department.department_template_id,
            is_active=True,
        )
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=norm)
        .exists()
    ):
        raise _validation_error(
            f'"{cleaned_name}" is already a built-in subcategory for '
            f"{production_department.effective_name}.",
            code="DUPLICATE_SUBCATEGORY_TEMPLATE",
            field="name",
        )


def _get_or_create_custom_subcategory_locked(
    production,
    production_department,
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

    _ensure_no_builtin_subcategory_collision(production_department, cleaned_name)

    norm = _normalized_name(cleaned_name)
    existing = (
        ScheduleCustomSubcategory.objects.select_for_update()
        .filter(
            production=production,
            production_department=production_department,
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
                production_department=production_department,
            ).aggregate(m=Max("sort_order"))["m"]
            or 200
        )
        resolved_sort = max_order + 10

    obj = ScheduleCustomSubcategory.objects.create(
        production=production,
        production_department=production_department,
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
    production_department_id=None,
    department_template_id=None,
    name,
    sort_order=None,
    user=None,
):
    """
    Create (or reactivate) a production-level reusable custom subcategory under
    an active ProductionCustomDepartment (or active DepartmentTemplate) without
    requiring any DepartmentBudget record.
    """
    production = _lock_writable_production(production_id, organization)
    prod_dept = _resolve_production_department_for_write(
        production,
        production_department_id=production_department_id,
        department_template_id=department_template_id,
        field="production_department_id",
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
            production_department=prod_dept,
            is_active=True,
        )
        .annotate(norm=Lower(Trim("name")))
        .filter(norm=_normalized_name(cleaned_name))
        .first()
    )
    if existing_active is not None:
        raise _validation_error(
            f'Custom subcategory "{cleaned_name}" already exists for '
            f"{prod_dept.effective_name} in this production.",
            code="DUPLICATE_CUSTOM_SUBCATEGORY",
            field="name",
        )

    obj, _ = _get_or_create_custom_subcategory_locked(
        production,
        prod_dept,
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
        .select_related("production_department__department_template")
        .filter(pk=custom_subcat_id, production=production)
        .first()
    )
    if obj is None:
        raise NotFound("Custom subcategory not found in this production.")

    if name is not None or sort_order is not None or is_active is True:
        _ensure_production_department_active_for_schedule_write(
            obj.production_department,
            field="production_department_id",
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
        _ensure_no_builtin_subcategory_collision(obj.production_department, cleaned_name)
        if (
            ScheduleCustomSubcategory.objects.filter(
                production=production,
                production_department=obj.production_department,
            )
            .exclude(pk=obj.pk)
            .annotate(norm=Lower(Trim("name")))
            .filter(norm=_normalized_name(cleaned_name))
            .exists()
        ):
            raise _validation_error(
                f'Custom subcategory "{cleaned_name}" already exists for '
                f"{obj.production_department.effective_name}.",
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
            "production_department__department_template",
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
                prod_dept = day_dept.production_department
                dept_key = _department_key_for_prod_dept(prod_dept)
                entry = dept_rollup.setdefault(
                    dept_key,
                    {
                        "department_key": dept_key,
                        "production_department_id": prod_dept.id,
                        "department_template_id": prod_dept.department_template_id,
                        "is_custom": prod_dept.is_custom,
                        "name": day_dept.name,
                        "code": day_dept.code,
                        "sort_order": day_dept.sort_order,
                        "shooting_days_estimated_total": ZERO,
                        "period_costs_total": ZERO,
                        "estimated_total": ZERO,
                        "day_count": 0,
                    },
                )
                entry["shooting_days_estimated_total"] += dept_total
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

    period_costs = list(
        SchedulePeriodCost.objects.filter(
            schedule=schedule,
            is_active=True,
        )
        .select_related("production_department__department_template")
        .order_by("sort_order", "id")
    )
    period_costs_total = ZERO
    for period_cost in period_costs:
        period_costs_total += period_cost.estimated_amount
        prod_dept = period_cost.production_department
        dept_key = _department_key_for_prod_dept(prod_dept)
        entry = dept_rollup.setdefault(
            dept_key,
            {
                "department_key": dept_key,
                "production_department_id": prod_dept.id,
                "department_template_id": prod_dept.department_template_id,
                "is_custom": prod_dept.is_custom,
                "name": prod_dept.effective_name,
                "code": prod_dept.effective_code,
                "sort_order": prod_dept.sort_order,
                "shooting_days_estimated_total": ZERO,
                "period_costs_total": ZERO,
                "estimated_total": ZERO,
                "day_count": 0,
            },
        )
        entry["period_costs_total"] += period_cost.estimated_amount
        entry["estimated_total"] += period_cost.estimated_amount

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
        "shooting_days_estimated_total": active_total,
        "period_costs_total": period_costs_total,
        "period_costs_count": len(period_costs),
        "estimated_total": active_total + period_costs_total,
        "cancelled_historical_total": cancelled_total,
        "days": day_summaries,
        "summary_by_department": dept_summary_list,
    }

def _schedule_has_financial_history(schedule):
    """
    Return True when a schedule contains estimate items,
    shared costs, period costs, or estimate revision history.

    Even zero-value estimate items count as financial history.
    """
    has_estimate_items = ScheduleEstimateItem.objects.filter(
        subcategory__day_department__shooting_day__schedule=schedule
    ).exists()

    has_shared_costs = schedule.shared_costs.exists()

    has_period_costs = schedule.period_costs.exists()

    has_revision_history = schedule.estimate_revisions.exists()

    return (
        has_estimate_items
        or has_shared_costs
        or has_period_costs
        or has_revision_history
    )


def _serialize_schedule_summary(schedule, metrics):
    can_delete = (
        schedule.status in {
            Schedule.Status.DRAFT,
            Schedule.Status.PLANNED,
        }
        and not _schedule_has_financial_history(schedule)
    )

    return {
        "id": schedule.id,
        "production_id": schedule.production_id,
        "schedule_number": schedule.schedule_number,
        "name": schedule.name,
        "start_date": schedule.start_date,
        "status": schedule.status,
        "notes": schedule.notes,
        "shooting_days_count": metrics["shooting_days_count"],
        "extension_days_count": metrics["extension_days_count"],
        "scheduled_dates_count": metrics["scheduled_dates_count"],
        "date_range_start": metrics["date_range_start"],
        "date_range_end": metrics["date_range_end"],
        "shooting_days_estimated_total": metrics["shooting_days_estimated_total"],
        "period_costs_total": metrics["period_costs_total"],
        "period_costs_count": metrics["period_costs_count"],
        "estimated_total": metrics["estimated_total"],
        "cancelled_historical_total": metrics["cancelled_historical_total"],
        "created_at": schedule.created_at,
        "updated_at": schedule.updated_at,
        "can_delete": can_delete,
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

    can_delete = (
        schedule.status in {
            Schedule.Status.DRAFT,
            Schedule.Status.PLANNED,
        }
        and not _schedule_has_financial_history(schedule)
    )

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
    start_date=None,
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
                start_date=start_date,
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
    start_date_provided=False,
    start_date=None,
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

    if start_date_provided or start_date is not None:
        schedule.start_date = start_date
        update_fields.append("start_date")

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
    into target_day, skipping departments whose identity is inactive.
    Amounts default to 0.00 unless include_amounts=True.
    Every copied estimate item receives an ITEM_CREATED revision (including 0.00
    items) so subsequent edits and deletions remain fully recoverable.
    """
    source_depts = (
        ScheduleDayDepartment.objects.filter(shooting_day=source_day)
        .select_related("production_department__department_template")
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
        if not is_department_identity_active(src_dept.production_department):
            continue
        dst_dept = ScheduleDayDepartment.objects.create(
            shooting_day=target_day,
            production_department=src_dept.production_department,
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
    if (
        status == ShootingDay.Status.CANCELLED
        and previous_status != ShootingDay.Status.CANCELLED
    ):
        active_allocs = list(
            ScheduleSharedCostAllocation.objects.filter(shooting_day=day)
            .select_related("shared_cost")
            .order_by("shared_cost__title", "id")
        )
        if active_allocs:
            affected_titles = ", ".join(
                f'"{alloc.shared_cost.title}"' for alloc in active_allocs[:3]
            )
            if len(active_allocs) > 3:
                affected_titles += f" (+{len(active_allocs) - 3} more)"
            raise _validation_error(
                f"Cannot cancel Day {day.day_number} while active shared cost "
                f"allocation(s) reference it ({affected_titles}). Remove or "
                f"redistribute the affected shared cost allocations first.",
                code="DAY_HAS_SHARED_COST_ALLOCATIONS",
                field="status",
            )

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
        .select_related("production_department__department_template")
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
        prod_dept = dd.production_department
        departments_payload.append(
            {
                "id": dd.id,
                "production_department_id": prod_dept.id,
                "department_template_id": prod_dept.department_template_id,
                "is_custom": prod_dept.is_custom,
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
def delete_shooting_day(
    production_id,
    schedule_id,
    day_id,
    organization,
    *,
    user=None,
):
    """
    Safely delete an unused shooting day.

    A shooting day can only be deleted when it has no estimate items,
    shared-cost allocations, or estimate revision history.

    Remaining shooting days are renumbered sequentially.
    """
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )

    day = _get_shooting_day_or_404(
        schedule,
        day_id,
        lock=True,
    )

    # Prevent deletion when estimate items exist, including zero-value items.
    has_estimate_items = ScheduleEstimateItem.objects.filter(
        subcategory__day_department__shooting_day=day
    ).exists()

    # Preserve shared-cost allocation records.
    has_shared_cost_allocations = ScheduleSharedCostAllocation.objects.filter(
        shooting_day=day
    ).exists()

    # Preserve all historical estimate revisions.
    has_revision_history = ScheduleEstimateRevision.objects.filter(
        shooting_day=day
    ).exists()

    if (
        has_estimate_items
        or has_shared_cost_allocations
        or has_revision_history
    ):
        raise _validation_error(
            f"Day {day.day_number} cannot be deleted because it contains "
            "estimate items, shared costs, or financial history.",
            code="SHOOTING_DAY_HAS_FINANCIAL_HISTORY",
        )

    day.delete()

    # Renumber the remaining days sequentially.
    remaining_days = list(
        ShootingDay.objects.filter(schedule=schedule).order_by(
            "day_number",
            "id",
        )
    )

    for new_number, remaining_day in enumerate(
        remaining_days,
        start=1,
    ):
        if remaining_day.day_number != new_number:
            remaining_day.day_number = new_number
            remaining_day.save(
                update_fields=["day_number", "updated_at"]
            )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    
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
                    sort_order=loc.get("sort_order") if loc.get("sort_order") is not None else idx * 10,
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
                    sort_order=sc.get("sort_order") if sc.get("sort_order") is not None else idx * 10,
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
                    sort_order=art.get("sort_order") if art.get("sort_order") is not None else idx * 10,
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
                    sort_order=(eq.get("sort_order") if eq.get("sort_order") is not None else idx * 10),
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

def _get_or_create_day_department(day, *, production_department):
    existing = ScheduleDayDepartment.objects.filter(
        shooting_day=day,
        production_department=production_department,
    ).first()
    if existing is not None:
        return existing, False
    day_dept = ScheduleDayDepartment.objects.create(
        shooting_day=day,
        production_department=production_department,
        name=production_department.effective_name,
        code=production_department.effective_code,
        sort_order=production_department.sort_order,
    )
    return day_dept, True


@transaction.atomic
def add_department_to_shooting_day(
    production_id,
    schedule_id,
    day_id,
    organization,
    *,
    production_department_id=None,
    department_template_id=None,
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

    prod_dept = _resolve_production_department_for_write(
        production,
        production_department_id=production_department_id,
        department_template_id=department_template_id,
        field="production_department_id",
    )

    day_dept, created = _get_or_create_day_department(
        day,
        production_department=prod_dept,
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
        .select_related("production_department__department_template")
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
                            "custom_field_values": dict(item.custom_field_values or {}),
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
                        "layout_type": sub.layout_type,
                        "effective_layout": sub.effective_layout,
                        "custom_fields": list(sub.custom_fields or []),
                        "sort_order": sub.sort_order,
                        "subtotal": sub_total,
                        "items": sub_items,
                    }
                )

        day_total += dd_total
        day_departments_nav.append(
            {
                "id": dd.id,
                "production_department_id": dd.production_department_id,
                "name": dd.name,
                "code": dd.code,
                "is_custom": dd.production_department.is_custom,
                "estimated_total": dd_total,
            }
        )
        if dd.id == day_dept.id:
            target_subcategories = dd_subcats
            department_total = dd_total

    prod_dept = day_dept.production_department
    dept_template_id = prod_dept.department_template_id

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
            "production_department_id": csub.production_department_id,
            "name": csub.name,
            "code": csub.code,
            "sort_order": csub.sort_order,
        }
        for csub in ScheduleCustomSubcategory.objects.filter(
            production=production,
            production_department=prod_dept,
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
        "production_department_id": prod_dept.id,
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
    calc = compute_estimate_item_amounts(
        item_payload,
        custom_fields=sub_obj.custom_fields,
    )
    is_extension_cost = bool(item_payload.get("is_extension_cost", False))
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
        original_estimated_amount=(ZERO if is_extension_cost else calc["estimated_amount"]),
        is_extension_cost=is_extension_cost,
        sort_order=sort_order,
        custom_field_values=calc["custom_field_values"],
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
    calc = compute_estimate_item_amounts(
        item_payload,
        custom_fields=sub_obj.custom_fields,
    )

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
    item_obj.custom_field_values = calc["custom_field_values"]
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
            "custom_field_values",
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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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

    prod_dept = day_dept.production_department
    dept_template_id = prod_dept.department_template_id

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
        sub_sort = (sub_payload.get("sort_order")if sub_payload.get("sort_order") is not None else sub_idx * 10)

        if tmpl_id is not None and custom_subcat_id is not None:
            raise _validation_error(
                "Provide either subcategory_template_id or custom_subcategory_id, not both.",
                code="INVALID_SUBCATEGORY_SOURCE",
                field="subcategories",
            )

        sub_tmpl = None
        custom_subcat = None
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
                production_department=prod_dept,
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
                    or sub_obj.custom_subcategory.production_department_id != prod_dept.id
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
                    prod_dept,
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
            item_sort = (item_payload.get("sort_order") if item_payload.get("sort_order") is not None else item_idx * 10)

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

                normalized_item_payload = dict(item_payload)
                if "custom_field_values" not in normalized_item_payload:
                    normalized_item_payload["custom_field_values"] = dict(
                        item_obj.custom_field_values or {}
                    )

                _update_item_and_revision(
                    production=production,
                    schedule=schedule,
                    day=day,
                    day_dept=day_dept,
                    sub_obj=sub_obj,
                    item_obj=item_obj,
                    item_payload=normalized_item_payload,
                    sort_order=item_sort,
                    reason=reason,
                    user=user,
                )
            else:
                _create_item_and_revision(
                    production=production,
                    schedule=schedule,
                    day=day,
                    day_dept=day_dept,
                    sub_obj=sub_obj,
                    item_payload=item_payload,
                    sort_order=item_sort,
                    reason=reason,
                    user=user,
                )

    for old_item_id, old_item in existing_items.items():
        if old_item_id in seen_item_ids:
            continue
        _delete_item_and_revision(
            production=production,
            schedule=schedule,
            day=day,
            day_dept=day_dept,
            item_obj=old_item,
            reason=reason,
            user=user,
        )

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
    (empty when ProductionCustomDepartment is custom) and reusable custom choices.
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
        "production_department_id": data["production_department_id"],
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

    prod_dept = day_dept.production_department
    dept_template_id = prod_dept.department_template_id
    raw_name = (name or "").strip()
    sub_tmpl = None
    custom_subcat = None

    if subcategory_template_id is not None:
        if dept_template_id is None:
            raise _validation_error(
                "Built-in subcategory templates cannot be added to a custom "
                "department.",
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
            production_department=prod_dept,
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
            prod_dept,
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
    layout_type=ScheduleSubcategory.LayoutType.AUTO,
    sort_order=None,
    user=None,
):
    production, schedule = _lock_writable_schedule(production_id, schedule_id, organization)
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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
        layout_type=layout_type or ScheduleSubcategory.LayoutType.AUTO,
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
    layout_type=None,
    sort_order=None,
    user=None,
):
    _, schedule = _lock_writable_schedule(production_id, schedule_id, organization)
    day = _get_shooting_day_or_404(schedule, day_id, lock=True)
    _ensure_day_writable(day)
    day_dept = _get_day_department_or_404(day, day_dept_id, lock=True)
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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

    if layout_type is not None:
        sub_obj.layout_type = layout_type
        update_fields.append("layout_type")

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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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


def _recalculate_subcategory_items_after_field_change(
    *,
    production,
    schedule,
    day,
    day_dept,
    sub_obj,
    removed_key=None,
    reason="",
    user=None,
):
    """Recalculate all non-shared active items in a subcategory after field change/removal."""
    active_items = list(
        ScheduleEstimateItem.objects.select_for_update()
        .filter(subcategory=sub_obj, is_active=True)
        .prefetch_related("components")
        .order_by("sort_order", "id")
    )
    for item_obj in active_items:
        if item_obj.shared_cost_allocation_id is not None:
            continue
        next_custom_values = dict(item_obj.custom_field_values or {})
        if removed_key:
            next_custom_values.pop(removed_key, None)

        item_payload = {
            "item_name": item_obj.item_name,
            "group_label": item_obj.group_label,
            "calculation_mode": item_obj.calculation_mode,
            "base_mode": item_obj.base_mode,
            "quantity": item_obj.quantity,
            "unit": item_obj.unit,
            "rate": item_obj.rate,
            "fixed_amount": item_obj.fixed_amount,
            "notes": item_obj.notes,
            "custom_field_values": next_custom_values,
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
        _update_item_and_revision(
            production=production,
            schedule=schedule,
            day=day,
            day_dept=day_dept,
            sub_obj=sub_obj,
            item_obj=item_obj,
            item_payload=item_payload,
            sort_order=item_obj.sort_order,
            reason=reason,
            user=user,
        )


@transaction.atomic
def add_subcategory_custom_field(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    subcategory_id,
    organization,
    *,
    label,
    effect="AUTO",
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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

    sub_obj = (
        ScheduleSubcategory.objects.select_for_update()
        .filter(pk=subcategory_id, day_department=day_dept)
        .first()
    )
    if sub_obj is None:
        raise NotFound("Subcategory not found in this day department.")

    existing_fields = list(sub_obj.custom_fields or [])
    if effect in (None, "", "AUTO"):
        resolved_default_effect = "ADDITIVE"
    else:
        resolved_default_effect = effect

    cleaned_label, resolved_effect = _validate_custom_field_definition(
        label=label,
        effect=resolved_default_effect,
        existing_fields=existing_fields,
    )
    existing_keys = {f.get("key") for f in existing_fields if isinstance(f, dict)}
    new_key = _generate_custom_field_key(cleaned_label, existing_keys)
    max_order = max(
        (int(f.get("sort_order", 0)) for f in existing_fields if isinstance(f, dict)),
        default=0,
    )
    existing_fields.append(
        {
            "key": new_key,
            "label": cleaned_label,
            "effect": resolved_effect,
            "sort_order": max_order + 10,
        }
    )
    sub_obj.custom_fields = existing_fields
    sub_obj.save(update_fields=["custom_fields", "updated_at"])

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
def update_subcategory_custom_field(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    subcategory_id,
    field_key,
    organization,
    *,
    label=None,
    effect=None,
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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

    sub_obj = (
        ScheduleSubcategory.objects.select_for_update()
        .filter(pk=subcategory_id, day_department=day_dept)
        .first()
    )
    if sub_obj is None:
        raise NotFound("Subcategory not found in this day department.")

    existing_fields = list(sub_obj.custom_fields or [])
    target_idx = next(
        (
            idx
            for idx, field in enumerate(existing_fields)
            if isinstance(field, dict) and field.get("key") == field_key
        ),
        None,
    )
    if target_idx is None:
        raise NotFound(f'Custom field "{field_key}" not found on this subcategory.')

    target_field = dict(existing_fields[target_idx])
    old_effect = target_field.get("effect", "ADDITIVE")
    next_label_raw = label if label is not None else target_field.get("label", "")
    next_effect_raw = effect if effect is not None else old_effect
    cleaned_label, resolved_effect = _validate_custom_field_definition(
        label=next_label_raw,
        effect=next_effect_raw,
        existing_fields=existing_fields,
        exclude_key=field_key,
    )
    target_field["label"] = cleaned_label
    target_field["effect"] = resolved_effect
    existing_fields[target_idx] = target_field
    sub_obj.custom_fields = existing_fields
    sub_obj.save(update_fields=["custom_fields", "updated_at"])

    if resolved_effect != old_effect:
        _recalculate_subcategory_items_after_field_change(
            production=production,
            schedule=schedule,
            day=day,
            day_dept=day_dept,
            sub_obj=sub_obj,
            reason=reason or f'Custom field "{cleaned_label}" updated',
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
def delete_subcategory_custom_field(
    production_id,
    schedule_id,
    day_id,
    day_dept_id,
    subcategory_id,
    field_key,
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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

    sub_obj = (
        ScheduleSubcategory.objects.select_for_update()
        .filter(pk=subcategory_id, day_department=day_dept)
        .first()
    )
    if sub_obj is None:
        raise NotFound("Subcategory not found in this day department.")

    existing_fields = list(sub_obj.custom_fields or [])
    removed_field = next(
        (
            field
            for field in existing_fields
            if isinstance(field, dict) and field.get("key") == field_key
        ),
        None,
    )
    if removed_field is None:
        raise NotFound(f'Custom field "{field_key}" not found on this subcategory.')

    sub_obj.custom_fields = [
        field
        for field in existing_fields
        if not (isinstance(field, dict) and field.get("key") == field_key)
    ]
    sub_obj.save(update_fields=["custom_fields", "updated_at"])

    _recalculate_subcategory_items_after_field_change(
        production=production,
        schedule=schedule,
        day=day,
        day_dept=day_dept,
        sub_obj=sub_obj,
        removed_key=field_key,
        reason=reason or f'Custom field "{removed_field.get("label", field_key)}" removed',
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


def _merge_subcategory_custom_fields(target_sub, source_fields):
    """Ensure target subcategory includes missing custom field definitions from source."""
    if not source_fields:
        return
    existing = list(target_sub.custom_fields or [])
    existing_keys = {f.get("key") for f in existing if isinstance(f, dict)}
    existing_labels = {
        _normalized_name(f.get("label")) for f in existing if isinstance(f, dict)
    }
    max_order = max(
        (int(f.get("sort_order", 0)) for f in existing if isinstance(f, dict)),
        default=0,
    )
    added = False
    for field in source_fields:
        if not isinstance(field, dict):
            continue
        key = field.get("key")
        label = (field.get("label") or "").strip()
        if not key or not label:
            continue
        if key in existing_keys or _normalized_name(label) in existing_labels:
            continue
        max_order += 10
        existing.append(
            {
                "key": key,
                "label": label,
                "effect": field.get("effect", "ADDITIVE"),
                "sort_order": max_order,
            }
        )
        existing_keys.add(key)
        existing_labels.add(_normalized_name(label))
        added = True
    if added:
        target_sub.custom_fields = existing
        target_sub.save(update_fields=["custom_fields", "updated_at"])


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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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
        "custom_field_values": dict(item_obj.custom_field_values or {}),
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
    _ensure_production_department_active_for_schedule_write(
        day_dept.production_department
    )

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


def _resolve_repeat_target_days(schedule, payload):
    """
    Resolve active (non-cancelled) ShootingDays for bulk repeat from either:
    - explicit shooting_day_ids, OR
    - starting_day_id + repeat_count (next N active days from starting_day inclusive).
    """
    raw_day_ids = payload.get("shooting_day_ids")
    starting_day_id = payload.get("starting_day_id")
    repeat_count = payload.get("repeat_count")

    has_explicit_ids = raw_day_ids is not None
    has_range_inputs = starting_day_id is not None or repeat_count is not None

    if has_explicit_ids and has_range_inputs:
        raise _validation_error(
            "Provide either shooting_day_ids or (starting_day_id and repeat_count), not both.",
            code="AMBIGUOUS_DAY_SELECTION",
            field="shooting_day_ids",
        )

    if not has_explicit_ids and not has_range_inputs:
        raise _validation_error(
            "Select shooting_day_ids or provide starting_day_id and repeat_count.",
            code="SHOOTING_DAYS_REQUIRED",
            field="shooting_day_ids",
        )

    if has_explicit_ids:
        day_ids = list(raw_day_ids or [])
        if not day_ids:
            raise _validation_error(
                "Select at least one shooting day.",
                code="SHOOTING_DAYS_REQUIRED",
                field="shooting_day_ids",
            )
        if len(day_ids) != len(set(day_ids)):
            raise _validation_error(
                "Duplicate shooting days are not allowed.",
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
                "One or more selected shooting days do not belong to this schedule.",
                code="INVALID_SHOOTING_DAY",
                field="shooting_day_ids",
            )
        for day in days:
            _ensure_day_writable(day)
        return days

    if starting_day_id is None or repeat_count is None:
        raise _validation_error(
            "Provide both starting_day_id and repeat_count together.",
            code="INCOMPLETE_DAY_RANGE",
            field="starting_day_id" if starting_day_id is None else "repeat_count",
        )

    start_day = (
        ShootingDay.objects.select_for_update()
        .filter(schedule=schedule, pk=starting_day_id)
        .first()
    )
    if start_day is None:
        raise _validation_error(
            "Starting shooting day does not belong to this schedule.",
            code="INVALID_SHOOTING_DAY",
            field="starting_day_id",
        )
    _ensure_day_writable(start_day)

    days = list(
        ShootingDay.objects.select_for_update()
        .filter(
            schedule=schedule,
            day_number__gte=start_day.day_number,
        )
        .exclude(status=ShootingDay.Status.CANCELLED)
        .order_by("day_number", "id")[:repeat_count]
    )
    if len(days) < repeat_count:
        raise _validation_error(
            f"Only {len(days)} active shooting day(s) available starting from "
            f"Day {start_day.day_number}, requested {repeat_count}.",
            code="INSUFFICIENT_ACTIVE_DAYS",
            field="repeat_count",
        )
    return days


def _resolve_source_estimate_item_for_repeat(schedule, payload, target_days):
    """
    Resolve an existing active ScheduleEstimateItem (non-shared) for Workflow B
    bulk repeat, copying its Option A department, subcategory, calculation inputs,
    components, and is_extension_cost flag without duplicating onto its source day.
    """
    source_id = payload["source_estimate_item_id"]
    source_item = (
        ScheduleEstimateItem.objects.select_for_update(of=("self",))
        .select_related(
            "subcategory__subcategory_template",
            "subcategory__custom_subcategory",
            "subcategory__day_department__production_department__department_template",
            "subcategory__day_department__shooting_day",
        )
        .prefetch_related("components")
        .filter(
            pk=source_id,
            subcategory__day_department__shooting_day__schedule=schedule,
            is_active=True,
        )
        .first()
    )
    if source_item is None:
        raise NotFound("Source estimate item not found in this schedule.")

    if source_item.shared_cost_allocation_id is not None:
        raise _validation_error(
            f'"{source_item.item_name}" is managed by a Shared Cost allocation. '
            f"Edit or allocate days through Shared Costs.",
            code="SHARED_COST_ITEM_LOCKED",
            field="source_estimate_item_id",
        )

    source_sub = source_item.subcategory
    source_day_dept = source_sub.day_department
    source_day = source_day_dept.shooting_day
    prod_dept = source_day_dept.production_department

    _ensure_production_department_active_for_schedule_write(
        prod_dept,
        field="source_estimate_item_id",
    )

    subcat_tmpl = source_sub.subcategory_template
    custom_subcat = source_sub.custom_subcategory
    if subcat_tmpl is not None and not subcat_tmpl.is_active:
        raise _validation_error(
            f'Subcategory template "{subcat_tmpl.name}" is inactive.',
            code="INACTIVE_SUBCATEGORY_TEMPLATE",
            field="source_estimate_item_id",
        )
    if custom_subcat is not None and not custom_subcat.is_active:
        raise _validation_error(
            f'Custom subcategory "{custom_subcat.name}" is inactive.',
            code="INACTIVE_CUSTOM_SUBCATEGORY",
            field="source_estimate_item_id",
        )

    if any(d.id == source_day.id for d in target_days):
        raise _validation_error(
            f'"{source_item.item_name}" already belongs to Day {source_day.day_number}. '
            f"Exclude the source shooting day when repeating an existing item.",
            code="CANNOT_REPEAT_TO_SOURCE_DAY",
            field="shooting_day_ids",
        )

    include_amounts = bool(payload.get("include_amounts", True))
    components = [
        {
            "component_type": comp.component_type,
            "label": comp.label,
            "amount": comp.amount if include_amounts else ZERO,
            "sort_order": comp.sort_order,
        }
        for comp in source_item.components.order_by("sort_order", "id")
    ]
    source_schema_by_key = {
        f["key"]: f
        for f in (source_sub.custom_fields or [])
        if isinstance(f, dict) and f.get("key")
    }
    copied_custom_values = {}
    for k, v in (source_item.custom_field_values or {}).items():
        field_def = source_schema_by_key.get(k)
        if not field_def:
            continue
        if field_def.get("effect") in {"ADDITIVE", "DEDUCTION"} and not include_amounts:
            continue
        copied_custom_values[k] = v

    copied_payload = {
        "item_name": source_item.item_name,
        "group_label": source_item.group_label,
        "calculation_mode": source_item.calculation_mode,
        "base_mode": source_item.base_mode,
        "quantity": source_item.quantity,
        "unit": source_item.unit,
        "rate": (
            source_item.rate
            if include_amounts
            else (ZERO if source_item.rate is not None else None)
        ),
        "fixed_amount": (
            source_item.fixed_amount
            if include_amounts
            else (ZERO if source_item.fixed_amount is not None else None)
        ),
        "notes": source_item.notes,
        "is_extension_cost": source_item.is_extension_cost,
        "components": components,
        "custom_field_values": copied_custom_values,
        "_source_custom_fields": list(source_sub.custom_fields or []),
        "_source_layout_type": source_sub.layout_type,
    }
    return source_item, source_day, prod_dept, subcat_tmpl, custom_subcat, copied_payload


@transaction.atomic
def bulk_repeat_estimate_item(
    production_id,
    schedule_id,
    organization,
    *,
    payload,
    reason="",
    user=None,
):
    """
    Create independent daily ScheduleEstimateItem records across multiple
    active shooting days supporting both:
    - Workflow A (create & repeat from item payload + Option A dept/subcat)
    - Workflow B (copy existing source_estimate_item_id across target days)

    Distinct from ScheduleSharedCost: each created day item is independent and
    can be edited or deleted individually without affecting sibling days.
    """
    production, schedule = _lock_writable_schedule(
        production_id,
        schedule_id,
        organization,
    )
    days = _resolve_repeat_target_days(schedule, payload)

    source_item_id = payload.get("source_estimate_item_id")
    source_custom_fields = []
    source_layout_type = None
    if source_item_id is not None:
        (
            source_item,
            source_day,
            prod_dept,
            subcat_tmpl,
            custom_subcat,
            item_payload,
        ) = _resolve_source_estimate_item_for_repeat(schedule, payload, days)
        source_custom_fields = item_payload.pop("_source_custom_fields", [])
        source_layout_type = item_payload.pop("_source_layout_type", None)
        default_reason = (
            f'Repeated from Day {source_day.day_number} item "{source_item.item_name}"'
        )
    else:
        prod_dept, subcat_tmpl, custom_subcat = (
            _resolve_schedule_department_and_subcategory_targets(
                production,
                schedule,
                payload,
                user=user,
            )
        )
        source_subcat_id = payload.get("source_subcategory_id")
        if source_subcat_id is not None:
            src_sub = ScheduleSubcategory.objects.filter(
                pk=source_subcat_id,
                day_department__shooting_day__schedule=schedule,
            ).first()
            if src_sub is not None:
                source_custom_fields = list(src_sub.custom_fields or [])
                source_layout_type = src_sub.layout_type
        item_payload = payload
        default_reason = "Repeated across multiple shooting days"

    explicit_sort_order = payload.get("sort_order")
    created_items = []
    per_day_estimated_amount = ZERO
    total_created_amount = ZERO

    for day in days:
        day_dept, _ = _get_or_create_day_department(
            day,
            production_department=prod_dept,
        )
        sub_obj = _get_or_create_day_subcategory(
            day_dept,
            subcategory_template=subcat_tmpl,
            custom_subcategory=custom_subcat,
        )
        if source_layout_type and sub_obj.layout_type == ScheduleSubcategory.LayoutType.AUTO:
            if source_layout_type != ScheduleSubcategory.LayoutType.AUTO:
                sub_obj.layout_type = source_layout_type
                sub_obj.save(update_fields=["layout_type", "updated_at"])
        if source_custom_fields:
            _merge_subcategory_custom_fields(sub_obj, source_custom_fields)
        if explicit_sort_order is not None:
            sort_order = explicit_sort_order
        else:
            max_sort = (
                ScheduleEstimateItem.objects.filter(subcategory=sub_obj).aggregate(
                    m=Max("sort_order")
                )["m"]
                or 0
            )
            sort_order = max_sort + 10

        item_obj = _create_item_and_revision(
            production=production,
            schedule=schedule,
            day=day,
            day_dept=day_dept,
            sub_obj=sub_obj,
            item_payload=item_payload,
            sort_order=sort_order,
            reason=reason or default_reason,
            user=user,
        )
        per_day_estimated_amount = item_obj.estimated_amount
        total_created_amount = (total_created_amount + item_obj.estimated_amount).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        created_items.append(
            {
                "id": item_obj.id,
                "shooting_day_id": day.id,
                "day_number": day.day_number,
                "shoot_date": day.shoot_date,
                "day_department_id": day_dept.id,
                "subcategory_id": sub_obj.id,
                "item_name": item_obj.item_name,
                "calculation_mode": item_obj.calculation_mode,
                "base_mode": item_obj.base_mode,
                "quantity": item_obj.quantity,
                "unit": item_obj.unit,
                "rate": item_obj.rate,
                "fixed_amount": item_obj.fixed_amount,
                "base_amount": item_obj.base_amount,
                "components_total": item_obj.components_total,
                "estimated_amount": item_obj.estimated_amount,
                "original_estimated_amount": item_obj.original_estimated_amount,
                "is_extension_cost": item_obj.is_extension_cost,
                "custom_field_values": dict(item_obj.custom_field_values or {}),
            }
        )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])
    metrics = _compute_schedule_metrics(schedule)

    return {
        "created_count": len(created_items),
        "production_department_id": prod_dept.id,
        "department_name": prod_dept.effective_name,
        "subcategory_name": (
            subcat_tmpl.name if subcat_tmpl is not None else custom_subcat.name
        ),
        "per_day_estimated_amount": per_day_estimated_amount,
        "total_created_amount": total_created_amount,
        "created_items": created_items,
        "shooting_days_estimated_total": metrics["shooting_days_estimated_total"],
        "period_costs_total": metrics["period_costs_total"],
        "estimated_total": metrics["estimated_total"],
    }


# ============================================================
# SHARED COSTS & ALLOCATION SYNC (ANTI-DOUBLE-COUNTING)
# ============================================================

def _serialize_shared_cost(shared_cost):
    prod_dept = shared_cost.production_department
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
        "production_department_id": prod_dept.id,
        "department_template_id": prod_dept.department_template_id,
        "is_custom_department": prod_dept.is_custom,
        "department_name": prod_dept.effective_name,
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
            "production_department__department_template",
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
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("allocations__shooting_day", "allocations__estimate_item")
        .first()
    )
    if sc is None:
        raise NotFound("Shared cost not found in this schedule.")
    return _serialize_shared_cost(sc)


def _resolve_schedule_department_and_subcategory_targets(
    production,
    schedule,
    payload,
    *,
    existing=None,
    user=None,
):
    """
    Resolve Option A department identity (ProductionCustomDepartment) and
    subcategory identity (ScheduleSubcategoryTemplate or ScheduleCustomSubcategory)
    shared consistently across ScheduleSharedCost and SchedulePeriodCost.
    """
    has_prod_dept_input = (
        "production_department_id" in payload
        and payload.get("production_department_id") is not None
    )
    has_tmpl_input = (
        "department_template_id" in payload
        and payload.get("department_template_id") is not None
    )

    if has_prod_dept_input and has_tmpl_input:
        raise _validation_error(
            "Provide either production_department_id or department_template_id, "
            "not both.",
            code="INVALID_DEPARTMENT_TARGET",
            field="production_department_id",
        )

    if has_prod_dept_input:
        prod_dept_id = payload["production_department_id"]
        dept_tmpl_id = None
    elif has_tmpl_input:
        prod_dept_id = None
        dept_tmpl_id = payload["department_template_id"]
    elif existing is not None:
        prod_dept_id = existing.production_department_id
        dept_tmpl_id = None
    else:
        raise _validation_error(
            "production_department_id or department_template_id is required.",
            code="PRODUCTION_DEPARTMENT_REQUIRED",
            field="production_department_id",
        )

    prod_dept = _resolve_production_department_for_write(
        production,
        production_department_id=prod_dept_id,
        department_template_id=dept_tmpl_id,
        field=(
            "department_template_id"
            if dept_tmpl_id is not None
            else "production_department_id"
        ),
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
        if prod_dept.department_template_id is None:
            raise _validation_error(
                "Built-in subcategory templates cannot be used with a custom "
                "department.",
                code="INVALID_SUBCATEGORY_TARGET",
                field="subcategory_template_id",
            )
        subcat_tmpl = ScheduleSubcategoryTemplate.objects.filter(
            pk=subcat_tmpl_id,
            department_template_id=prod_dept.department_template_id,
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
            production_department=prod_dept,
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
            prod_dept,
            custom_subcat_name,
            user=user,
        )

    return prod_dept, subcat_tmpl, custom_subcat


def _resolve_shared_cost_targets(
    production,
    schedule,
    payload,
    *,
    existing=None,
    user=None,
):
    return _resolve_schedule_department_and_subcategory_targets(
        production,
        schedule,
        payload,
        existing=existing,
        user=user,
    )


def _compute_equal_split_allocations(total_amount, days):
    total_paise = int((total_amount * 100).to_integral_value(rounding=ROUND_HALF_UP))
    base_paise, remainder = divmod(total_paise, len(days))
    allocations = []
    for idx, day in enumerate(days):
        paise = base_paise + (remainder if idx == len(days) - 1 else 0)
        allocations.append((day, (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"))))
    return allocations


def _get_or_create_day_subcategory(
    day_dept,
    *,
    subcategory_template=None,
    custom_subcategory=None,
):
    if subcategory_template is not None:
        sub = ScheduleSubcategory.objects.filter(
            day_department=day_dept,
            subcategory_template=subcategory_template,
        ).first()
        if sub is not None:
            return sub
        return ScheduleSubcategory.objects.create(
            day_department=day_dept,
            subcategory_template=subcategory_template,
            custom_subcategory=None,
            name=subcategory_template.name,
            code=subcategory_template.code,
            sort_order=subcategory_template.sort_order,
        )

    csub = custom_subcategory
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


def _get_or_create_day_subcategory_for_shared_cost(day_dept, shared_cost):
    return _get_or_create_day_subcategory(
        day_dept,
        subcategory_template=shared_cost.subcategory_template,
        custom_subcategory=shared_cost.custom_subcategory,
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

    for day, amount in day_allocations:
        day_dept, _ = _get_or_create_day_department(
            day,
            production_department=shared_cost.production_department,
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
            alloc.shared_cost = shared_cost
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
    prod_dept, subcat_tmpl, custom_subcat = _resolve_shared_cost_targets(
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
        production_department=prod_dept,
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

    prod_dept, subcat_tmpl, custom_subcat = _resolve_shared_cost_targets(
        production,
        schedule,
        payload,
        existing=shared_cost,
        user=user,
    )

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
    target_day_ids = {day.id for day, _ in day_allocations}

    # Prepare existing allocations before lowering shared_cost.total_amount so
    # ScheduleSharedCostAllocation.clean() never fails mid-reduction or mid-rebalance.
    target_changed = prod_dept != shared_cost.production_department
    for old_alloc in shared_cost.allocations.select_related(
        "shooting_day",
        "estimate_item__subcategory__day_department",
    ):
        if target_changed or old_alloc.shooting_day_id not in target_day_ids:
            _remove_linked_shared_item(
                production=production,
                schedule=schedule,
                alloc=old_alloc,
                user=user,
                action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
                reason=(
                    f"Shared cost '{shared_cost.title}' department changed"
                    if target_changed
                    else f"Removed Day from shared cost '{shared_cost.title}'"
                ),
            )
            old_alloc.delete()
        elif old_alloc.allocated_amount != ZERO:
            old_alloc.allocated_amount = ZERO
            old_alloc.save(update_fields=["allocated_amount"])

    shared_cost.title = title
    shared_cost.total_amount = total_amount
    shared_cost.production_department = prod_dept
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
# PRODUCTION PERIOD & ONE-TIME COSTS (SCHEDULE-LEVEL)
# ============================================================

def _validate_period_chronology(
    *,
    outward_travel_date=None,
    period_start_date=None,
    period_end_date=None,
    return_travel_date=None,
):
    if (
        outward_travel_date is not None
        and period_start_date is not None
        and outward_travel_date > period_start_date
    ):
        raise _validation_error(
            "Outward travel date cannot be after period start date.",
            code="INVALID_PERIOD_DATES",
            field="outward_travel_date",
        )
    if (
        period_start_date is not None
        and period_end_date is not None
        and period_end_date < period_start_date
    ):
        raise _validation_error(
            "Period end date cannot be earlier than period start date.",
            code="INVALID_PERIOD_DATES",
            field="period_end_date",
        )
    if (
        outward_travel_date is not None
        and period_end_date is not None
        and outward_travel_date > period_end_date
    ):
        raise _validation_error(
            "Outward travel date cannot be after period end date.",
            code="INVALID_PERIOD_DATES",
            field="outward_travel_date",
        )
    if (
        period_end_date is not None
        and return_travel_date is not None
        and return_travel_date < period_end_date
    ):
        raise _validation_error(
            "Return travel date cannot be earlier than period end date.",
            code="INVALID_PERIOD_DATES",
            field="return_travel_date",
        )
    if (
        period_start_date is not None
        and return_travel_date is not None
        and return_travel_date < period_start_date
    ):
        raise _validation_error(
            "Return travel date cannot be earlier than period start date.",
            code="INVALID_PERIOD_DATES",
            field="return_travel_date",
        )
    if (
        outward_travel_date is not None
        and return_travel_date is not None
        and return_travel_date < outward_travel_date
    ):
        raise _validation_error(
            "Return travel date cannot be earlier than outward travel date.",
            code="INVALID_PERIOD_DATES",
            field="return_travel_date",
        )


def _effective_rate_mode(calculation_mode, base_mode):
    if calculation_mode == ScheduleEstimateItem.CalculationMode.MULTI_COMPONENT:
        return base_mode or ScheduleEstimateItem.BaseMode.FIXED
    return calculation_mode


def _resolve_travel_factors(rule, outward_raw, return_raw):
    if rule == SchedulePeriodCost.ChargeableDayRule.HALF_TRAVEL_DAYS:
        default_factor = Decimal("0.50")
    elif rule == SchedulePeriodCost.ChargeableDayRule.FULL_TRAVEL_DAYS:
        default_factor = Decimal("1.00")
    elif rule == SchedulePeriodCost.ChargeableDayRule.CUSTOM_TRAVEL_DAYS:
        default_factor = ZERO
    else:
        default_factor = None

    if rule == SchedulePeriodCost.ChargeableDayRule.MANUAL:
        outward = (
            _to_non_negative_decimal(
                outward_raw, field_name="outward_travel_days", allow_none=True, max_value=MAX_QUANTITY
            )
            if outward_raw is not None and outward_raw != ""
            else None
        )
        ret = (
            _to_non_negative_decimal(
                return_raw, field_name="return_travel_days", allow_none=True, max_value=MAX_QUANTITY
            )
            if return_raw is not None and return_raw != ""
            else None
        )
        return outward, ret

    outward = (
        _to_non_negative_decimal(
            outward_raw, field_name="outward_travel_days", max_value=MAX_QUANTITY
        )
        if outward_raw is not None and outward_raw != ""
        else default_factor
    )
    ret = (
        _to_non_negative_decimal(
            return_raw, field_name="return_travel_days", max_value=MAX_QUANTITY
        )
        if return_raw is not None and return_raw != ""
        else default_factor
    )
    return outward, ret


def _resolve_period_chargeable_and_hold(
    payload,
    *,
    existing=None,
    is_update=False,
):
    """
    Resolve chargeable quantity (respecting manual overrides on create & PATCH),
    optional travel-day rules (0.5 / 1.0 / custom), hold-day charges, and
    authoritative Decimal totals built on compute_estimate_item_amounts().
    """
    rule = payload.get(
        "chargeable_day_rule",
        existing.chargeable_day_rule if existing is not None else SchedulePeriodCost.ChargeableDayRule.MANUAL,
    )
    valid_rules = {c[0] for c in SchedulePeriodCost.ChargeableDayRule.choices}
    if rule not in valid_rules:
        raise _validation_error(
            f"Unsupported chargeable_day_rule: {rule}.",
            code="INVALID_CHARGEABLE_DAY_RULE",
            field="chargeable_day_rule",
        )

    calc_mode = payload.get(
        "calculation_mode",
        existing.calculation_mode if existing is not None else ScheduleEstimateItem.CalculationMode.FIXED,
    )
    base_mode = payload.get(
        "base_mode",
        existing.base_mode if existing is not None else None,
    )
    eff_mode = _effective_rate_mode(calc_mode, base_mode)
    is_rate_mode = eff_mode in RATE_CALCULATION_MODES

    recalculate_requested = bool(payload.get("recalculate_quantity", False))
    rule_changed = existing is not None and rule != existing.chargeable_day_rule

    outward_raw = (
        payload["outward_travel_days"]
        if "outward_travel_days" in payload
        else (
            None
            if rule_changed
            else (existing.outward_travel_days if existing is not None else None)
        )
    )
    return_raw = (
        payload["return_travel_days"]
        if "return_travel_days" in payload
        else (
            None
            if rule_changed
            else (existing.return_travel_days if existing is not None else None)
        )
    )
    outward_days, return_days = _resolve_travel_factors(rule, outward_raw, return_raw)

    engagement_raw = (
        payload["engagement_days"]
        if "engagement_days" in payload
        else (existing.engagement_days if existing is not None else None)
    )
    engagement_days = (
        _to_non_negative_decimal(
            engagement_raw, field_name="engagement_days", allow_none=True, max_value=MAX_QUANTITY
        )
        if engagement_raw is not None and engagement_raw != ""
        else None
    )

    period_start_date = (
        payload["period_start_date"]
        if "period_start_date" in payload
        else (existing.period_start_date if existing is not None else None)
    )
    period_end_date = (
        payload["period_end_date"]
        if "period_end_date" in payload
        else (existing.period_end_date if existing is not None else None)
    )

    if recalculate_requested:
        if not is_rate_mode:
            raise _validation_error(
                "Recalculation from travel rules requires a rate-based calculation mode.",
                code="RECALCULATION_REQUIRES_RATE_MODE",
                field="recalculate_quantity",
            )
        if rule == SchedulePeriodCost.ChargeableDayRule.MANUAL:
            raise _validation_error(
                "Select a travel-day rule (HALF_TRAVEL_DAYS, FULL_TRAVEL_DAYS, or "
                "CUSTOM_TRAVEL_DAYS) before requesting recalculation.",
                code="RECALCULATION_REQUIRES_TRAVEL_RULE",
                field="recalculate_quantity",
            )
        if engagement_days is None:
            if period_start_date is not None and period_end_date is not None:
                engagement_days = Decimal((period_end_date - period_start_date).days + 1).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            else:
                raise _validation_error(
                    "Provide engagement_days (or both period_start_date and period_end_date) "
                    "to recalculate chargeable days.",
                    code="ENGAGEMENT_DAYS_REQUIRED",
                    field="engagement_days",
                )
        computed_qty = (
            (outward_days or ZERO) + engagement_days + (return_days or ZERO)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if computed_qty > MAX_QUANTITY:
            raise _validation_error(
                f"Calculated chargeable days cannot exceed {MAX_QUANTITY}.",
                code="VALUE_TOO_LARGE",
                field="quantity",
            )
        resolved_quantity = computed_qty
        manual_override = False
    elif not is_update:
        explicit_qty_present = "quantity" in payload and payload.get("quantity") is not None and payload.get("quantity") != ""
        manual_override = bool(payload.get("is_manual_quantity_override", False))

        if (
            not is_rate_mode
            or rule == SchedulePeriodCost.ChargeableDayRule.MANUAL
            or manual_override
        ):
            resolved_quantity = payload.get("quantity")
        elif explicit_qty_present:
            # Never overwrite an explicit caller quantity when manual override wasn't disabled
            resolved_quantity = payload.get("quantity")
            manual_override = True
        else:
            if engagement_days is None and period_start_date is not None and period_end_date is not None:
                engagement_days = Decimal((period_end_date - period_start_date).days + 1).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            if engagement_days is None:
                raise _validation_error(
                    "Provide engagement_days (or both period_start_date and period_end_date) "
                    "or set an explicit manual quantity.",
                    code="ENGAGEMENT_DAYS_REQUIRED",
                    field="engagement_days",
                )
            resolved_quantity = (
                (outward_days or ZERO) + engagement_days + (return_days or ZERO)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if resolved_quantity > MAX_QUANTITY:
                raise _validation_error(
                    f"Calculated chargeable days cannot exceed {MAX_QUANTITY}.",
                    code="VALUE_TOO_LARGE",
                    field="quantity",
                )
    else:
        # PATCH without recalculate_quantity=True
        manual_override = (
            bool(payload["is_manual_quantity_override"])
            if "is_manual_quantity_override" in payload
            else existing.is_manual_quantity_override
        )
        explicit_qty_present = "quantity" in payload and payload.get("quantity") is not None
        if explicit_qty_present:
            resolved_quantity = payload["quantity"]
            if "is_manual_quantity_override" not in payload:
                manual_override = True
        elif manual_override or rule == SchedulePeriodCost.ChargeableDayRule.MANUAL or not is_rate_mode:
            # Dates or travel rule changes NEVER overwrite a manually agreed quantity
            resolved_quantity = existing.quantity
        else:
            travel_inputs_changed = any(
                k in payload
                for k in ("engagement_days", "outward_travel_days", "return_travel_days")
            )
            if travel_inputs_changed:
                if engagement_days is None:
                    raise _validation_error(
                        "engagement_days cannot be empty when using automatic travel calculation "
                        "unless recalculate_quantity=True with dates or manual quantity.",
                        code="ENGAGEMENT_DAYS_REQUIRED",
                        field="engagement_days",
                    )
                resolved_quantity = (
                    (outward_days or ZERO) + engagement_days + (return_days or ZERO)
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if resolved_quantity > MAX_QUANTITY:
                    raise _validation_error(
                        f"Calculated chargeable days cannot exceed {MAX_QUANTITY}.",
                        code="VALUE_TOO_LARGE",
                        field="quantity",
                    )
            else:
                # Date-only change on PATCH leaves quantity intact
                resolved_quantity = existing.quantity

    # Hold-day charge calculation
    hold_days_raw = (
        payload["hold_days"]
        if "hold_days" in payload
        else (existing.hold_days if existing is not None else None)
    )
    hold_rate_raw = (
        payload["hold_rate"]
        if "hold_rate" in payload
        else (existing.hold_rate if existing is not None else None)
    )
    hold_days = (
        _to_non_negative_decimal(
            hold_days_raw, field_name="hold_days", allow_none=True, max_value=MAX_QUANTITY
        )
        if hold_days_raw is not None and hold_days_raw != ""
        else None
    )
    hold_rate = (
        _to_non_negative_decimal(
            hold_rate_raw, field_name="hold_rate", allow_none=True, max_value=MAX_AMOUNT
        )
        if hold_rate_raw is not None and hold_rate_raw != ""
        else None
    )
    if (hold_days is None) != (hold_rate is None):
        missing_field = "hold_rate" if hold_days is not None else "hold_days"
        raise _validation_error(
            "Provide both hold_days and hold_rate together, or leave both blank.",
            code="INCOMPLETE_HOLD_AGREEMENT",
            field=missing_field,
        )
    if hold_days is not None and hold_rate is not None:
        hold_amount = (hold_days * hold_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if hold_amount > MAX_AMOUNT:
            raise _validation_error(
                f"Calculated hold amount cannot exceed {MAX_AMOUNT}.",
                code="VALUE_TOO_LARGE",
                field="hold_rate",
            )
    else:
        hold_amount = ZERO

    ext_unit_rate_raw = (
        payload["extension_unit_rate"]
        if "extension_unit_rate" in payload
        else (existing.extension_unit_rate if existing is not None else None)
    )
    extension_unit_rate = (
        _to_non_negative_decimal(
            ext_unit_rate_raw,
            field_name="extension_unit_rate",
            allow_none=True,
            max_value=MAX_AMOUNT,
        )
        if ext_unit_rate_raw is not None and ext_unit_rate_raw != ""
        else None
    )

    return {
        "chargeable_day_rule": rule,
        "is_manual_quantity_override": manual_override,
        "outward_travel_days": outward_days,
        "return_travel_days": return_days,
        "engagement_days": engagement_days,
        "resolved_quantity": resolved_quantity,
        "hold_days": hold_days,
        "hold_rate": hold_rate,
        "hold_amount": hold_amount,
        "extension_unit_rate": extension_unit_rate,
    }


def _serialize_period_cost(period_cost):
    prod_dept = period_cost.production_department
    csub = period_cost.custom_subcategory
    subcat_name = (
        period_cost.subcategory_template.name
        if period_cost.subcategory_template
        else (csub.name if csub else "")
    )
    return {
        "id": period_cost.id,
        "schedule_id": period_cost.schedule_id,
        "item_name": period_cost.item_name,
        "group_label": period_cost.group_label,
        "period_type": period_cost.period_type,
        "chargeable_day_rule": period_cost.chargeable_day_rule,
        "is_manual_quantity_override": period_cost.is_manual_quantity_override,
        "outward_travel_date": period_cost.outward_travel_date,
        "period_start_date": period_cost.period_start_date,
        "period_end_date": period_cost.period_end_date,
        "return_travel_date": period_cost.return_travel_date,
        "outward_travel_days": period_cost.outward_travel_days,
        "return_travel_days": period_cost.return_travel_days,
        "engagement_days": period_cost.engagement_days,
        "production_department_id": prod_dept.id,
        "department_template_id": prod_dept.department_template_id,
        "is_custom_department": prod_dept.is_custom,
        "department_name": prod_dept.effective_name,
        "department_code": prod_dept.effective_code,
        "subcategory_template_id": period_cost.subcategory_template_id,
        "custom_subcategory_id": period_cost.custom_subcategory_id,
        "custom_subcategory_name": csub.name if csub else "",
        "subcategory_name": subcat_name,
        "calculation_mode": period_cost.calculation_mode,
        "base_mode": period_cost.base_mode,
        "quantity": period_cost.quantity,
        "unit": period_cost.unit,
        "rate": period_cost.rate,
        "fixed_amount": period_cost.fixed_amount,
        "hold_days": period_cost.hold_days,
        "hold_rate": period_cost.hold_rate,
        "hold_amount": period_cost.hold_amount,
        "extension_unit_rate": period_cost.extension_unit_rate,
        "extension_days_added": period_cost.extension_days_added,
        "extension_amount": period_cost.extension_amount,
        "is_extension_cost": period_cost.is_extension_cost,
        "triggered_by_shooting_day_id": period_cost.triggered_by_shooting_day_id,
        "base_amount": period_cost.base_amount,
        "components_total": period_cost.components_total,
        "estimated_amount": period_cost.estimated_amount,
        "original_estimated_amount": period_cost.original_estimated_amount,
        "sort_order": period_cost.sort_order,
        "notes": period_cost.notes,
        "components": [
            {
                "id": comp.id,
                "component_type": comp.component_type,
                "label": comp.label,
                "amount": comp.amount,
                "sort_order": comp.sort_order,
            }
            for comp in period_cost.components.order_by("sort_order", "id")
        ],
        "created_at": period_cost.created_at,
        "updated_at": period_cost.updated_at,
    }


def _period_cost_subcat_name(period_cost):
    if period_cost.subcategory_template is not None:
        return period_cost.subcategory_template.name
    if period_cost.custom_subcategory is not None:
        return period_cost.custom_subcategory.name
    return ""


def list_period_costs(production_id, schedule_id, organization):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    period_costs = (
        SchedulePeriodCost.objects.filter(schedule=schedule, is_active=True)
        .select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .order_by("sort_order", "id")
    )
    return [_serialize_period_cost(pc) for pc in period_costs]


def get_period_cost_detail(production_id, schedule_id, period_cost_id, organization):
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    period_cost = (
        SchedulePeriodCost.objects.select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .filter(pk=period_cost_id, schedule=schedule, is_active=True)
        .first()
    )
    if period_cost is None:
        raise NotFound("Period cost not found in this schedule.")
    return _serialize_period_cost(period_cost)


def _resolve_triggering_day(schedule, shooting_day_id, *, field="triggered_by_shooting_day_id"):
    if shooting_day_id is None:
        return None
    day = ShootingDay.objects.filter(pk=shooting_day_id, schedule=schedule).first()
    if day is None:
        raise _validation_error(
            "Triggering shooting day does not belong to this schedule.",
            code="INVALID_SHOOTING_DAY",
            field=field,
        )
    if day.status == ShootingDay.Status.CANCELLED:
        raise _validation_error(
            f"Cancelled Day {day.day_number} cannot trigger an extension cost.",
            code="CANCELLED_DAY_FORBIDDEN",
            field=field,
        )
    return day


@transaction.atomic
def create_period_cost(
    production_id,
    schedule_id,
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
    item_name = (payload.get("item_name") or "").strip()
    if not item_name:
        raise _validation_error(
            "Period cost item name is required.",
            code="ITEM_NAME_REQUIRED",
            field="item_name",
        )

    period_type = payload.get(
        "period_type",
        SchedulePeriodCost.PeriodType.ONE_TIME_LICENCE,
    )
    valid_period_types = {c[0] for c in SchedulePeriodCost.PeriodType.choices}
    if period_type not in valid_period_types:
        raise _validation_error(
            f"Unsupported period_type: {period_type}.",
            code="INVALID_PERIOD_TYPE",
            field="period_type",
        )

    outward_travel_date = payload.get("outward_travel_date")
    period_start_date = payload.get("period_start_date")
    period_end_date = payload.get("period_end_date")
    return_travel_date = payload.get("return_travel_date")
    _validate_period_chronology(
        outward_travel_date=outward_travel_date,
        period_start_date=period_start_date,
        period_end_date=period_end_date,
        return_travel_date=return_travel_date,
    )

    triggered_day = _resolve_triggering_day(
        schedule,
        payload.get("triggered_by_shooting_day_id"),
    )
    is_extension_cost = bool(payload.get("is_extension_cost", False))

    prod_dept, subcat_tmpl, custom_subcat = (
        _resolve_schedule_department_and_subcategory_targets(
            production,
            schedule,
            payload,
            user=user,
        )
    )

    resolved = _resolve_period_chargeable_and_hold(
        payload,
        existing=None,
        is_update=False,
    )
    calc_payload = dict(payload)
    if resolved["resolved_quantity"] is not None:
        calc_payload["quantity"] = resolved["resolved_quantity"]
    calc = compute_estimate_item_amounts(calc_payload)

    estimated_total = (calc["estimated_amount"] + resolved["hold_amount"]).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if estimated_total > MAX_AMOUNT:
        raise _validation_error(
            f"Estimated amount cannot exceed {MAX_AMOUNT}.",
            code="VALUE_TOO_LARGE",
            field="estimated_amount",
        )

    sort_order = payload.get("sort_order")
    if sort_order is None:
        max_sort = (
            SchedulePeriodCost.objects.filter(schedule=schedule).aggregate(
                m=Max("sort_order")
            )["m"]
            or 0
        )
        sort_order = max_sort + 10

    period_cost = SchedulePeriodCost.objects.create(
        schedule=schedule,
        production_department=prod_dept,
        subcategory_template=subcat_tmpl,
        custom_subcategory=custom_subcat,
        item_name=item_name,
        group_label=(payload.get("group_label") or "").strip(),
        period_type=period_type,
        chargeable_day_rule=resolved["chargeable_day_rule"],
        is_manual_quantity_override=resolved["is_manual_quantity_override"],
        outward_travel_date=outward_travel_date,
        period_start_date=period_start_date,
        period_end_date=period_end_date,
        return_travel_date=return_travel_date,
        outward_travel_days=resolved["outward_travel_days"],
        return_travel_days=resolved["return_travel_days"],
        engagement_days=resolved["engagement_days"],
        calculation_mode=calc["calculation_mode"],
        base_mode=calc["base_mode"],
        quantity=calc["quantity"],
        unit=calc["unit"],
        rate=calc["rate"],
        fixed_amount=calc["fixed_amount"],
        hold_days=resolved["hold_days"],
        hold_rate=resolved["hold_rate"],
        hold_amount=resolved["hold_amount"],
        extension_unit_rate=resolved["extension_unit_rate"],
        extension_days_added=ZERO,
        extension_amount=ZERO,
        is_extension_cost=is_extension_cost,
        triggered_by_shooting_day=triggered_day,
        base_amount=calc["base_amount"],
        components_total=calc["components_total"],
        estimated_amount=estimated_total,
        original_estimated_amount=(ZERO if is_extension_cost else estimated_total),
        sort_order=sort_order,
        notes=(payload.get("notes") or "").strip(),
        created_by=user,
        updated_by=user,
    )

    if calc["components"]:
        SchedulePeriodCostComponent.objects.bulk_create(
            [
                SchedulePeriodCostComponent(
                    period_cost=period_cost,
                    component_type=c["component_type"],
                    label=c["label"],
                    amount=c["amount"],
                    sort_order=c["sort_order"],
                )
                for c in calc["components"]
            ]
        )

    subcat_name = _period_cost_subcat_name(period_cost)
    create_estimate_revision(
        production=production,
        schedule=schedule,
        period_cost=period_cost,
        department_name=prod_dept.effective_name,
        subcategory_name=subcat_name,
        item_name=period_cost.item_name,
        action_type=ScheduleEstimateRevision.ActionType.PERIOD_COST_CREATED,
        previous_amount=None,
        new_amount=period_cost.estimated_amount,
        previous_state=None,
        new_state=build_period_cost_snapshot(period_cost),
        reason=reason,
        changed_by=user,
    )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_period_cost_detail(
        production.id,
        schedule.id,
        period_cost.id,
        organization,
    )


@transaction.atomic
def update_period_cost(
    production_id,
    schedule_id,
    period_cost_id,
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
    period_cost = (
        SchedulePeriodCost.objects.select_for_update(of=("self",))
        .select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .filter(pk=period_cost_id, schedule=schedule, is_active=True)
        .first()
    )
    if period_cost is None:
        raise NotFound("Period cost not found in this schedule.")

    prev_amount = period_cost.estimated_amount
    prev_state = build_period_cost_snapshot(period_cost)

    item_name = (
        payload["item_name"].strip()
        if "item_name" in payload
        else period_cost.item_name
    )
    if not item_name:
        raise _validation_error(
            "Period cost item name is required.",
            code="ITEM_NAME_REQUIRED",
            field="item_name",
        )

    period_type = payload.get("period_type", period_cost.period_type)
    valid_period_types = {c[0] for c in SchedulePeriodCost.PeriodType.choices}
    if period_type not in valid_period_types:
        raise _validation_error(
            f"Unsupported period_type: {period_type}.",
            code="INVALID_PERIOD_TYPE",
            field="period_type",
        )

    outward_travel_date = (
        payload["outward_travel_date"]
        if "outward_travel_date" in payload
        else period_cost.outward_travel_date
    )
    period_start_date = (
        payload["period_start_date"]
        if "period_start_date" in payload
        else period_cost.period_start_date
    )
    period_end_date = (
        payload["period_end_date"]
        if "period_end_date" in payload
        else period_cost.period_end_date
    )
    return_travel_date = (
        payload["return_travel_date"]
        if "return_travel_date" in payload
        else period_cost.return_travel_date
    )
    _validate_period_chronology(
        outward_travel_date=outward_travel_date,
        period_start_date=period_start_date,
        period_end_date=period_end_date,
        return_travel_date=return_travel_date,
    )

    triggered_day = (
        _resolve_triggering_day(schedule, payload.get("triggered_by_shooting_day_id"))
        if "triggered_by_shooting_day_id" in payload
        else period_cost.triggered_by_shooting_day
    )

    prod_dept, subcat_tmpl, custom_subcat = (
        _resolve_schedule_department_and_subcategory_targets(
            production,
            schedule,
            payload,
            existing=period_cost,
            user=user,
        )
    )

    resolved = _resolve_period_chargeable_and_hold(
        payload,
        existing=period_cost,
        is_update=True,
    )

    merged_calc_payload = {
        "calculation_mode": period_cost.calculation_mode,
        "base_mode": period_cost.base_mode,
        "quantity": resolved["resolved_quantity"],
        "unit": period_cost.unit,
        "rate": period_cost.rate,
        "fixed_amount": period_cost.fixed_amount,
        "components": [
            {
                "component_type": comp.component_type,
                "label": comp.label,
                "amount": comp.amount,
                "sort_order": comp.sort_order,
            }
            for comp in period_cost.components.order_by("sort_order", "id")
        ],
    }
    for key in (
        "calculation_mode",
        "base_mode",
        "unit",
        "rate",
        "fixed_amount",
    ):
        if key in payload:
            merged_calc_payload[key] = payload[key]
    if "components" in payload:
        merged_calc_payload["components"] = payload["components"]
    elif (
        merged_calc_payload["calculation_mode"]
        != ScheduleEstimateItem.CalculationMode.MULTI_COMPONENT
    ):
        merged_calc_payload["components"] = []

    calc = compute_estimate_item_amounts(merged_calc_payload)

    estimated_total = (
        calc["estimated_amount"]
        + resolved["hold_amount"]
        + period_cost.extension_amount
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if estimated_total > MAX_AMOUNT:
        raise _validation_error(
            f"Estimated amount cannot exceed {MAX_AMOUNT}.",
            code="VALUE_TOO_LARGE",
            field="estimated_amount",
        )

    period_cost.production_department = prod_dept
    period_cost.subcategory_template = subcat_tmpl
    period_cost.custom_subcategory = custom_subcat
    period_cost.item_name = item_name
    if "group_label" in payload:
        period_cost.group_label = (payload["group_label"] or "").strip()
    period_cost.period_type = period_type
    period_cost.chargeable_day_rule = resolved["chargeable_day_rule"]
    period_cost.is_manual_quantity_override = resolved["is_manual_quantity_override"]
    period_cost.outward_travel_date = outward_travel_date
    period_cost.period_start_date = period_start_date
    period_cost.period_end_date = period_end_date
    period_cost.return_travel_date = return_travel_date
    period_cost.outward_travel_days = resolved["outward_travel_days"]
    period_cost.return_travel_days = resolved["return_travel_days"]
    period_cost.engagement_days = resolved["engagement_days"]
    period_cost.calculation_mode = calc["calculation_mode"]
    period_cost.base_mode = calc["base_mode"]
    period_cost.quantity = calc["quantity"]
    period_cost.unit = calc["unit"]
    period_cost.rate = calc["rate"]
    period_cost.fixed_amount = calc["fixed_amount"]
    period_cost.hold_days = resolved["hold_days"]
    period_cost.hold_rate = resolved["hold_rate"]
    period_cost.hold_amount = resolved["hold_amount"]
    period_cost.extension_unit_rate = resolved["extension_unit_rate"]
    if "triggered_by_shooting_day_id" in payload:
        period_cost.triggered_by_shooting_day = triggered_day
    period_cost.base_amount = calc["base_amount"]
    period_cost.components_total = calc["components_total"]
    period_cost.estimated_amount = estimated_total
    if "sort_order" in payload and payload["sort_order"] is not None:
        period_cost.sort_order = payload["sort_order"]
    if "notes" in payload:
        period_cost.notes = (payload["notes"] or "").strip()
    period_cost.updated_by = user
    period_cost.save()

    period_cost.components.all().delete()
    if calc["components"]:
        SchedulePeriodCostComponent.objects.bulk_create(
            [
                SchedulePeriodCostComponent(
                    period_cost=period_cost,
                    component_type=c["component_type"],
                    label=c["label"],
                    amount=c["amount"],
                    sort_order=c["sort_order"],
                )
                for c in calc["components"]
            ]
        )

    new_state = build_period_cost_snapshot(period_cost)
    if new_state != prev_state:
        subcat_name = _period_cost_subcat_name(period_cost)
        create_estimate_revision(
            production=production,
            schedule=schedule,
            period_cost=period_cost,
            department_name=prod_dept.effective_name,
            subcategory_name=subcat_name,
            item_name=period_cost.item_name,
            action_type=ScheduleEstimateRevision.ActionType.PERIOD_COST_UPDATED,
            previous_amount=prev_amount,
            new_amount=period_cost.estimated_amount,
            previous_state=prev_state,
            new_state=new_state,
            reason=reason,
            changed_by=user,
        )

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_period_cost_detail(
        production.id,
        schedule.id,
        period_cost.id,
        organization,
    )


def _resolve_extension_day_rate(period_cost, payload):
    override_rate_raw = payload.get("override_rate")
    if override_rate_raw is not None and override_rate_raw != "":
        return _to_non_negative_decimal(
            override_rate_raw, field_name="override_rate", max_value=MAX_AMOUNT
        )
    if period_cost.extension_unit_rate is not None:
        return period_cost.extension_unit_rate

    eff_mode = _effective_rate_mode(period_cost.calculation_mode, period_cost.base_mode)
    if (
        bool(payload.get("use_existing_rate", False))
        and eff_mode in RATE_CALCULATION_MODES
        and period_cost.rate is not None
    ):
        return period_cost.rate

    raise _validation_error(
        "Specify override_rate, configure extension_unit_rate on the period cost, "
        "set use_existing_rate=true (for rate-based items), or supply additional_fixed_amount.",
        code="EXTENSION_RATE_REQUIRED",
        field="override_rate",
    )


def _resolve_extension_hold_rate(period_cost, payload):
    override_hold_raw = payload.get("override_hold_rate")
    if override_hold_raw is not None and override_hold_raw != "":
        return _to_non_negative_decimal(
            override_hold_raw, field_name="override_hold_rate", max_value=MAX_AMOUNT
        )
    if (
        bool(payload.get("use_existing_hold_rate", False))
        and period_cost.hold_rate is not None
    ):
        return period_cost.hold_rate

    raise _validation_error(
        "Specify override_hold_rate or set use_existing_hold_rate=true when extending hold days.",
        code="HOLD_EXTENSION_RATE_REQUIRED",
        field="override_hold_rate",
    )


def _apply_period_cost_extension_locked(
    *,
    production,
    schedule,
    period_cost,
    payload,
    default_triggered_day=None,
    default_reason="",
    user=None,
):
    _ensure_production_department_active_for_schedule_write(
        period_cost.production_department
    )
    prev_amount = period_cost.estimated_amount
    prev_state = build_period_cost_snapshot(period_cost)

    add_days = _to_non_negative_decimal(
        payload.get("additional_days", ZERO),
        field_name="additional_days",
        default_if_blank=ZERO,
        max_value=MAX_QUANTITY,
    )
    add_hold_days = _to_non_negative_decimal(
        payload.get("additional_hold_days", ZERO),
        field_name="additional_hold_days",
        default_if_blank=ZERO,
        max_value=MAX_QUANTITY,
    )
    add_fixed = _to_non_negative_decimal(
        payload.get("additional_fixed_amount", ZERO),
        field_name="additional_fixed_amount",
        default_if_blank=ZERO,
        max_value=MAX_AMOUNT,
    )

    if add_days == ZERO and add_hold_days == ZERO and add_fixed == ZERO:
        raise _validation_error(
            "Provide a positive additional_days, additional_hold_days, or additional_fixed_amount.",
            code="EXTENSION_DELTA_REQUIRED",
            field="additional_days",
        )

    days_delta_amount = ZERO
    if add_days > ZERO:
        ext_rate = _resolve_extension_day_rate(period_cost, payload)
        days_delta_amount = (add_days * ext_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    hold_delta_amount = ZERO
    if add_hold_days > ZERO:
        ext_hold_rate = _resolve_extension_hold_rate(period_cost, payload)
        hold_delta_amount = (add_hold_days * ext_hold_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    total_delta = (days_delta_amount + hold_delta_amount + add_fixed).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    new_extension_days = (period_cost.extension_days_added + add_days + add_hold_days).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    new_extension_amount = (period_cost.extension_amount + total_delta).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    new_estimated_total = (
        period_cost.base_amount
        + period_cost.hold_amount
        + period_cost.components_total
        + new_extension_amount
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if new_extension_days > MAX_QUANTITY or new_estimated_total > MAX_AMOUNT:
        raise _validation_error(
            f"Extended amount cannot exceed {MAX_AMOUNT}.",
            code="VALUE_TOO_LARGE",
            field="additional_days",
        )

    new_period_end_date = (
        payload["new_period_end_date"]
        if "new_period_end_date" in payload and payload["new_period_end_date"] is not None
        else period_cost.period_end_date
    )
    new_return_travel_date = (
        payload["new_return_travel_date"]
        if "new_return_travel_date" in payload and payload["new_return_travel_date"] is not None
        else period_cost.return_travel_date
    )
    _validate_period_chronology(
        outward_travel_date=period_cost.outward_travel_date,
        period_start_date=period_cost.period_start_date,
        period_end_date=new_period_end_date,
        return_travel_date=new_return_travel_date,
    )

    if "triggered_by_shooting_day_id" in payload:
        triggered_day = _resolve_triggering_day(
            schedule, payload.get("triggered_by_shooting_day_id")
        )
    else:
        triggered_day = default_triggered_day or period_cost.triggered_by_shooting_day

    period_cost.extension_days_added = new_extension_days
    period_cost.extension_amount = new_extension_amount
    period_cost.estimated_amount = new_estimated_total
    period_cost.period_end_date = new_period_end_date
    period_cost.return_travel_date = new_return_travel_date
    period_cost.triggered_by_shooting_day = triggered_day
    period_cost.updated_by = user
    # NOTE: original_estimated_amount is NEVER altered during extension.
    period_cost.save()

    new_state = build_period_cost_snapshot(period_cost)
    resolved_reason = (payload.get("reason") or default_reason or "").strip()
    subcat_name = _period_cost_subcat_name(period_cost)
    create_estimate_revision(
        production=production,
        schedule=schedule,
        period_cost=period_cost,
        department_name=period_cost.production_department.effective_name,
        subcategory_name=subcat_name,
        item_name=period_cost.item_name,
        action_type=ScheduleEstimateRevision.ActionType.PERIOD_COST_EXTENDED,
        previous_amount=prev_amount,
        new_amount=period_cost.estimated_amount,
        previous_state=prev_state,
        new_state=new_state,
        reason=resolved_reason,
        changed_by=user,
    )
    return period_cost


@transaction.atomic
def extend_period_cost(
    production_id,
    schedule_id,
    period_cost_id,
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
    period_cost = (
        SchedulePeriodCost.objects.select_for_update(of=("self",))
        .select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .filter(pk=period_cost_id, schedule=schedule, is_active=True)
        .first()
    )
    if period_cost is None:
        raise NotFound("Period cost not found in this schedule.")

    _apply_period_cost_extension_locked(
        production=production,
        schedule=schedule,
        period_cost=period_cost,
        payload=payload,
        user=user,
    )
    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    return get_period_cost_detail(
        production.id,
        schedule.id,
        period_cost.id,
        organization,
    )


@transaction.atomic
def apply_extension_impact(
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
    extensions = payload.get("extensions") or []
    if not extensions:
        raise _validation_error(
            "Provide at least one extension entry to apply.",
            code="EXTENSIONS_REQUIRED",
            field="extensions",
        )

    ids = [row["period_cost_id"] for row in extensions]
    if len(ids) != len(set(ids)):
        raise _validation_error(
            "Duplicate period_cost_id values are not allowed in a single batch.",
            code="DUPLICATE_PERIOD_COST_IN_BATCH",
            field="extensions",
        )

    default_triggered_day = _resolve_triggering_day(
        schedule,
        payload.get("triggered_by_shooting_day_id"),
    )
    default_reason = (payload.get("reason") or "").strip()

    locked_map = {
        pc.id: pc
        for pc in SchedulePeriodCost.objects.select_for_update(of=("self",))
        .select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .filter(schedule=schedule, pk__in=ids, is_active=True)
    }

    updated_ids = []
    for entry in extensions:
        pc_id = entry["period_cost_id"]
        pc = locked_map.get(pc_id)
        if pc is None:
            raise NotFound(f"Period cost #{pc_id} not found in this schedule.")
        _apply_period_cost_extension_locked(
            production=production,
            schedule=schedule,
            period_cost=pc,
            payload=entry,
            default_triggered_day=default_triggered_day,
            default_reason=default_reason,
            user=user,
        )
        updated_ids.append(pc.id)

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])

    refreshed = {
        pc.id: _serialize_period_cost(pc)
        for pc in SchedulePeriodCost.objects.select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .filter(pk__in=updated_ids)
    }
    metrics = _compute_schedule_metrics(schedule)

    return {
        "updated_period_costs": [refreshed[pid] for pid in updated_ids],
        "shooting_days_estimated_total": metrics["shooting_days_estimated_total"],
        "period_costs_total": metrics["period_costs_total"],
        "estimated_total": metrics["estimated_total"],
    }


@transaction.atomic
def delete_period_cost(
    production_id,
    schedule_id,
    period_cost_id,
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
    period_cost = (
        SchedulePeriodCost.objects.select_for_update(of=("self",))
        .select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .prefetch_related("components")
        .filter(pk=period_cost_id, schedule=schedule, is_active=True)
        .first()
    )
    if period_cost is None:
        raise NotFound("Period cost not found in this schedule.")

    prev_amount = period_cost.estimated_amount
    prev_state = build_period_cost_snapshot(period_cost)
    subcat_name = _period_cost_subcat_name(period_cost)

    create_estimate_revision(
        production=production,
        schedule=schedule,
        period_cost=period_cost,
        department_name=period_cost.production_department.effective_name,
        subcategory_name=subcat_name,
        item_name=period_cost.item_name,
        action_type=ScheduleEstimateRevision.ActionType.PERIOD_COST_DELETED,
        previous_amount=prev_amount,
        new_amount=None,
        previous_state=prev_state,
        new_state=None,
        reason=reason,
        changed_by=user,
    )
    period_cost.delete()

    schedule.updated_by = user
    schedule.save(update_fields=["updated_by", "updated_at"])


# ============================================================
# REVISION HISTORY & VALIDATED ESTIMATE BASELINE RECOVERY
# ============================================================

def list_schedule_revisions(
    production_id,
    schedule_id,
    organization,
    *,
    shooting_day_id=None,
    day_department_id=None,
    estimate_item_id=None,
    period_cost_id=None,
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
        qs = qs.filter(
            Q(estimate_item_id=estimate_item_id)
            | Q(estimate_item_id_snapshot=estimate_item_id)
        )
    if period_cost_id is not None:
        qs = qs.filter(
            Q(period_cost_id=period_cost_id)
            | Q(period_cost_id_snapshot=period_cost_id)
        )

    return [
        {
            "id": rev.id,
            "schedule_id": rev.schedule_id,
            "shooting_day_id": rev.shooting_day_id,
            "day_number": rev.shooting_day.day_number if rev.shooting_day else None,
            "day_department_id": rev.day_department_id,
            "estimate_item_id": rev.estimate_item_id,
            "estimate_item_id_snapshot": rev.estimate_item_id_snapshot,
            "period_cost_id": rev.period_cost_id,
            "period_cost_id_snapshot": rev.period_cost_id_snapshot,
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


_REVISION_CREATE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.INITIAL,
        ScheduleEstimateRevision.ActionType.ITEM_CREATED,
        ScheduleEstimateRevision.ActionType.SHARED_COST_ALLOCATED,
    }
)
_REVISION_UPDATE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
        ScheduleEstimateRevision.ActionType.SHARED_COST_UPDATED,
    }
)
_REVISION_DELETE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.ITEM_DELETED,
        ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
    }
)
_REVISION_ITEM_ACTIONS = (
    _REVISION_CREATE_ACTIONS
    | _REVISION_UPDATE_ACTIONS
    | _REVISION_DELETE_ACTIONS
)

_REVISION_PERIOD_CREATE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.PERIOD_COST_CREATED,
    }
)
_REVISION_PERIOD_UPDATE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.PERIOD_COST_UPDATED,
        ScheduleEstimateRevision.ActionType.PERIOD_COST_EXTENDED,
    }
)
_REVISION_PERIOD_DELETE_ACTIONS = frozenset(
    {
        ScheduleEstimateRevision.ActionType.PERIOD_COST_DELETED,
    }
)
_REVISION_PERIOD_ACTIONS = (
    _REVISION_PERIOD_CREATE_ACTIONS
    | _REVISION_PERIOD_UPDATE_ACTIONS
    | _REVISION_PERIOD_DELETE_ACTIONS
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
        parsed_hold = (
            _parse_quantized_decimal(state["hold_amount"])
            if state.get("hold_amount") is not None
            else ZERO
        )
        parsed_ext = (
            _parse_quantized_decimal(state["extension_amount"])
            if state.get("extension_amount") is not None
            else ZERO
        )
        if (
            parsed_base is None
            or parsed_comp is None
            or parsed_hold is None
            or parsed_ext is None
        ):
            return False
        if (parsed_base + parsed_hold + parsed_comp + parsed_ext).quantize(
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


def _validate_transition_revision(
    prev_rev,
    rev,
    *,
    update_actions=_REVISION_UPDATE_ACTIONS,
    delete_actions=_REVISION_DELETE_ACTIONS,
):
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

    if rev.action_type in update_actions:
        if rev.new_amount is None or rev.new_amount < ZERO:
            return False, "Update revision has missing or negative new_amount."
        if not _validate_revision_state_amount(
            rev.new_state, rev.new_amount, expect_dict=True
        ):
            return False, "Update revision new_amount is inconsistent with new_state."
    elif rev.action_type in delete_actions:
        if rev.new_amount is not None or rev.new_state is not None:
            return False, "Deletion revision must not contain new_amount or new_state."
    else:
        return False, "Unexpected revision action type in item history."

    return True, ""


def _validate_snapshot_revision_chain(
    grp,
    *,
    create_actions=_REVISION_CREATE_ACTIONS,
    update_actions=_REVISION_UPDATE_ACTIONS,
    delete_actions=_REVISION_DELETE_ACTIONS,
):
    """
    Validate the complete snapshot-ID revision chain for a deleted item:
    creation/update/deletion counts, chronology, per-item revision_number +1
    continuity, previous/new state & amount chaining, and internal consistency.
    """
    if not grp:
        return False, "Empty revision history."

    create_revs = [r for r in grp if r.action_type in create_actions]
    delete_revs = [r for r in grp if r.action_type in delete_actions]

    if not create_revs:
        return False, "Missing creation revision for snapshot item."
    if len(create_revs) > 1:
        return False, "Duplicate creation revisions found in snapshot history."
    if not delete_revs:
        return False, "Missing deletion revision for non-active snapshot item."
    if len(delete_revs) > 1:
        return False, "Duplicate deletion revisions found in snapshot history."

    if grp[0].action_type not in create_actions:
        return (
            False,
            "Incorrect revision chronology: creation must be the first revision.",
        )
    if grp[-1].action_type not in delete_actions:
        return (
            False,
            "Incorrect revision chronology or revision recorded after deletion.",
        )

    for mid_rev in grp[1:-1]:
        if mid_rev.action_type not in update_actions:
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
        valid_step, reason = _validate_transition_revision(
            grp[idx - 1],
            grp[idx],
            update_actions=update_actions,
            delete_actions=delete_actions,
        )
        if not valid_step:
            return False, reason

    return True, ""


def _extract_revision_state_field(rev, field_name, fallback_rev=None, default=None):
    for candidate in (rev, fallback_rev):
        if candidate is None:
            continue
        for state in (candidate.new_state, candidate.previous_state):
            if isinstance(state, dict) and state.get(field_name) is not None:
                return state[field_name]
    return default


def _extract_revision_calc_mode(rev, fallback_rev=None):
    return _extract_revision_state_field(
        rev,
        "calculation_mode",
        fallback_rev=fallback_rev,
        default=ScheduleEstimateItem.CalculationMode.FIXED,
    )


def _same_legacy_department_scope(track, rev):
    if track["shooting_day_id"] != rev.shooting_day_id:
        return False
    if track["day_department_id"] is not None or rev.day_department_id is not None:
        return track["day_department_id"] == rev.day_department_id
    return track["department_name_norm"] == _normalized_name(
        rev.department_name_snapshot
    )


def _recover_deleted_items_from_revisions(schedule, active_item_ids):
    """
    Reconstruct deleted estimate items (including pre-0007 records with
    estimate_item_id=NULL and post-0007 records with estimate_item_id_snapshot)
    from immutable ScheduleEstimateRevision history without double-counting
    active items or recovering ambiguous/malformed histories.
    """
    revs = list(
        ScheduleEstimateRevision.objects.filter(
            schedule=schedule,
            action_type__in=_REVISION_ITEM_ACTIONS,
        )
        .select_related(
            "shooting_day",
            "day_department__production_department__department_template",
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

    snapshot_groups = {}
    complete_snapshot_ids = set()
    for rev in candidate_revs:
        snap_id = rev.estimate_item_id_snapshot
        if snap_id is not None:
            snapshot_groups.setdefault(snap_id, []).append(rev)
            if rev.action_type in _REVISION_CREATE_ACTIONS:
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
        is_ext_cost = bool(
            isinstance(initial_rev.new_state, dict)
            and initial_rev.new_state.get("is_extension_cost")
        )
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
                "original_estimate": ZERO if is_ext_cost else initial_rev.new_amount,
            }
        )

    legacy_revs = [
        rev
        for rev in candidate_revs
        if rev.estimate_item_id_snapshot not in complete_snapshot_ids
    ]

    open_tracks = []
    closed_tracks = []
    for rev in legacy_revs:
        if rev.action_type in _REVISION_CREATE_ACTIONS:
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

            if rev.action_type in _REVISION_UPDATE_ACTIONS:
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
                if rev.action_type in _REVISION_DELETE_ACTIONS:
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


def _recover_deleted_period_costs_from_revisions(schedule, active_period_cost_ids):
    """
    Reconstruct deleted SchedulePeriodCost estimates from immutable
    ScheduleEstimateRevision history using period_cost_id_snapshot without
    double-counting active period costs or recovering malformed chains.
    """
    revs = list(
        ScheduleEstimateRevision.objects.filter(
            schedule=schedule,
            action_type__in=_REVISION_PERIOD_ACTIONS,
        ).order_by("created_at", "id")
    )

    candidate_revs = [
        rev
        for rev in revs
        if (
            rev.period_cost_id not in active_period_cost_ids
            and rev.period_cost_id_snapshot not in active_period_cost_ids
        )
    ]

    snapshot_groups = {}
    orphan_revs = []
    for rev in candidate_revs:
        snap_id = rev.period_cost_id_snapshot
        if snap_id is None:
            orphan_revs.append(rev)
            continue
        snapshot_groups.setdefault(snap_id, []).append(rev)

    recovered = []
    ambiguous = [
        {
            "shooting_day_id": None,
            "department_name": rev.department_name_snapshot,
            "subcategory_name": rev.subcategory_name_snapshot,
            "item_name": rev.item_name_snapshot,
            "revision_ids": [rev.id],
            "reason": "Period-cost revision missing period_cost_id_snapshot.",
        }
        for rev in orphan_revs
    ]

    for snap_id in sorted(snapshot_groups):
        grp = snapshot_groups[snap_id]
        is_valid, invalid_reason = _validate_snapshot_revision_chain(
            grp,
            create_actions=_REVISION_PERIOD_CREATE_ACTIONS,
            update_actions=_REVISION_PERIOD_UPDATE_ACTIONS,
            delete_actions=_REVISION_PERIOD_DELETE_ACTIONS,
        )
        if not is_valid:
            ambiguous.append(
                {
                    "shooting_day_id": None,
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
        is_ext_cost = bool(
            isinstance(initial_rev.new_state, dict)
            and initial_rev.new_state.get("is_extension_cost")
        )
        recovered.append(
            {
                "id": snap_id,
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
                "period_type": _extract_revision_state_field(
                    initial_rev,
                    "period_type",
                    fallback_rev=final_rev,
                    default=SchedulePeriodCost.PeriodType.ONE_TIME_LICENCE,
                ),
                "period_start_date": _extract_revision_state_field(
                    initial_rev,
                    "period_start_date",
                    fallback_rev=final_rev,
                ),
                "period_end_date": _extract_revision_state_field(
                    initial_rev,
                    "period_end_date",
                    fallback_rev=final_rev,
                ),
                "original_estimate": ZERO if is_ext_cost else initial_rev.new_amount,
            }
        )

    return recovered, ambiguous


def _get_or_init_summary_dept_entry_by_name(
    dept_map,
    production,
    dept_name,
    prod_depts_cache,
):
    if prod_depts_cache["data"] is None:
        prod_depts_cache["data"] = {
            _normalized_name(pd.effective_name): pd
            for pd in ProductionCustomDepartment.objects.filter(
                production=production
            ).select_related("department_template")
        }

    resolved_name = dept_name or "Deleted Department"
    matched_pd = prod_depts_cache["data"].get(_normalized_name(resolved_name))
    if matched_pd is not None:
        dept_key = _department_key_for_prod_dept(matched_pd)
        resolved_name = matched_pd.effective_name
        dept_code = matched_pd.effective_code
        dept_sort = matched_pd.sort_order
        prod_dept_id = matched_pd.id
        dept_tmpl_id = matched_pd.department_template_id
        is_custom = matched_pd.is_custom
    else:
        dept_key = f"DEL:{_normalized_name(resolved_name)}"
        dept_code = ""
        dept_sort = 9999
        prod_dept_id = None
        dept_tmpl_id = None
        is_custom = True

    return dept_map.setdefault(
        dept_key,
        {
            "department_key": dept_key,
            "production_department_id": prod_dept_id,
            "department_template_id": dept_tmpl_id,
            "is_custom": is_custom,
            "name": resolved_name,
            "code": dept_code,
            "sort_order": dept_sort,
            "original_estimate": ZERO,
            "revised_estimate": ZERO,
            "subcategories": {},
        },
    )


def get_schedule_estimate_summary(production_id, schedule_id, organization):
    """
    Build an estimate-only schedule breakdown (Department -> Subcategory ->
    Estimate Item hierarchy + Day-level totals + Period-cost totals) for
    Schedule summaries and future Expense Module integration.

    Preserves deleted line items and deleted period costs in Original Estimate
    (via ScheduleEstimateRevision) while Revised Estimate reflects active items
    only. Contains zero actual expense, variance, or recording-status state.
    """
    production = _get_production_or_404(production_id, organization)
    schedule = _get_schedule_or_404(production, schedule_id)
    days = _load_schedule_tree(schedule)

    dept_map = {}
    day_stats = {}
    active_item_ids = set()
    days_original = ZERO
    days_revised = ZERO

    for day in days:
        if day.status == ShootingDay.Status.CANCELLED:
            continue

        day_original = ZERO
        day_revised = ZERO

        for dd in day.day_departments.all():
            prod_dept = dd.production_department
            dept_key = _department_key_for_prod_dept(prod_dept)
            dept_entry = dept_map.setdefault(
                dept_key,
                {
                    "department_key": dept_key,
                    "production_department_id": prod_dept.id,
                    "department_template_id": prod_dept.department_template_id,
                    "is_custom": prod_dept.is_custom,
                    "name": dd.name,
                    "code": dd.code,
                    "sort_order": dd.sort_order,
                    "original_estimate": ZERO,
                    "revised_estimate": ZERO,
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
                        "items": [],
                    },
                )

                for item in sub.items.all():
                    active_item_ids.add(item.id)
                    orig = item.original_estimated_amount
                    rev = item.estimated_amount

                    sub_entry["items"].append(
                        {
                            "id": item.id,
                            "scope": "DAY_ITEM",
                            "shooting_day_id": day.id,
                            "day_number": day.day_number,
                            "shoot_date": day.shoot_date,
                            "item_name": item.item_name,
                            "calculation_mode": item.calculation_mode,
                            "period_type": None,
                            "period_start_date": None,
                            "period_end_date": None,
                            "original_estimate": orig,
                            "revised_estimate": rev,
                        }
                    )

                    sub_entry["original_estimate"] += orig
                    sub_entry["revised_estimate"] += rev
                    dept_entry["original_estimate"] += orig
                    dept_entry["revised_estimate"] += rev
                    day_original += orig
                    day_revised += rev
                    days_original += orig
                    days_revised += rev

        day_stats[day.id] = {
            "day": day,
            "original_estimate": day_original,
            "revised_estimate": day_revised,
        }

    recovered_deleted, ambiguous_histories = _recover_deleted_items_from_revisions(
        schedule,
        active_item_ids,
    )

    prod_depts_cache = {"data": None}
    for del_item in recovered_deleted:
        day_id = del_item["shooting_day_id"]
        if day_id not in day_stats:
            continue
        day_obj = day_stats[day_id]["day"]

        dd = del_item["day_department"]
        if dd is not None:
            prod_dept = dd.production_department
            dept_key = _department_key_for_prod_dept(prod_dept)
            dept_entry = dept_map.setdefault(
                dept_key,
                {
                    "department_key": dept_key,
                    "production_department_id": prod_dept.id,
                    "department_template_id": prod_dept.department_template_id,
                    "is_custom": prod_dept.is_custom,
                    "name": dd.name,
                    "code": dd.code,
                    "sort_order": dd.sort_order,
                    "original_estimate": ZERO,
                    "revised_estimate": ZERO,
                    "subcategories": {},
                },
            )
        else:
            dept_entry = _get_or_init_summary_dept_entry_by_name(
                dept_map,
                production,
                del_item["department_name"],
                prod_depts_cache,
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
                "items": [],
            },
        )

        orig = del_item["original_estimate"]
        sub_entry["items"].append(
            {
                "id": del_item["id"],
                "scope": "DAY_ITEM",
                "shooting_day_id": day_obj.id,
                "day_number": day_obj.day_number,
                "shoot_date": day_obj.shoot_date,
                "item_name": del_item["item_name"],
                "calculation_mode": del_item["calculation_mode"],
                "period_type": None,
                "period_start_date": None,
                "period_end_date": None,
                "is_deleted": True,
                "original_estimate": orig,
                "revised_estimate": ZERO,
            }
        )

        # Deleted items contribute to Original Estimate only; never inflate Revised
        sub_entry["original_estimate"] += orig
        dept_entry["original_estimate"] += orig
        day_stats[day_id]["original_estimate"] += orig
        days_original += orig

    # Production Period & One-Time Costs (Schedule-level)
    active_period_costs = list(
        SchedulePeriodCost.objects.filter(schedule=schedule, is_active=True)
        .select_related(
            "production_department__department_template",
            "subcategory_template",
            "custom_subcategory",
        )
        .order_by("sort_order", "id")
    )
    active_period_cost_ids = set()
    period_original = ZERO
    period_revised = ZERO
    period_cost_rows = []

    for pc in active_period_costs:
        active_period_cost_ids.add(pc.id)
        prod_dept = pc.production_department
        dept_key = _department_key_for_prod_dept(prod_dept)
        dept_entry = dept_map.setdefault(
            dept_key,
            {
                "department_key": dept_key,
                "production_department_id": prod_dept.id,
                "department_template_id": prod_dept.department_template_id,
                "is_custom": prod_dept.is_custom,
                "name": prod_dept.effective_name,
                "code": prod_dept.effective_code,
                "sort_order": prod_dept.sort_order,
                "original_estimate": ZERO,
                "revised_estimate": ZERO,
                "subcategories": {},
            },
        )
        sub_name = _period_cost_subcat_name(pc) or "General"
        sub_sort = (
            pc.subcategory_template.sort_order
            if pc.subcategory_template is not None
            else (pc.custom_subcategory.sort_order if pc.custom_subcategory is not None else 9999)
        )
        sub_key = _normalized_name(sub_name)
        sub_entry = dept_entry["subcategories"].setdefault(
            sub_key,
            {
                "name": sub_name,
                "sort_order": sub_sort,
                "original_estimate": ZERO,
                "revised_estimate": ZERO,
                "items": [],
            },
        )

        orig = pc.original_estimated_amount
        rev = pc.estimated_amount
        item_row = {
            "id": pc.id,
            "scope": "PERIOD_COST",
            "shooting_day_id": None,
            "day_number": None,
            "shoot_date": None,
            "item_name": pc.item_name,
            "calculation_mode": pc.calculation_mode,
            "period_type": pc.period_type,
            "period_start_date": pc.period_start_date,
            "period_end_date": pc.period_end_date,
            "original_estimate": orig,
            "revised_estimate": rev,
        }
        sub_entry["items"].append(item_row)
        period_cost_rows.append(
            {
                **item_row,
                "department_name": dept_entry["name"],
                "subcategory_name": sub_name,
                "is_deleted": False,
            }
        )

        sub_entry["original_estimate"] += orig
        sub_entry["revised_estimate"] += rev
        dept_entry["original_estimate"] += orig
        dept_entry["revised_estimate"] += rev
        period_original += orig
        period_revised += rev

    recovered_period_costs, period_ambiguous = (
        _recover_deleted_period_costs_from_revisions(
            schedule,
            active_period_cost_ids,
        )
    )
    ambiguous_histories.extend(period_ambiguous)

    for del_pc in recovered_period_costs:
        dept_entry = _get_or_init_summary_dept_entry_by_name(
            dept_map,
            production,
            del_pc["department_name"],
            prod_depts_cache,
        )
        sub_name = del_pc["subcategory_name"] or "General"
        sub_key = _normalized_name(sub_name)
        sub_entry = dept_entry["subcategories"].setdefault(
            sub_key,
            {
                "name": sub_name,
                "sort_order": 9999,
                "original_estimate": ZERO,
                "revised_estimate": ZERO,
                "items": [],
            },
        )
        orig = del_pc["original_estimate"]
        del_row = {
            "id": del_pc["id"],
            "scope": "PERIOD_COST",
            "shooting_day_id": None,
            "day_number": None,
            "shoot_date": None,
            "item_name": del_pc["item_name"],
            "calculation_mode": del_pc["calculation_mode"],
            "period_type": del_pc["period_type"],
            "period_start_date": del_pc["period_start_date"],
            "period_end_date": del_pc["period_end_date"],
            "is_deleted": True,
            "original_estimate": orig,
            "revised_estimate": ZERO,
        }
        sub_entry["items"].append(del_row)
        period_cost_rows.append(
            {
                **del_row,
                "department_name": dept_entry["name"],
                "subcategory_name": sub_name,
            }
        )

        # Deleted period costs contribute to Original Estimate only
        sub_entry["original_estimate"] += orig
        dept_entry["original_estimate"] += orig
        period_original += orig

    day_rows = [
        {
            "shooting_day_id": day.id,
            "day_number": day.day_number,
            "shoot_date": day.shoot_date,
            "original_estimate": day_stats[day.id]["original_estimate"],
            "revised_estimate": day_stats[day.id]["revised_estimate"],
        }
        for day in days
        if day.id in day_stats
    ]

    departments_out = []
    for dept in sorted(
        dept_map.values(),
        key=lambda d: (d["sort_order"], d["name"].lower()),
    ):
        subcats_out = [
            {
                "name": sub["name"],
                "original_estimate": sub["original_estimate"],
                "revised_estimate": sub["revised_estimate"],
                "items": sub["items"],
            }
            for sub in sorted(
                dept["subcategories"].values(),
                key=lambda s: (s["sort_order"], s["name"].lower()),
            )
        ]

        departments_out.append(
            {
                "department_key": dept["department_key"],
                "production_department_id": dept["production_department_id"],
                "department_template_id": dept["department_template_id"],
                "is_custom": dept["is_custom"],
                "name": dept["name"],
                "code": dept["code"],
                "original_estimate": dept["original_estimate"],
                "revised_estimate": dept["revised_estimate"],
                "subcategories": subcats_out,
            }
        )

    sched_original = days_original + period_original
    sched_revised = days_revised + period_revised

    return {
        "schedule_id": schedule.id,
        "schedule_name": schedule.name,
        "production_id": production.id,
        "production_name": production.name,
        "summary": {
            "shooting_days_original_estimate": days_original,
            "shooting_days_revised_estimate": days_revised,
            "period_costs_original_estimate": period_original,
            "period_costs_revised_estimate": period_revised,
            "original_estimate": sched_original,
            "revised_estimate": sched_revised,
            "has_ambiguous_history": bool(ambiguous_histories),
            "ambiguous_histories": ambiguous_histories,
        },
        "departments": departments_out,
        "shooting_days": day_rows,
        "period_costs": period_cost_rows,
    }