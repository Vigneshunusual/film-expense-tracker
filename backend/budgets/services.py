"""
Budget Module business logic layer.

Three-model separation:
- DepartmentTemplate: Global predefined built-in department library.
- ProductionCustomDepartment: Production-scoped department identity and
  description customization shared across Budget and Schedule without requiring
  a financial allocation (either linked to a DepartmentTemplate for built-in
  description overrides, or custom with department_template=NULL).
- DepartmentBudget: Optional production-specific financial allocation
  referencing a ProductionCustomDepartment.

All writes lock the target Production row with select_for_update() inside an
atomic transaction before validating status permissions and total budget limits.
"""

from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Max, Q, Sum
from django.db.models.functions import Lower, Trim
from rest_framework.exceptions import NotFound, ValidationError

from productions.models import Production

from .models import (
    DepartmentBudget,
    DepartmentTemplate,
    ProductionCustomDepartment,
)

ZERO = Decimal("0.00")
MAX_ALLOCATED_AMOUNT = Decimal("9999999999999999.99")
MAX_DESCRIPTION_LENGTH = 1000
MAX_CUSTOM_DESCRIPTION_LENGTH = MAX_DESCRIPTION_LENGTH

NOT_CONFIGURED_MESSAGE = (
    "Production budget has not been configured. "
    "Please set the total production budget before allocating department budgets."
)

READ_ONLY_PRODUCTION_STATUSES = frozenset(
    {
        Production.Status.COMPLETED,
        Production.Status.ARCHIVED,
    }
)

ALLOWED_CODE_RETRY_CONSTRAINTS = frozenset(
    {
        "unique_prod_custom_dept_code_ci",
    }
)
NAME_UNIQUE_CONSTRAINTS = frozenset(
    {
        "unique_prod_custom_dept_name_ci",
    }
)


# ============================================================
# INTERNAL VALIDATION, LOCKING & SAFE RETRY HELPERS
# ============================================================

def _validation_error(message, code="INVALID_BUDGET_OPERATION", field=None):
    if field:
        return ValidationError({field: [message]}, code=code)
    return ValidationError({"detail": message}, code=code)


def _to_non_negative_decimal(value, field_name="allocated_amount"):
    if value is None or value == "":
        return ZERO

    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise _validation_error(
            "Enter a valid numeric budget amount.",
            code="INVALID_AMOUNT",
            field=field_name,
        )

    if not amount.is_finite():
        raise _validation_error(
            "Budget amount must be a finite number.",
            code="INVALID_AMOUNT",
            field=field_name,
        )

    if amount < ZERO:
        raise _validation_error(
            "Allocated amount cannot be negative.",
            code="NEGATIVE_AMOUNT",
            field=field_name,
        )

    # Reject values exceeding DecimalField(max_digits=18, decimal_places=2)
    # BEFORE quantizing or touching the database.
    if amount > MAX_ALLOCATED_AMOUNT:
        raise _validation_error(
            f"Allocated amount cannot exceed {MAX_ALLOCATED_AMOUNT}.",
            code="AMOUNT_TOO_LARGE",
            field=field_name,
        )

    if amount.as_tuple().exponent < -2:
        raise _validation_error(
            "Allocated amount cannot have more than 2 decimal places.",
            code="INVALID_DECIMAL_PRECISION",
            field=field_name,
        )

    return amount.quantize(Decimal("0.01"))


def _get_unique_violation_constraint(exc):
    """
    Return the violated PostgreSQL constraint name when IntegrityError wraps a
    unique_violation (SQLSTATE 23505); otherwise return None.
    """
    cause = getattr(exc, "__cause__", None)
    pgcode = getattr(cause, "pgcode", None) or getattr(cause, "sqlstate", None)

    if pgcode != "23505":
        return None

    diag = getattr(cause, "diag", None)
    return getattr(diag, "constraint_name", None) if diag else None


def _is_code_uniqueness_error(exc, constraint_name):
    """
    Return True ONLY when IntegrityError is a PostgreSQL unique_violation
    (SQLSTATE 23505) on unique_dept_budget_code_ci.
    """
    if constraint_name not in ALLOWED_CODE_RETRY_CONSTRAINTS:
        return False

    return _get_unique_violation_constraint(exc) == constraint_name


def _save_with_code_retry(
    save_fn,
    constraint_name,
    max_attempts=5,
    *,
    duplicate_name_message=None,
):
    """
    Run save inside a transaction savepoint, retry if a concurrent write hit
    unique_dept_budget_code_ci, and cleanly convert unique_dept_budget_name_ci
    violations into a field ValidationError without poisoning the outer txn.
    """
    if constraint_name not in ALLOWED_CODE_RETRY_CONSTRAINTS:
        raise ValueError(f"Unsupported code retry constraint: {constraint_name}")

    last_exc = None

    for _ in range(max_attempts):
        try:
            with transaction.atomic():
                return save_fn()
        except IntegrityError as exc:
            violated_constraint = _get_unique_violation_constraint(exc)
            if violated_constraint == constraint_name:
                last_exc = exc
                continue
            if (
                duplicate_name_message is not None
                and violated_constraint in NAME_UNIQUE_CONSTRAINTS
            ):
                raise _validation_error(
                    duplicate_name_message,
                    code="DUPLICATE_DEPARTMENT_NAME",
                    field="name",
                ) from exc
            raise

    raise last_exc


def _normalized_name_value(value):
    return (value or "").strip().lower()


def _template_exists_with_name(cleaned_name):
    return (
        DepartmentTemplate.objects.filter(is_active=True)
        .annotate(normalized_name=Lower(Trim("name")))
        .filter(normalized_name=_normalized_name_value(cleaned_name))
        .exists()
    )


def _department_exists_in_production(
    production,
    cleaned_name,
    *,
    exclude_pk=None,
    exclude_custom_pk=None,
):
    norm_name = _normalized_name_value(cleaned_name)
    custom_qs = ProductionCustomDepartment.objects.filter(
        production=production,
        department_template__isnull=True,
    )
    if exclude_custom_pk is not None:
        custom_qs = custom_qs.exclude(pk=exclude_custom_pk)
    return (
        custom_qs.annotate(normalized_name=Lower(Trim("name")))
        .filter(normalized_name=norm_name)
        .exists()
    )


def _department_key_for(*, department_template_id=None, custom_department_id=None):
    if department_template_id is not None:
        return f"DT:{department_template_id}"
    if custom_department_id is not None:
        return f"CD:{custom_department_id}"
    return None


def serialize_custom_department_identity(custom_dept, budget_row=None):
    custom_desc = (custom_dept.description or "").strip()
    is_overall_active = (
        (custom_dept.is_active and budget_row.is_active)
        if budget_row is not None
        else custom_dept.is_active
    )
    return {
        "production_id": custom_dept.production_id,
        "department_key": f"CD:{custom_dept.id}",
        "source_type": "CUSTOM",
        "department_template_id": None,
        "custom_department_id": custom_dept.id,
        "department_budget_id": budget_row.id if budget_row else None,
        "name": custom_dept.name,
        "code": custom_dept.code,
        "description": custom_desc,
        "is_custom": True,
        "is_active": is_overall_active,
        "is_department_active": custom_dept.is_active,
        "is_allocation_active": budget_row.is_active if budget_row else False,
        "has_budget_allocation": budget_row is not None,
        "allocated_amount": budget_row.allocated_amount if budget_row else None,
        "sort_order": (
            budget_row.sort_order if budget_row else custom_dept.sort_order
        ),
        "created_at": custom_dept.created_at,
        "updated_at": custom_dept.updated_at,
    }


def is_department_identity_active(identity):
    """
    Single source of truth for whether a ProductionCustomDepartment identity
    (custom or production built-in link) is active.
    """
    if identity is None:
        return False
    if identity.department_template_id is not None:
        return bool(
            identity.is_active
            and identity.department_template is not None
            and identity.department_template.is_active
        )
    return bool(identity.is_active)


def serialize_builtin_department_identity(
    production,
    template,
    budget_row=None,
    *,
    builtin_description=None,
):
    template_desc = (template.description or "").strip()
    builtin_identity = (
        budget_row.custom_department
        if budget_row is not None and budget_row.custom_department_id is not None
        else ProductionCustomDepartment.objects.filter(
            production=production,
            department_template=template,
        ).first()
    )
    if builtin_description is None:
        builtin_description = (
            builtin_identity.description if builtin_identity is not None else ""
        )
    override_desc = (builtin_description or "").strip()
    is_dept_active = (
        template.is_active
        and (builtin_identity.is_active if builtin_identity is not None else True)
    )
    is_overall_active = (
        (is_dept_active and budget_row.is_active)
        if budget_row is not None
        else is_dept_active
    )
    return {
        "production_id": production.id,
        "department_key": f"DT:{template.id}",
        "source_type": "BUILTIN",
        "department_template_id": template.id,
        "custom_department_id": None,
        "department_budget_id": budget_row.id if budget_row else None,
        "name": template.name,
        "code": template.code,
        "description": override_desc or template_desc,
        "is_custom": False,
        "is_active": is_overall_active,
        "is_department_active": is_dept_active,
        "is_allocation_active": budget_row.is_active if budget_row else False,
        "has_budget_allocation": budget_row is not None,
        "allocated_amount": budget_row.allocated_amount if budget_row else None,
        "sort_order": (
            budget_row.sort_order if budget_row else template.sort_order
        ),
        "created_at": budget_row.created_at if budget_row else template.created_at,
        "updated_at": budget_row.updated_at if budget_row else None,
    }


def _ensure_zero_allocation_before_reactivation(dept):
    """
    Enforce across every reactivation path (POST selection, bulk PATCH, and
    Manage Departments restore) that inactive records with non-zero legacy
    allocations cannot be reactivated or silently reset.
    """
    if dept.allocated_amount != ZERO:
        raise _validation_error(
            "This department cannot be restored because its saved allocation "
            "is not zero.",
            code="RESTORE_REQUIRES_ZERO_ALLOCATION",
            field="allocated_amount",
        )


def _get_production_or_404(production_id, organization, lock=False):
    queryset = Production.objects.filter(
        pk=production_id,
        organization=organization,
    )

    if lock:
        queryset = queryset.select_for_update()

    production = queryset.first()

    if production is None:
        raise NotFound("Production not found.")

    return production


def _lock_writable_production(production_id, organization):
    """
    Lock the Production row for the duration of the atomic transaction and
    reject budget modifications on COMPLETED and ARCHIVED productions.
    """
    production = _get_production_or_404(
        production_id,
        organization,
        lock=True,
    )

    if production.status == Production.Status.ARCHIVED:
        raise _validation_error(
            "Archived productions are read-only. Restore the production before "
            "modifying its budget.",
            code="ARCHIVED_READ_ONLY",
        )

    if production.status == Production.Status.COMPLETED:
        raise _validation_error(
            "Completed productions are read-only and their budgets cannot be "
            "modified.",
            code="COMPLETED_READ_ONLY",
        )

    return production


def _get_production_department_or_404(production, department_id):
    dept = (
        DepartmentBudget.objects.select_for_update(of=("self",))
        .select_related("custom_department__department_template")
        .filter(pk=department_id, production=production)
        .first()
    )
    if dept is None:
        raise NotFound("Department not found in this production.")
    if dept.custom_department.production_id != production.id:
        raise _validation_error(
            "Department identity does not belong to this production.",
            code="CROSS_PRODUCTION_CUSTOM_DEPARTMENT",
            field="custom_department_id",
        )
    return dept


def _get_production_custom_department_or_404(production, custom_dept_id):
    custom_dept = (
        ProductionCustomDepartment.objects.select_for_update(of=("self",))
        .filter(
            pk=custom_dept_id,
            production=production,
            department_template__isnull=True,
        )
        .first()
    )
    if custom_dept is None:
        raise NotFound("Custom department not found in this production.")
    return custom_dept


def get_builtin_description_map(production):
    return {
        template_id: (desc or "").strip()
        for template_id, desc in ProductionCustomDepartment.objects.filter(
            production=production,
            department_template__isnull=False,
        ).values_list("department_template_id", "description")
        if (desc or "").strip()
    }


def _builtin_description_map(production):
    return get_builtin_description_map(production)


def resolve_department_description(dept, *, override_map=None):
    """
    Resolve a DepartmentBudget row's effective description via its
    ProductionCustomDepartment identity:
    - Custom departments (department_template is NULL): return
      ProductionCustomDepartment.description.
    - Built-in departments (department_template set): prefer the production-scoped
      ProductionCustomDepartment.description override when non-empty; otherwise
      fall back to DepartmentTemplate.description.
    """
    identity = dept.custom_department if dept.custom_department_id is not None else None
    if identity is None:
        return ""

    if identity.department_template_id is None:
        return (identity.description or "").strip()

    if override_map is not None:
        local_override = (
            override_map.get(identity.department_template_id) or ""
        ).strip()
    else:
        local_override = (identity.description or "").strip()

    if local_override:
        return local_override
    if identity.department_template is not None:
        return (identity.department_template.description or "").strip()
    return ""


def get_production_allocated_total(production_id):
    """
    Sum direct allocated_amount values across all active DepartmentBudget
    records belonging to a production.
    """
    total = DepartmentBudget.objects.filter(
        production_id=production_id,
        is_active=True,
    ).aggregate(
        total=Sum("allocated_amount", default=ZERO)
    )["total"]

    return total if total is not None else ZERO


def validate_production_total_budget_update(production, new_total_budget):
    """
    Shared guard called by ProductionSerializer.update() under select_for_update()
    when updating or clearing Production.total_budget.
    """
    active_allocated = get_production_allocated_total(production.pk)

    if new_total_budget is None:
        if active_allocated > ZERO:
            raise _validation_error(
                f"Cannot clear total budget while {active_allocated} is allocated "
                f"across departments.",
                code="ALLOCATED_EXCEEDS_TOTAL_BUDGET",
                field="total_budget",
            )
        return

    if new_total_budget < active_allocated:
        raise _validation_error(
            f"Total budget cannot be lower than already allocated department "
            f"budgets ({active_allocated}).",
            code="ALLOCATED_EXCEEDS_TOTAL_BUDGET",
            field="total_budget",
        )


def _ensure_within_production_budget(production, projected_total):
    if projected_total > ZERO and production.total_budget is None:
        raise _validation_error(
            NOT_CONFIGURED_MESSAGE,
            code="NOT_CONFIGURED",
            field="allocated_amount",
        )

    if (
        production.total_budget is not None
        and projected_total > production.total_budget
    ):
        excess = projected_total - production.total_budget

        raise _validation_error(
            f"Department allocations exceed the total production budget by "
            f"{excess}. Adjust allocations before saving.",
            code="BUDGET_EXCEEDED",
            field="allocated_amount",
        )


def _compute_allocation_status(production, total_allocated):
    if production.total_budget is None:
        return "NOT_CONFIGURED"

    if total_allocated == ZERO:
        return "NOT_ALLOCATED"

    if total_allocated < production.total_budget:
        return "UNDER_ALLOCATED"

    if total_allocated == production.total_budget:
        return "FULLY_ALLOCATED"

    return "OVER_ALLOCATED"


def _build_budget_summary(
    production,
    *,
    total_allocated=None,
    department_count=None,
    active_department_count=None,
    total_department_count=None,
):
    if total_allocated is None:
        total_allocated = get_production_allocated_total(production.pk)

    if department_count is None:
        department_count = (
            DepartmentBudget.objects.filter(
                production=production,
                is_active=True,
                custom_department__is_active=True,
            )
            .filter(
                Q(custom_department__department_template__isnull=True)
                | Q(custom_department__department_template__is_active=True)
            )
            .count()
        )

    if active_department_count is None:
        active_department_count = department_count

    if total_department_count is None:
        total_department_count = active_department_count

    unallocated = (
        production.total_budget - total_allocated
        if production.total_budget is not None
        else None
    )

    return {
        "production_id": production.id,
        "production_name": production.name,
        "production_code": production.code,
        "production_status": production.status,
        "total_budget": production.total_budget,
        "total_allocated": total_allocated,
        "unallocated": unallocated,
        "department_count": department_count,
        "active_department_count": active_department_count,
        "total_department_count": total_department_count,
        "allocation_status": _compute_allocation_status(
            production,
            total_allocated,
        ),
        "is_budget_configured": production.total_budget is not None,
        "is_read_only": production.status in READ_ONLY_PRODUCTION_STATUSES,
    }


def _next_department_sort_order(production):
    current_max = DepartmentBudget.objects.filter(production=production).aggregate(
        max_order=Max("sort_order")
    )["max_order"]

    custom_max = ProductionCustomDepartment.objects.filter(
        production=production
    ).aggregate(max_order=Max("sort_order"))["max_order"]

    template_max = DepartmentTemplate.objects.filter(is_active=True).aggregate(
        max_order=Max("sort_order")
    )["max_order"]

    baseline = max(current_max or 0, custom_max or 0, template_max or 0)

    return baseline + 10


def get_production_budget_overview(
    production_id,
    organization,
    *,
    search="",
    allocation_filter="all",
):
    """
    Return Budget dashboard payload for one production:
    - Financial summary (Total Budget, Total Allocated, Unallocated, department_count,
      active_department_count, total_department_count, status)
    - Combined department list (active DepartmentBudget allocations + unallocated active
      ProductionCustomDepartments + untouched active DepartmentTemplates)
    """
    production = _get_production_or_404(
        production_id,
        organization,
        lock=False,
    )

    all_dept_rows = list(
        DepartmentBudget.objects.filter(production=production)
        .select_related("custom_department__department_template")
        .order_by("sort_order", "id")
    )
    all_prod_identities = list(
        ProductionCustomDepartment.objects.filter(
            production=production
        ).order_by("sort_order", "name", "id")
    )
    builtin_desc_map = {
        ident.department_template_id: (ident.description or "").strip()
        for ident in all_prod_identities
        if ident.department_template_id is not None
        and (ident.description or "").strip()
    }

    deactivated_template_ids = {
        ident.department_template_id
        for ident in all_prod_identities
        if ident.department_template_id is not None and not ident.is_active
    }

    active_dept_rows = [row for row in all_dept_rows if row.is_active]

    # Exclude only identities that have an active DepartmentBudget row;
    # identities whose DepartmentBudget is inactive (is_active=False) remain
    # visible as unallocated identities while their underlying identity is active.
    touched_template_ids = {
        row.department_template_id
        for row in active_dept_rows
        if row.department_template_id is not None
    }
    touched_custom_ids = {
        row.custom_department_id
        for row in active_dept_rows
        if row.department_template_id is None
    }

    total_allocated = sum(
        (row.allocated_amount for row in active_dept_rows),
        ZERO,
    )
    active_identity_count = sum(
        1
        for row in active_dept_rows
        if is_department_identity_active(row.custom_department)
    )

    all_active_templates = list(
        DepartmentTemplate.objects.filter(is_active=True).order_by(
            "sort_order", "name"
        )
    )
    active_template_id_set = {tmpl.id for tmpl in all_active_templates}

    entries = []

    for row in active_dept_rows:
        identity = row.custom_department
        tmpl_id = identity.department_template_id
        is_custom = tmpl_id is None
        is_dept_active = is_department_identity_active(identity)
        if not is_dept_active and row.allocated_amount == ZERO:
            continue
        entries.append(
            {
                "department_budget_id": row.id,
                "department_key": _department_key_for(
                    department_template_id=tmpl_id,
                    custom_department_id=identity.id if is_custom else None,
                ),
                "source_type": "CUSTOM" if is_custom else "BUILTIN",
                "department_template_id": tmpl_id,
                "custom_department_id": identity.id if is_custom else None,
                "name": identity.effective_name,
                "code": identity.effective_code,
                "description": resolve_department_description(
                    row,
                    override_map=builtin_desc_map,
                ),
                "is_custom": is_custom,
                "is_selected": True,
                "is_active": row.is_active,
                "is_department_active": is_dept_active,
                "has_budget_allocation": True,
                "allocated_amount": row.allocated_amount,
                "sort_order": row.sort_order,
            }
        )

    untouched_custom_depts = [
        ident
        for ident in all_prod_identities
        if ident.department_template_id is None
        and ident.is_active
        and ident.id not in touched_custom_ids
    ]

    for custom_dept in untouched_custom_depts:
        entries.append(
            {
                "department_budget_id": None,
                "department_key": f"CD:{custom_dept.id}",
                "source_type": "CUSTOM",
                "department_template_id": None,
                "custom_department_id": custom_dept.id,
                "name": custom_dept.name,
                "code": custom_dept.code,
                "description": (custom_dept.description or "").strip(),
                "is_custom": True,
                "is_selected": False,
                "is_active": True,
                "is_department_active": True,
                "has_budget_allocation": False,
                "allocated_amount": None,
                "sort_order": custom_dept.sort_order,
            }
        )

    untouched_templates = [
        tmpl
        for tmpl in all_active_templates
        if tmpl.id not in (touched_template_ids | deactivated_template_ids)
    ]

    for tmpl in untouched_templates:
        entries.append(
            {
                "department_budget_id": None,
                "department_key": f"DT:{tmpl.id}",
                "source_type": "BUILTIN",
                "department_template_id": tmpl.id,
                "custom_department_id": None,
                "name": tmpl.name,
                "code": tmpl.code,
                "description": (
                    builtin_desc_map.get(tmpl.id)
                    or (tmpl.description or "").strip()
                ),
                "is_custom": False,
                "is_selected": False,
                "is_active": True,
                "is_department_active": True,
                "has_budget_allocation": False,
                "allocated_amount": None,
                "sort_order": tmpl.sort_order,
            }
        )

    entries.sort(key=lambda item: (item["sort_order"], item["name"].lower()))

    active_department_count = sum(
        1 for item in entries if item["is_department_active"]
    )
    inactive_custom_count = sum(
        1
        for ident in all_prod_identities
        if ident.department_template_id is None and not ident.is_active
    )
    deactivated_active_template_count = len(
        deactivated_template_ids & active_template_id_set
    )
    inactive_global_template_ids = (
        {
            row.department_template_id
            for row in all_dept_rows
            if row.department_template_id is not None
        }
        | set(builtin_desc_map.keys())
        | deactivated_template_ids
    ) - active_template_id_set
    total_department_count = (
        active_department_count
        + inactive_custom_count
        + deactivated_active_template_count
        + len(inactive_global_template_ids)
    )

    summary = _build_budget_summary(
        production,
        total_allocated=total_allocated,
        department_count=active_identity_count,
        active_department_count=active_department_count,
        total_department_count=total_department_count,
    )

    normalized_search = (search or "").strip().lower()

    if normalized_search:
        entries = [
            item
            for item in entries
            if normalized_search in item["name"].lower()
            or normalized_search in item["code"].lower()
        ]

    normalized_filter = (allocation_filter or "all").strip().lower()

    if normalized_filter == "allocated":
        entries = [
            item
            for item in entries
            if item["allocated_amount"] is not None
            and item["allocated_amount"] > ZERO
        ]
    elif normalized_filter in ("not_allocated", "unallocated"):
        entries = [
            item
            for item in entries
            if item["allocated_amount"] is None
            or item["allocated_amount"] == ZERO
        ]

    return {
        "summary": summary,
        "departments": entries,
    }


def _serialize_manage_department_row(row, *, override_map=None):
    identity = row.custom_department
    tmpl_id = identity.department_template_id
    is_custom = tmpl_id is None
    is_dept_active = is_department_identity_active(identity)
    overall_active = row.is_active and is_dept_active
    return {
        "id": row.id,
        "department_budget_id": row.id,
        "department_key": _department_key_for(
            department_template_id=tmpl_id,
            custom_department_id=identity.id if is_custom else None,
        ),
        "source_type": "CUSTOM" if is_custom else "BUILTIN",
        "production_id": row.production_id,
        "department_template_id": tmpl_id,
        "custom_department_id": identity.id if is_custom else None,
        "name": identity.effective_name,
        "code": identity.effective_code,
        "description": resolve_department_description(
            row,
            override_map=override_map,
        ),
        "is_custom": is_custom,
        "has_budget_allocation": True,
        "allocated_amount": row.allocated_amount,
        "is_active": overall_active,
        "is_department_active": is_dept_active,
        "is_allocation_active": row.is_active,
        "status": "ACTIVE" if overall_active else "INACTIVE",
        "sort_order": row.sort_order,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_production_department_budgets(production_id, organization):
    """
    Return the combined Manage Departments list for one production:
    1. ACTIVE production departments (allocated DepartmentBudgets + active unallocated custom depts).
    2. NOT_ADDED active global DepartmentTemplate records as virtual items.
    3. INACTIVE custom departments, soft-deleted DepartmentBudget records, or globally
       inactive built-ins with a production override.

    Strictly read-only: creates zero database records.
    """
    production = _get_production_or_404(
        production_id,
        organization,
        lock=False,
    )

    all_dept_rows = list(
        DepartmentBudget.objects.filter(production=production)
        .select_related("custom_department__department_template")
        .order_by("sort_order", "id")
    )
    all_prod_identities = list(
        ProductionCustomDepartment.objects.filter(
            production=production
        ).order_by("sort_order", "name", "id")
    )
    builtin_desc_map = {
        ident.department_template_id: (ident.description or "").strip()
        for ident in all_prod_identities
        if ident.department_template_id is not None
        and (ident.description or "").strip()
    }
    budget_by_custom_id = {
        row.custom_department_id: row
        for row in all_dept_rows
        if row.department_template_id is None
    }

    deactivated_template_ids = {
        ident.department_template_id
        for ident in all_prod_identities
        if ident.department_template_id is not None and not ident.is_active
    }

    represented_template_ids = {
        row.department_template_id
        for row in all_dept_rows
        if row.department_template_id is not None
    }

    untouched_templates = list(
        DepartmentTemplate.objects.filter(is_active=True)
        .exclude(id__in=(represented_template_ids | deactivated_template_ids))
        .order_by("sort_order", "name")
    )

    inactive_override_templates = list(
        DepartmentTemplate.objects.filter(
            Q(is_active=False, id__in=builtin_desc_map.keys())
            | Q(is_active=True, id__in=deactivated_template_ids)
        )
        .exclude(id__in=represented_template_ids)
        .order_by("sort_order", "name")
    )

    unallocated_customs = [
        ident
        for ident in all_prod_identities
        if ident.department_template_id is None
        and ident.id not in budget_by_custom_id
    ]

    active_entries = []
    inactive_entries = []

    for row in all_dept_rows:
        item = _serialize_manage_department_row(
            row,
            override_map=builtin_desc_map,
        )
        if item["status"] == "ACTIVE":
            active_entries.append(item)
        else:
            inactive_entries.append(item)

    for tmpl in inactive_override_templates:
        inactive_entries.append(
            {
                "id": None,
                "department_budget_id": None,
                "department_key": f"DT:{tmpl.id}",
                "source_type": "BUILTIN",
                "production_id": production.id,
                "department_template_id": tmpl.id,
                "custom_department_id": None,
                "name": tmpl.name,
                "code": tmpl.code,
                "description": (
                    builtin_desc_map.get(tmpl.id)
                    or (tmpl.description or "").strip()
                ),
                "is_custom": False,
                "has_budget_allocation": False,
                "allocated_amount": None,
                "is_active": False,
                "is_department_active": False,
                "is_allocation_active": False,
                "status": "INACTIVE",
                "sort_order": tmpl.sort_order,
                "created_at": None,
                "updated_at": None,
            }
        )

    for custom_dept in unallocated_customs:
        item = {
            "id": None,
            "department_budget_id": None,
            "department_key": f"CD:{custom_dept.id}",
            "source_type": "CUSTOM",
            "production_id": production.id,
            "department_template_id": None,
            "custom_department_id": custom_dept.id,
            "name": custom_dept.name,
            "code": custom_dept.code,
            "description": (custom_dept.description or "").strip(),
            "is_custom": True,
            "has_budget_allocation": False,
            "allocated_amount": None,
            "is_active": custom_dept.is_active,
            "is_department_active": custom_dept.is_active,
            "is_allocation_active": False,
            "status": "ACTIVE" if custom_dept.is_active else "INACTIVE",
            "sort_order": custom_dept.sort_order,
            "created_at": custom_dept.created_at,
            "updated_at": custom_dept.updated_at,
        }
        if custom_dept.is_active:
            active_entries.append(item)
        else:
            inactive_entries.append(item)

    active_entries.sort(
        key=lambda item: (item["sort_order"], item["name"].lower())
    )

    not_added_entries = [
        {
            "id": None,
            "department_budget_id": None,
            "department_key": f"DT:{tmpl.id}",
            "source_type": "BUILTIN",
            "production_id": production.id,
            "department_template_id": tmpl.id,
            "custom_department_id": None,
            "name": tmpl.name,
            "code": tmpl.code,
            "description": (
                builtin_desc_map.get(tmpl.id)
                or (tmpl.description or "").strip()
            ),
            "is_custom": False,
            "has_budget_allocation": False,
            "allocated_amount": None,
            "is_active": False,
            "is_department_active": True,
            "is_allocation_active": False,
            "status": "NOT_ADDED",
            "sort_order": tmpl.sort_order,
            "created_at": None,
            "updated_at": None,
        }
        for tmpl in untouched_templates
    ]
    not_added_entries.sort(
        key=lambda item: (item["sort_order"], item["name"].lower())
    )

    inactive_entries.sort(
        key=lambda item: (item["sort_order"], item["name"].lower())
    )

    return active_entries + not_added_entries + inactive_entries


# ============================================================
# DEPARTMENT BUDGET MUTATIONS (ALL LOCK PRODUCTION FIRST)
# ============================================================

def _validate_custom_department_name(
    production,
    cleaned_name,
    *,
    exclude_custom_pk=None,
    for_restore=False,
):
    if not cleaned_name:
        raise _validation_error(
            "Department name is required.",
            code="NAME_REQUIRED",
            field="name",
        )

    if _template_exists_with_name(cleaned_name):
        message = (
            f'Cannot restore "{cleaned_name}" because a built-in department '
            f"template with this name already exists."
            if for_restore
            else (
                f'"{cleaned_name}" matches a built-in department template. '
                f"Select it from the predefined departments instead."
            )
        )
        raise _validation_error(
            message,
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    if _department_exists_in_production(
        production,
        cleaned_name,
        exclude_custom_pk=exclude_custom_pk,
    ):
        message = (
            f'Cannot restore "{cleaned_name}" because a department with '
            f"this name already exists in this production."
            if for_restore
            else (
                f'A department named "{cleaned_name}" already exists in '
                f"this production."
            )
        )
        raise _validation_error(
            message,
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )


def list_production_custom_departments(
    production_id,
    organization,
    *,
    include_inactive=False,
):
    """
    List production-scoped custom departments alongside optional DepartmentBudget
    allocation metadata without creating any database records.
    """
    production = _get_production_or_404(
        production_id,
        organization,
        lock=False,
    )
    qs = ProductionCustomDepartment.objects.filter(
        production=production,
        department_template__isnull=True,
    )
    if not include_inactive:
        qs = qs.filter(is_active=True)

    custom_depts = list(qs.order_by("sort_order", "name"))
    budgets_by_custom_id = {
        row.custom_department_id: row
        for row in DepartmentBudget.objects.filter(
            production=production,
            custom_department__department_template__isnull=True,
        )
    }

    return [
        serialize_custom_department_identity(
            cd,
            budgets_by_custom_id.get(cd.id),
        )
        for cd in custom_depts
    ]

@transaction.atomic
def create_production_custom_department(
    production_id,
    organization,
    *,
    name,
    code="",
    description="",
    initial_amount=ZERO,
    sort_order=None,
):
    """
    Shared creation service used by both Budget and Schedule modules.
    Creates a ProductionCustomDepartment identity and, ONLY when initial_amount > 0,
    atomically creates its DepartmentBudget allocation under the Production row lock
    after validating against remaining production budget.
    """
    production = _lock_writable_production(production_id, organization)
    cleaned_name = (name or "").strip()
    cleaned_code = (code or "").strip().upper()
    cleaned_description = (description or "").strip()
    parsed_initial_amount = _to_non_negative_decimal(
        initial_amount,
        field_name="initial_amount",
    )

    if len(cleaned_description) > MAX_DESCRIPTION_LENGTH:
        raise _validation_error(
            f"Department description cannot exceed {MAX_DESCRIPTION_LENGTH} characters.",
            code="DESCRIPTION_TOO_LARGE",
            field="description",
        )

    if len(cleaned_code) > 100:
        raise _validation_error(
            "Department code cannot exceed 100 characters.",
            code="CODE_TOO_LONG",
            field="code",
        )

    _validate_custom_department_name(production, cleaned_name)

    if cleaned_code:
        duplicate_code_exists = (
            ProductionCustomDepartment.objects.filter(
                production=production,
                department_template__isnull=True,
            )
            .annotate(normalized_code=Lower("code"))
            .filter(normalized_code=cleaned_code.lower())
            .exists()
        )
        if duplicate_code_exists:
            raise _validation_error(
                f'A custom department with code "{cleaned_code}" already exists in this production.',
                code="DUPLICATE_DEPARTMENT_CODE",
                field="code",
            )

    if parsed_initial_amount > ZERO:
        projected_total = (
            get_production_allocated_total(production.pk)
            + parsed_initial_amount
        )
        try:
            _ensure_within_production_budget(production, projected_total)
        except ValidationError as exc:
            detail = exc.detail
            if isinstance(detail, dict) and "allocated_amount" in detail:
                detail = {"initial_amount": detail["allocated_amount"]}
            raise ValidationError(
                detail,
                code=getattr(exc, "default_code", None),
            )

    resolved_sort = (
        sort_order
        if sort_order is not None
        else _next_department_sort_order(production)
    )

    def _create_custom():
        obj = ProductionCustomDepartment(
            production=production,
            name=cleaned_name,
            code=cleaned_code,
            description=cleaned_description,
            is_active=True,
            sort_order=resolved_sort,
        )
        obj.save()
        return obj

    custom_dept = _save_with_code_retry(
        _create_custom,
        constraint_name="unique_prod_custom_dept_code_ci",
        duplicate_name_message=(
            f'A department named "{cleaned_name}" already exists in '
            f"this production."
        ),
    )

    budget_row = None
    if parsed_initial_amount > ZERO:
        budget_row = DepartmentBudget.objects.create(
            production=production,
            custom_department=custom_dept,
            allocated_amount=parsed_initial_amount,
            is_active=True,
            sort_order=custom_dept.sort_order,
        )

    return serialize_custom_department_identity(custom_dept, budget_row)


@transaction.atomic
def update_production_custom_department(
    production_id,
    custom_dept_id,
    organization,
    *,
    name=None,
    description=None,
    sort_order=None,
):
    """
    Update metadata on an existing ProductionCustomDepartment without creating
    a DepartmentBudget or modifying any existing allocated_amount.
    """
    production = _lock_writable_production(production_id, organization)
    custom_dept = _get_production_custom_department_or_404(
        production,
        custom_dept_id,
    )

    update_fields = ["updated_at"]

    if name is not None:
        cleaned_name = (name or "").strip()
        if cleaned_name != custom_dept.name:
            _validate_custom_department_name(
                production,
                cleaned_name,
                exclude_custom_pk=custom_dept.id,
            )
            custom_dept.name = cleaned_name
            update_fields.append("name")

    if description is not None:
        cleaned_description = (description or "").strip()
        if len(cleaned_description) > MAX_DESCRIPTION_LENGTH:
            raise _validation_error(
                f"Department description cannot exceed {MAX_DESCRIPTION_LENGTH} characters.",
                code="DESCRIPTION_TOO_LARGE",
                field="description",
            )
        custom_dept.description = cleaned_description
        update_fields.append("description")

    if sort_order is not None:
        custom_dept.sort_order = sort_order
        update_fields.append("sort_order")

    if len(update_fields) > 1:
        custom_dept.save(update_fields=update_fields)

    linked_budget = DepartmentBudget.objects.filter(
        production=production,
        custom_department=custom_dept,
    ).first()
    if (
        linked_budget is not None
        and "sort_order" in update_fields
        and linked_budget.sort_order != custom_dept.sort_order
    ):
        linked_budget.sort_order = custom_dept.sort_order
        linked_budget.save(update_fields=["sort_order", "updated_at"])

    custom_dept.refresh_from_db()
    return serialize_custom_department_identity(custom_dept, linked_budget)


@transaction.atomic
def deactivate_production_custom_department(
    production_id,
    custom_dept_id,
    organization,
):
    """
    Soft-deactivate a ProductionCustomDepartment (is_active=False).
    Never deletes historical records and never modifies DepartmentBudget
    allocated_amount or DepartmentBudget.is_active.
    """
    production = _lock_writable_production(production_id, organization)
    custom_dept = _get_production_custom_department_or_404(
        production,
        custom_dept_id,
    )

    if not custom_dept.is_active:
        raise _validation_error(
            f'"{custom_dept.name}" is already inactive in this production.',
            code="CUSTOM_DEPARTMENT_ALREADY_INACTIVE",
        )

    linked_budget = DepartmentBudget.objects.filter(
        production=production,
        custom_department=custom_dept,
    ).first()
    if linked_budget is not None and linked_budget.allocated_amount > ZERO:
        raise _validation_error(
            f'Cannot delete "{custom_dept.name}" while it has a saved allocation of '
            f"₹{linked_budget.allocated_amount}. Set its allocation to ₹0 and save changes first.",
            code="NON_ZERO_ALLOCATION",
            field="allocated_amount",
        )

    custom_dept.is_active = False
    custom_dept.save(update_fields=["is_active", "updated_at"])

    return serialize_custom_department_identity(custom_dept, linked_budget)


@transaction.atomic
def restore_production_custom_department(
    production_id,
    custom_dept_id,
    organization,
):
    """
    Explicitly restore an inactive ProductionCustomDepartment (is_active=True).
    Never creates a DepartmentBudget, never changes allocated_amount, and
    never silently reactivates an inactive DepartmentBudget.
    """
    production = _lock_writable_production(production_id, organization)
    custom_dept = _get_production_custom_department_or_404(
        production,
        custom_dept_id,
    )

    if custom_dept.is_active:
        raise _validation_error(
            f'"{custom_dept.name}" is already active in this production.',
            code="CUSTOM_DEPARTMENT_ALREADY_ACTIVE",
        )

    _validate_custom_department_name(
        production,
        custom_dept.name,
        exclude_custom_pk=custom_dept.id,
        for_restore=True,
    )

    custom_dept.is_active = True
    custom_dept.save(update_fields=["is_active", "updated_at"])

    linked_budget = DepartmentBudget.objects.filter(
        production=production,
        custom_department=custom_dept,
    ).first()
    return serialize_custom_department_identity(custom_dept, linked_budget)


def _reactivate_department_instance(
    production,
    dept,
    *,
    new_amount=None,
):
    is_custom = dept.department_template_id is None
    if is_custom and not dept.custom_department.is_active:
        raise _validation_error(
            f'"{dept.custom_department.name}" is inactive. Restore the custom '
            f"department before restoring or modifying its budget allocation.",
            code="INACTIVE_CUSTOM_DEPARTMENT",
            field="custom_department_id",
        )

    _ensure_zero_allocation_before_reactivation(dept)

    if (
        DepartmentBudget.objects.filter(
            production=production,
            is_active=True,
            custom_department_id=dept.custom_department_id,
        )
        .exclude(pk=dept.pk)
        .exists()
    ):
        raise _validation_error(
            (
                "This custom department allocation is already active in this production."
                if is_custom
                else "This built-in department is already active in this production."
            ),
            code="DUPLICATE_DEPARTMENT",
        )

    if is_custom and _template_exists_with_name(dept.name):
        raise _validation_error(
            f'Cannot restore "{dept.name}" because a built-in department '
            f"template with this name already exists.",
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    if is_custom and _department_exists_in_production(
        production,
        dept.name,
        exclude_custom_pk=dept.custom_department_id,
    ):
        raise _validation_error(
            f'Cannot re-enable "{dept.name}" because a department with '
            f"the same name already exists in this production.",
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    target_amount = (
        _to_non_negative_decimal(new_amount)
        if new_amount is not None
        else dept.allocated_amount
    )

    if target_amount > ZERO:
        projected_total = (
            get_production_allocated_total(production.pk) + target_amount
        )
        _ensure_within_production_budget(production, projected_total)

    dept.allocated_amount = target_amount
    dept.is_active = True
    dept.save(update_fields=["allocated_amount", "is_active", "updated_at"])

    return DepartmentBudget.objects.select_related(
        "custom_department__department_template"
    ).get(pk=dept.pk)


@transaction.atomic
def add_or_create_department_budget(
    production_id,
    organization,
    *,
    department_template_id=None,
    custom_department_id=None,
    name="",
    description="",
    sort_order=None,
    reuse_existing_active=False,
    return_created=False,
):
    """
    Identity-first department selection / creation:
    - department_template_id: validates active template and returns its
      identity + optional existing DepartmentBudget without creating one.
    - custom_department_id: validates active ProductionCustomDepartment in the
      same production and returns its identity + optional allocation without
      creating DepartmentBudget or auto-reactivating inactive records.
    - name: delegates to create_production_custom_department (no DepartmentBudget).
    """
    cleaned_description = (description or "").strip()

    if department_template_id is not None:
        production = _lock_writable_production(production_id, organization)
        if cleaned_description:
            raise _validation_error(
                "Description can only be provided for custom departments.",
                code="BUILTIN_DESCRIPTION_FORBIDDEN",
                field="description",
            )

        template = DepartmentTemplate.objects.filter(
            pk=department_template_id,
            is_active=True,
        ).first()
        if template is None:
            raise _validation_error(
                "Selected department template was not found or is inactive.",
                code="TEMPLATE_NOT_FOUND",
                field="department_template_id",
            )

        existing = (
            DepartmentBudget.objects.filter(
                production=production,
                custom_department__department_template=template,
            )
            .select_related("custom_department__department_template")
            .first()
        )
        payload = serialize_builtin_department_identity(
            production,
            template,
            existing,
            builtin_description=(
                existing.custom_department.description
                if existing is not None
                else None
            ),
        )
        return (payload, False) if return_created else payload

    if custom_department_id is not None:
        production = _lock_writable_production(production_id, organization)
        if cleaned_description:
            raise _validation_error(
                "Description cannot be provided when selecting an existing custom department.",
                code="INVALID_SELECTION_PAYLOAD",
                field="description",
            )

        custom_dept = ProductionCustomDepartment.objects.filter(
            pk=custom_department_id,
            production=production,
            department_template__isnull=True,
        ).first()
        if custom_dept is None:
            raise _validation_error(
                "Custom department was not found in this production.",
                code="CUSTOM_DEPARTMENT_NOT_FOUND",
                field="custom_department_id",
            )

        if not custom_dept.is_active:
            raise _validation_error(
                f'"{custom_dept.name}" is inactive. Restore the custom '
                f"department explicitly before selecting it.",
                code="INACTIVE_CUSTOM_DEPARTMENT",
                field="custom_department_id",
            )

        existing = (
            DepartmentBudget.objects.filter(
                production=production,
                custom_department=custom_dept,
            )
            .select_related("custom_department")
            .first()
        )
        payload = serialize_custom_department_identity(custom_dept, existing)
        return (payload, False) if return_created else payload

    payload = create_production_custom_department(
        production_id,
        organization,
        name=name,
        description=cleaned_description,
        sort_order=sort_order,
    )
    return (payload, True) if return_created else payload


@transaction.atomic
def deactivate_builtin_department(
    production_id,
    template_id,
    organization,
):
    """
    Soft-deactivate a built-in DepartmentTemplate for one production
    (ProductionCustomDepartment.is_active=False) when its saved allocation is
    ₹0 or unallocated. Never modifies global DepartmentTemplate or historical
    DepartmentBudget records.
    """
    production = _lock_writable_production(production_id, organization)
    template = DepartmentTemplate.objects.filter(pk=template_id).first()
    if template is None:
        raise NotFound("Built-in department template not found.")
    if not template.is_active:
        raise _validation_error(
            f'"{template.name}" is globally inactive in the department library.',
            code="TEMPLATE_INACTIVE",
        )

    identity = (
        ProductionCustomDepartment.objects.select_for_update()
        .filter(
            production=production,
            department_template=template,
        )
        .first()
    )
    linked_budget = (
        DepartmentBudget.objects.select_for_update(of=("self",))
        .filter(
            production=production,
            custom_department__department_template=template,
        )
        .select_related("custom_department__department_template")
        .first()
    )

    if identity is not None and not identity.is_active:
        raise _validation_error(
            f'"{template.name}" is already inactive in this production.',
            code="BUILTIN_DEPARTMENT_ALREADY_INACTIVE",
        )

    if linked_budget is not None and linked_budget.allocated_amount > ZERO:
        raise _validation_error(
            f'Cannot delete "{template.name}" while it has a saved allocation of '
            f"₹{linked_budget.allocated_amount}. Set its allocation to ₹0 and save changes first.",
            code="NON_ZERO_ALLOCATION",
            field="allocated_amount",
        )

    if identity is None:
        identity = ProductionCustomDepartment.objects.create(
            production=production,
            department_template=template,
            name="",
            code="",
            description="",
            is_active=False,
            sort_order=template.sort_order,
        )
    else:
        identity.is_active = False
        identity.save(update_fields=["is_active", "updated_at"])

    if linked_budget is not None:
        linked_budget.custom_department = identity

    return serialize_builtin_department_identity(
        production,
        template,
        linked_budget,
    )


@transaction.atomic
def restore_builtin_department(
    production_id,
    template_id,
    organization,
):
    """
    Restore an inactive built-in department for one production without
    creating a new DepartmentBudget or modifying historical allocations.
    """
    production = _lock_writable_production(production_id, organization)
    template = DepartmentTemplate.objects.filter(pk=template_id).first()
    if template is None:
        raise NotFound("Built-in department template not found.")
    if not template.is_active:
        raise _validation_error(
            f'"{template.name}" is globally inactive and cannot be restored.',
            code="TEMPLATE_INACTIVE",
        )

    identity = (
        ProductionCustomDepartment.objects.select_for_update()
        .filter(
            production=production,
            department_template=template,
        )
        .first()
    )
    linked_budget = (
        DepartmentBudget.objects.select_for_update(of=("self",))
        .filter(
            production=production,
            custom_department__department_template=template,
        )
        .select_related("custom_department__department_template")
        .first()
    )

    if identity is not None and not identity.is_active:
        identity.is_active = True
        identity.save(update_fields=["is_active", "updated_at"])
        if linked_budget is not None:
            linked_budget.custom_department = identity
    elif linked_budget is not None and not linked_budget.is_active:
        linked_budget = _reactivate_department_instance(
            production,
            linked_budget,
        )
    else:
        raise _validation_error(
            f'"{template.name}" is already active in this production.',
            code="BUILTIN_DEPARTMENT_ALREADY_ACTIVE",
        )

    return serialize_builtin_department_identity(
        production,
        template,
        linked_budget,
    )


@transaction.atomic
def update_builtin_department_description(
    production_id,
    template_id,
    organization,
    *,
    description="",
):
    """
    Create, update, or clear a production-scoped description override in
    ProductionCustomDepartment for a built-in DepartmentTemplate without creating
    or modifying DepartmentBudget, altering status/allocated_amount, or mutating
    the global template.
    Works for active, inactive, allocated, and unallocated built-in departments.
    """
    production = _lock_writable_production(production_id, organization)
    template = DepartmentTemplate.objects.filter(pk=template_id).first()
    if template is None:
        raise NotFound("Built-in department template not found.")

    cleaned_description = (description or "").strip()
    if len(cleaned_description) > MAX_DESCRIPTION_LENGTH:
        raise _validation_error(
            f"Department description cannot exceed {MAX_DESCRIPTION_LENGTH} characters.",
            code="DESCRIPTION_TOO_LARGE",
            field="description",
        )

    builtin_identity = (
        ProductionCustomDepartment.objects.select_for_update()
        .filter(
            production=production,
            department_template=template,
        )
        .first()
    )
    existing_budget = (
        DepartmentBudget.objects.filter(
            production=production,
            custom_department__department_template=template,
        )
        .select_related("custom_department__department_template")
        .first()
    )

    if cleaned_description:
        if builtin_identity is None:
            ProductionCustomDepartment.objects.create(
                production=production,
                department_template=template,
                name="",
                code="",
                description=cleaned_description,
                is_active=True,
                sort_order=template.sort_order,
            )
        elif builtin_identity.description != cleaned_description:
            builtin_identity.description = cleaned_description
            builtin_identity.save(update_fields=["description", "updated_at"])
    elif builtin_identity is not None and builtin_identity.description != "":
        builtin_identity.description = ""
        builtin_identity.save(update_fields=["description", "updated_at"])

    return serialize_builtin_department_identity(
        production,
        template,
        existing_budget,
        builtin_description=cleaned_description,
    )


@transaction.atomic
def update_department_budget_description(
    production_id,
    department_id,
    organization,
    *,
    description="",
):
    """
    Update only the production-specific description in ProductionCustomDepartment
    for the identity linked to a DepartmentBudget record, without altering
    allocated_amount, is_active, global templates, or other productions.
    """
    production = _lock_writable_production(production_id, organization)
    dept = _get_production_department_or_404(production, department_id)

    cleaned_description = (description or "").strip()
    if len(cleaned_description) > MAX_DESCRIPTION_LENGTH:
        raise _validation_error(
            f"Department description cannot exceed {MAX_DESCRIPTION_LENGTH} characters.",
            code="DESCRIPTION_TOO_LARGE",
            field="description",
        )

    identity = dept.custom_department
    if identity.description != cleaned_description:
        identity.description = cleaned_description
        identity.save(update_fields=["description", "updated_at"])

    return DepartmentBudget.objects.select_related(
        "custom_department__department_template"
    ).get(pk=dept.pk)


@transaction.atomic
def soft_delete_department_budget(
    production_id,
    department_id,
    organization,
):
    """
    Deactivate one production-specific DepartmentBudget record (is_active=False)
    only when its saved allocated_amount is strictly 0.00. Never deletes
    physically and never modifies global templates or custom department identity.
    """
    production = _lock_writable_production(production_id, organization)
    dept = _get_production_department_or_404(production, department_id)

    if not dept.is_active:
        raise _validation_error(
            f'"{dept.name}" is already deleted from this production.',
            code="DEPARTMENT_ALREADY_INACTIVE",
        )

    if dept.allocated_amount != ZERO:
        raise _validation_error(
            f'Cannot delete "{dept.name}" while it has a saved allocation of '
            f"₹{dept.allocated_amount}. Set its allocation to ₹0 and save changes first.",
            code="NON_ZERO_ALLOCATION",
            field="allocated_amount",
        )

    dept.is_active = False
    dept.save(update_fields=["is_active", "updated_at"])

    return DepartmentBudget.objects.select_related(
        "custom_department__department_template"
    ).get(pk=dept.pk)


@transaction.atomic
def restore_department_budget(
    production_id,
    department_id,
    organization,
):
    """
    Reactivate an inactive production-specific DepartmentBudget record, reusing
    the existing row and verifying its saved allocation is zero (and its linked
    custom department is active, if custom).
    """
    production = _lock_writable_production(production_id, organization)
    dept = _get_production_department_or_404(production, department_id)

    if dept.is_active:
        raise _validation_error(
            f'"{dept.name}" is already active in this production.',
            code="DEPARTMENT_ALREADY_ACTIVE",
        )

    return _reactivate_department_instance(
        production,
        dept,
        new_amount=None,
    )


@transaction.atomic
def bulk_update_production_budgets(
    production_id,
    organization,
    *,
    departments,
):
    """
    Atomically save department allocation changes for one production under a
    row-level lock on Production.

    Supports:
    - Existing active DepartmentBudget records by `id`
    - Built-in templates by `department_template_id`
    - Production custom departments by `custom_department_id`

    Zero-allocation & inactive-custom rules:
    - New DepartmentBudget creations (and inactive allocation restores) require
      strictly positive allocated_amount (> 0.00); 0.00 is rejected with
      ZERO_ALLOCATION_NOT_ALLOWED.
    - Existing active allocations may still be set to 0.00 when the underlying
      department identity is active.
    - Inactive ProductionCustomDepartment rows reject ALL allocation edits
      (new, increase, reduction, zeroing) without auto-reactivating.
    """
    production = _lock_writable_production(production_id, organization)

    all_depts = list(
        DepartmentBudget.objects.filter(production=production).select_related(
            "custom_department__department_template",
        )
    )
    all_prod_identities = list(
        ProductionCustomDepartment.objects.filter(production=production)
    )
    all_custom_depts = {
        ident.id: ident
        for ident in all_prod_identities
        if ident.department_template_id is None
    }
    builtin_identities_by_template_id = {
        ident.department_template_id: ident
        for ident in all_prod_identities
        if ident.department_template_id is not None
    }

    active_by_id = {
        dept.id: dept
        for dept in all_depts
        if dept.is_active
    }

    by_template_id = {
        dept.department_template_id: dept
        for dept in all_depts
        if dept.department_template_id is not None
    }

    by_custom_id = {
        dept.custom_department_id: dept
        for dept in all_depts
        if dept.department_template_id is None
    }

    all_name_map = {
        _normalized_name_value(dept.name): dept.id
        for dept in all_depts
    }

    updates_by_id = {}
    reactivations = {}
    new_builtin_entries = []
    new_custom_entries = []
    seen_department_ids = set()
    seen_template_ids = set()
    seen_custom_ids = set()

    for entry in departments:
        dept_id = entry.get("id")
        tmpl_id = entry.get("department_template_id")
        custom_id = entry.get("custom_department_id")

        provided_keys = sum(
            val is not None for val in (dept_id, tmpl_id, custom_id)
        )
        if provided_keys != 1:
            raise _validation_error(
                "Provide exactly one of id, department_template_id, or custom_department_id per item.",
                code="INVALID_DEPARTMENT_ITEM",
            )

        if "allocated_amount" not in entry:
            raise _validation_error(
                "allocated_amount is required for each department entry.",
                code="AMOUNT_REQUIRED",
                field="allocated_amount",
            )

        parsed_amount = _to_non_negative_decimal(entry["allocated_amount"])

        if dept_id is not None:
            dept = active_by_id.get(dept_id)

            if dept is None:
                raise _validation_error(
                    f"Department #{dept_id} does not belong to this production "
                    f"or is inactive.",
                    code="DEPARTMENT_NOT_FOUND",
                )

            if dept.custom_department.production_id != production.id:
                raise _validation_error(
                    "Department identity does not belong to this production.",
                    code="CROSS_PRODUCTION_CUSTOM_DEPARTMENT",
                    field="custom_department_id",
                )

            if not dept.custom_department.is_active:
                is_custom_row = dept.department_template_id is None
                raise _validation_error(
                    f'"{dept.name}" is inactive. Restore the department before modifying its budget allocation.',
                    code=(
                        "INACTIVE_CUSTOM_DEPARTMENT"
                        if is_custom_row
                        else "INACTIVE_DEPARTMENT"
                    ),
                    field=(
                        "custom_department_id"
                        if is_custom_row
                        else "department_template_id"
                    ),
                )

            if dept_id in seen_department_ids:
                raise _validation_error(
                    f'Department "{dept.name}" appears multiple times in save payload.',
                    code="DUPLICATE_DEPARTMENT",
                )

            seen_department_ids.add(dept_id)

            if dept.department_template_id is not None:
                if dept.department_template_id in seen_template_ids:
                    raise _validation_error(
                        f'Department "{dept.name}" appears multiple times in save payload.',
                        code="DUPLICATE_DEPARTMENT",
                    )
                seen_template_ids.add(dept.department_template_id)

            if dept.department_template_id is None:
                if dept.custom_department_id in seen_custom_ids:
                    raise _validation_error(
                        f'Department "{dept.name}" appears multiple times in save payload.',
                        code="DUPLICATE_DEPARTMENT",
                    )
                seen_custom_ids.add(dept.custom_department_id)

            updates_by_id[dept_id] = parsed_amount
            continue

        if custom_id is not None:
            if custom_id in seen_custom_ids:
                raise _validation_error(
                    f"Duplicate custom_department_id {custom_id} in save payload.",
                    code="DUPLICATE_DEPARTMENT",
                )
            seen_custom_ids.add(custom_id)

            custom_dept = all_custom_depts.get(custom_id)
            if custom_dept is None:
                raise _validation_error(
                    f"Custom department #{custom_id} was not found in this production.",
                    code="CUSTOM_DEPARTMENT_NOT_FOUND",
                    field="custom_department_id",
                )

            if not custom_dept.is_active:
                raise _validation_error(
                    f'"{custom_dept.name}" is inactive. Restore the custom '
                    f"department before allocating or changing its budget.",
                    code="INACTIVE_CUSTOM_DEPARTMENT",
                    field="custom_department_id",
                )

            matched = by_custom_id.get(custom_id)

            if matched is not None:
                if matched.id in seen_department_ids:
                    raise _validation_error(
                        f'Department "{custom_dept.name}" appears multiple times '
                        f"in save payload.",
                        code="DUPLICATE_DEPARTMENT",
                    )
                seen_department_ids.add(matched.id)

                if matched.is_active:
                    updates_by_id[matched.id] = parsed_amount
                else:
                    _ensure_zero_allocation_before_reactivation(matched)
                    if parsed_amount <= ZERO:
                        raise _validation_error(
                            "New department allocations must be greater than zero.",
                            code="ZERO_ALLOCATION_NOT_ALLOWED",
                            field="allocated_amount",
                        )

                    conflict_id = all_name_map.get(
                        _normalized_name_value(matched.name)
                    )
                    if conflict_id is not None and conflict_id != matched.id:
                        raise _validation_error(
                            f'Cannot re-enable "{matched.name}" because a '
                            f"department with that name already exists.",
                            code="DUPLICATE_DEPARTMENT_NAME",
                        )

                    reactivations[matched.id] = (matched, parsed_amount)
            else:
                if parsed_amount <= ZERO:
                    raise _validation_error(
                        "New department allocations must be greater than zero.",
                        code="ZERO_ALLOCATION_NOT_ALLOWED",
                        field="allocated_amount",
                    )

                if _normalized_name_value(custom_dept.name) in all_name_map:
                    raise _validation_error(
                        f'A department named "{custom_dept.name}" already '
                        f"exists in this production.",
                        code="DUPLICATE_DEPARTMENT_NAME",
                    )

                new_custom_entries.append((custom_dept, parsed_amount))
            continue

        # Built-in template entry (department_template_id).
        if tmpl_id in seen_template_ids:
            raise _validation_error(
                f"Duplicate department_template_id {tmpl_id} in save payload.",
                code="DUPLICATE_DEPARTMENT",
            )

        seen_template_ids.add(tmpl_id)

        template = DepartmentTemplate.objects.filter(
            pk=tmpl_id,
            is_active=True,
        ).first()

        if template is None:
            raise _validation_error(
                f"Department template #{tmpl_id} was not found or is inactive.",
                code="TEMPLATE_NOT_FOUND",
                field="department_template_id",
            )

        builtin_identity = builtin_identities_by_template_id.get(tmpl_id)
        if builtin_identity is not None and not builtin_identity.is_active:
            raise _validation_error(
                f'"{template.name}" is inactive. Restore the department before allocating or changing its budget.',
                code="INACTIVE_DEPARTMENT",
                field="department_template_id",
            )

        matched = by_template_id.get(tmpl_id)

        if matched is not None:
            if matched.id in seen_department_ids:
                raise _validation_error(
                    f'Department "{template.name}" appears multiple times '
                    f"in save payload.",
                    code="DUPLICATE_DEPARTMENT",
                )

            seen_department_ids.add(matched.id)

            if matched.is_active:
                updates_by_id[matched.id] = parsed_amount
            else:
                _ensure_zero_allocation_before_reactivation(matched)
                if parsed_amount <= ZERO:
                    raise _validation_error(
                        "New department allocations must be greater than zero.",
                        code="ZERO_ALLOCATION_NOT_ALLOWED",
                        field="allocated_amount",
                    )

                conflict_id = all_name_map.get(
                    _normalized_name_value(matched.name)
                )
                if conflict_id is not None and conflict_id != matched.id:
                    raise _validation_error(
                        f'Cannot re-enable "{matched.name}" because a '
                        f"department with that name already exists.",
                        code="DUPLICATE_DEPARTMENT_NAME",
                    )

                reactivations[matched.id] = (matched, parsed_amount)

        else:
            if parsed_amount <= ZERO:
                raise _validation_error(
                    "New department allocations must be greater than zero.",
                    code="ZERO_ALLOCATION_NOT_ALLOWED",
                    field="allocated_amount",
                )

            if _normalized_name_value(template.name) in all_name_map:
                raise _validation_error(
                    f'A department named "{template.name}" already '
                    f"exists in this production.",
                    code="DUPLICATE_DEPARTMENT_NAME",
                )

            new_builtin_entries.append((template, parsed_amount))

    # Calculate complete post-save total across all active departments in this
    # production before writing anything to PostgreSQL.
    projected_total = ZERO

    for dept_id, dept in active_by_id.items():
        projected_total += updates_by_id.get(
            dept_id,
            dept.allocated_amount,
        )

    for _, new_amount in reactivations.values():
        projected_total += new_amount

    for _, new_amount in new_builtin_entries:
        projected_total += new_amount

    for _, new_amount in new_custom_entries:
        projected_total += new_amount

    _ensure_within_production_budget(production, projected_total)

    # All validations passed — apply writes inside the atomic transaction.
    for dept_id, new_amount in updates_by_id.items():
        dept = active_by_id[dept_id]

        if dept.allocated_amount != new_amount:
            dept.allocated_amount = new_amount
            dept.save(update_fields=["allocated_amount", "updated_at"])

    for matched, new_amount in reactivations.values():
        matched.allocated_amount = new_amount
        matched.is_active = True
        matched.save(
            update_fields=["allocated_amount", "is_active", "updated_at"]
        )

    for template, new_amount in new_builtin_entries:
        builtin_identity = builtin_identities_by_template_id.get(template.id)
        if builtin_identity is None:
            builtin_identity = ProductionCustomDepartment.objects.create(
                production=production,
                department_template=template,
                name="",
                code="",
                description="",
                is_active=True,
                sort_order=template.sort_order,
            )
            builtin_identities_by_template_id[template.id] = builtin_identity

        DepartmentBudget.objects.create(
            production=production,
            custom_department=builtin_identity,
            allocated_amount=new_amount,
            is_active=True,
            sort_order=template.sort_order,
        )

    for custom_dept, new_amount in new_custom_entries:
        DepartmentBudget.objects.create(
            production=production,
            custom_department=custom_dept,
            allocated_amount=new_amount,
            is_active=True,
            sort_order=custom_dept.sort_order,
        )

    return get_production_budget_overview(production.id, organization)