"""
Budget Module V1 business logic layer.

Active concepts:
- DepartmentTemplate: Global predefined built-in department library.
- DepartmentBudget: Production-specific selected or custom department with a
  single direct allocated_amount (Decimal(18, 2)).

All writes lock the target Production row with select_for_update() inside an
atomic transaction before validating status permissions and total budget limits.
"""

from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Max, Sum
from django.db.models.functions import Lower, Trim
from rest_framework.exceptions import NotFound, ValidationError

from productions.models import Production

from .models import DepartmentBudget, DepartmentTemplate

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

ALLOWED_CODE_RETRY_CONSTRAINTS = frozenset({"unique_dept_budget_code_ci"})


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
                and violated_constraint == "unique_dept_budget_name_ci"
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
):
    queryset = DepartmentBudget.objects.filter(production=production)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return (
        queryset.annotate(normalized_name=Lower(Trim("name")))
        .filter(normalized_name=_normalized_name_value(cleaned_name))
        .exists()
    )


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
        .select_related("department_template")
        .filter(pk=department_id, production=production)
        .first()
    )
    if dept is None:
        raise NotFound("Department not found in this production.")
    return dept


def resolve_department_description(dept):
    """
    Prefer the production-specific DepartmentBudget.description override when
    non-empty; otherwise fall back to the read-only DepartmentTemplate
    description for built-in departments.
    """
    local_description = (dept.description or "").strip()
    if local_description:
        return local_description
    if dept.department_template_id is not None and dept.department_template:
        return (dept.department_template.description or "").strip()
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
):
    if total_allocated is None:
        total_allocated = get_production_allocated_total(production.pk)

    if department_count is None:
        department_count = DepartmentBudget.objects.filter(
            production=production,
            is_active=True,
        ).count()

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

    template_max = DepartmentTemplate.objects.filter(is_active=True).aggregate(
        max_order=Max("sort_order")
    )["max_order"]

    baseline = max(current_max or 0, template_max or 0)

    return baseline + 10


# ============================================================
# READ / OVERVIEW QUERIES
# ============================================================

def get_production_budget_overview(
    production_id,
    organization,
    *,
    search="",
    allocation_filter="all",
):
    """
    Return Budget V1 dashboard payload for one production:
    - Financial summary (Total Budget, Total Allocated, Unallocated, department_count, status)
    - Combined department list (active DepartmentBudget records + untouched active templates at 0.00)
    """
    production = _get_production_or_404(
        production_id,
        organization,
        lock=False,
    )

    all_dept_rows = list(
        DepartmentBudget.objects.filter(production=production)
        .select_related("department_template")
        .order_by("sort_order", "name")
    )

    active_dept_rows = [row for row in all_dept_rows if row.is_active]

    # Exclude every template represented by a production DepartmentBudget row
    # (active or inactive) so deactivated built-in departments stay hidden from
    # unselected dashboard templates until restored via Manage Departments.
    touched_template_ids = {
        row.department_template_id
        for row in all_dept_rows
        if row.department_template_id is not None
    }

    total_allocated = sum(
        (row.allocated_amount for row in active_dept_rows),
        ZERO,
    )

    summary = _build_budget_summary(
        production,
        total_allocated=total_allocated,
        department_count=len(active_dept_rows),
    )

    entries = []

    for row in active_dept_rows:
        entries.append(
            {
                "department_budget_id": row.id,
                "department_template_id": row.department_template_id,
                "name": row.name,
                "code": row.code,
                "description": resolve_department_description(row),
                "is_custom": row.department_template_id is None,
                "is_selected": True,
                "is_active": row.is_active,
                "allocated_amount": row.allocated_amount,
                "sort_order": row.sort_order,
            }
        )

    untouched_templates = (
        DepartmentTemplate.objects.filter(is_active=True)
        .exclude(id__in=touched_template_ids)
        .order_by("sort_order", "name")
    )

    for tmpl in untouched_templates:
        entries.append(
            {
                "department_budget_id": None,
                "department_template_id": tmpl.id,
                "name": tmpl.name,
                "code": tmpl.code,
                "description": tmpl.description,
                "is_custom": False,
                "is_selected": False,
                "is_active": True,
                "allocated_amount": ZERO,
                "sort_order": tmpl.sort_order,
            }
        )

    entries.sort(key=lambda item: (item["sort_order"], item["name"].lower()))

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
            item for item in entries
            if item["allocated_amount"] > ZERO
        ]
    elif normalized_filter in ("not_allocated", "unallocated"):
        entries = [
            item for item in entries
            if item["allocated_amount"] == ZERO
        ]

    return {
        "summary": summary,
        "departments": entries,
    }


def _serialize_manage_department_row(row):
    return {
        "id": row.id,
        "production_id": row.production_id,
        "department_template_id": row.department_template_id,
        "name": row.name,
        "code": row.code,
        "description": resolve_department_description(row),
        "is_custom": row.department_template_id is None,
        "allocated_amount": row.allocated_amount,
        "is_active": row.is_active,
        "status": "ACTIVE" if row.is_active else "INACTIVE",
        "sort_order": row.sort_order,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_production_department_budgets(production_id, organization):
    """
    Return the combined Manage Departments list for one production:
    1. ACTIVE production DepartmentBudget records (ordered by sort_order, name).
    2. NOT_ADDED active global DepartmentTemplate records as virtual items
       (ordered by sort_order, name).
    3. INACTIVE production DepartmentBudget records (ordered by sort_order, name).

    Strictly read-only: creates zero database records.
    """
    production = _get_production_or_404(
        production_id,
        organization,
        lock=False,
    )

    all_dept_rows = list(
        DepartmentBudget.objects.filter(production=production)
        .select_related("department_template")
        .order_by("sort_order", "name")
    )

    represented_template_ids = {
        row.department_template_id
        for row in all_dept_rows
        if row.department_template_id is not None
    }

    untouched_templates = list(
        DepartmentTemplate.objects.filter(is_active=True)
        .exclude(id__in=represented_template_ids)
        .order_by("sort_order", "name")
    )

    active_entries = [
        _serialize_manage_department_row(row)
        for row in all_dept_rows
        if row.is_active
    ]
    active_entries.sort(
        key=lambda item: (item["sort_order"], item["name"].lower())
    )

    not_added_entries = [
        {
            "id": None,
            "production_id": production.id,
            "department_template_id": tmpl.id,
            "name": tmpl.name,
            "code": tmpl.code,
            "description": (tmpl.description or "").strip(),
            "is_custom": False,
            "allocated_amount": ZERO,
            "is_active": False,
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

    inactive_entries = [
        _serialize_manage_department_row(row)
        for row in all_dept_rows
        if not row.is_active
    ]
    inactive_entries.sort(
        key=lambda item: (item["sort_order"], item["name"].lower())
    )

    return active_entries + not_added_entries + inactive_entries


# ============================================================
# DEPARTMENT BUDGET MUTATIONS (ALL LOCK PRODUCTION FIRST)
# ============================================================

def _reactivate_department_instance(
    production,
    dept,
    *,
    new_amount=None,
):
    _ensure_zero_allocation_before_reactivation(dept)

    if (
        dept.department_template_id is not None
        and DepartmentBudget.objects.filter(
            production=production,
            is_active=True,
            department_template_id=dept.department_template_id,
        )
        .exclude(pk=dept.pk)
        .exists()
    ):
        raise _validation_error(
            "This built-in department is already active in this production.",
            code="DUPLICATE_DEPARTMENT",
        )

    if dept.department_template_id is None and _template_exists_with_name(
        dept.name
    ):
        raise _validation_error(
            f'Cannot restore "{dept.name}" because a built-in department '
            f"template with this name already exists.",
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    if _department_exists_in_production(
        production,
        dept.name,
        exclude_pk=dept.pk,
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

    return DepartmentBudget.objects.select_related("department_template").get(
        pk=dept.pk
    )


@transaction.atomic
def add_or_create_department_budget(
    production_id,
    organization,
    *,
    department_template_id=None,
    name="",
    description="",
    sort_order=None,
    reuse_existing_active=False,
    return_created=False,
):
    """
    Select a built-in DepartmentTemplate (idempotently creating at 0.00,
    reusing existing active record, or reactivating existing inactive record) OR
    create a production-only custom DepartmentBudget (starting at 0.00, with
    optional description).
    """
    production = _lock_writable_production(production_id, organization)

    def _finish(dept_obj, created):
        loaded = DepartmentBudget.objects.select_related(
            "department_template"
        ).get(pk=dept_obj.pk)

        if return_created:
            return loaded, created

        return loaded

    cleaned_description = (description or "").strip()

    if department_template_id is not None:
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

        existing = DepartmentBudget.objects.filter(
            production=production,
            department_template=template,
        ).first()

        if existing is not None:
            if existing.is_active:
                if reuse_existing_active:
                    return _finish(existing, False)

                raise _validation_error(
                    f'"{template.name}" is already added to this production.',
                    code="DUPLICATE_DEPARTMENT",
                    field="department_template_id",
                )

            restored = _reactivate_department_instance(
                production,
                existing,
            )

            return (restored, False) if return_created else restored

        target_name = template.name.strip()

        if _department_exists_in_production(production, target_name):
            raise _validation_error(
                f'A department named "{target_name}" already exists in '
                f"this production.",
                code="DUPLICATE_DEPARTMENT_NAME",
                field="name",
            )

        resolved_sort = (
            sort_order if sort_order is not None else template.sort_order
        )

        def _create_builtin():
            obj = DepartmentBudget(
                production=production,
                department_template=template,
                name=target_name,
                code="",
                allocated_amount=ZERO,
                is_active=True,
                sort_order=resolved_sort,
            )
            obj.save()
            return obj

        dept = _save_with_code_retry(
            _create_builtin,
            constraint_name="unique_dept_budget_code_ci",
            duplicate_name_message=(
                f'A department named "{target_name}" already exists in '
                f"this production."
            ),
        )

        return _finish(dept, True)

    # Custom department path (department_template is NULL).
    cleaned_name = (name or "").strip()

    if not cleaned_name:
        raise _validation_error(
            "Department name is required.",
            code="NAME_REQUIRED",
            field="name",
        )

    if len(cleaned_description) > MAX_DESCRIPTION_LENGTH:
        raise _validation_error(
            f"Department description cannot exceed {MAX_DESCRIPTION_LENGTH} characters.",
            code="DESCRIPTION_TOO_LARGE",
            field="description",
        )

    # Prevent custom departments from duplicating active built-in templates (trimmed CI).
    if _template_exists_with_name(cleaned_name):
        raise _validation_error(
            f'"{cleaned_name}" matches a built-in department template. Select '
            f"it from the predefined departments instead.",
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    # Reject duplicates against ALL production records (active and inactive, trimmed CI).
    if _department_exists_in_production(production, cleaned_name):
        raise _validation_error(
            f'A department named "{cleaned_name}" already exists in '
            f"this production.",
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    resolved_sort = (
        sort_order
        if sort_order is not None
        else _next_department_sort_order(production)
    )

    def _create_custom():
        obj = DepartmentBudget(
            production=production,
            department_template=None,
            name=cleaned_name,
            code="",
            description=cleaned_description,
            allocated_amount=ZERO,
            is_active=True,
            sort_order=resolved_sort,
        )
        obj.save()
        return obj

    dept = _save_with_code_retry(
        _create_custom,
        constraint_name="unique_dept_budget_code_ci",
        duplicate_name_message=(
            f'A department named "{cleaned_name}" already exists in '
            f"this production."
        ),
    )

    return _finish(dept, True)


@transaction.atomic
def update_department_budget_description(
    production_id,
    department_id,
    organization,
    *,
    description="",
):
    """
    Update only this production's DepartmentBudget.description (for either a
    built-in production override or a custom department), never altering the
    global DepartmentTemplate or other productions.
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

    dept.description = cleaned_description
    dept.save(update_fields=["description", "updated_at"])

    return DepartmentBudget.objects.select_related("department_template").get(
        pk=dept.pk
    )


@transaction.atomic
def soft_delete_department_budget(
    production_id,
    department_id,
    organization,
):
    """
    Deactivate one production-specific DepartmentBudget record (is_active=False)
    only when its saved allocated_amount is strictly 0.00. Never deletes
    physically and never modifies global templates or other productions.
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

    return DepartmentBudget.objects.select_related("department_template").get(
        pk=dept.pk
    )


@transaction.atomic
def restore_department_budget(
    production_id,
    department_id,
    organization,
):
    """
    Reactivate an inactive production-specific DepartmentBudget record, reusing
    the existing row and verifying its saved allocation is zero so restoration
    never alters or revives allocations.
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

    Supports both:
    - Existing active DepartmentBudget records by `id`
    - Newly selected (or previously inactive/active) built-in templates by
      `department_template_id`

    Allows saving 0.00 allocations even when Production.total_budget is NULL,
    while rejecting any positive allocation until total_budget is configured.
    Tracks resolved department IDs and template IDs symmetrically so any
    duplicate reference in either order is rejected before writing.
    """
    production = _lock_writable_production(production_id, organization)

    all_depts = list(
        DepartmentBudget.objects.filter(production=production).select_related(
            "department_template"
        )
    )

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

    all_name_map = {
        _normalized_name_value(dept.name): dept.id
        for dept in all_depts
    }

    updates_by_id = {}
    reactivations = {}
    new_builtin_entries = []
    seen_department_ids = set()
    seen_template_ids = set()

    for entry in departments:
        dept_id = entry.get("id")
        tmpl_id = entry.get("department_template_id")

        if dept_id is not None and tmpl_id is not None:
            raise _validation_error(
                "Provide either id or department_template_id per item, not both.",
                code="INVALID_DEPARTMENT_ITEM",
            )

        if dept_id is None and tmpl_id is None:
            raise _validation_error(
                "Each department item must specify id or department_template_id.",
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

            updates_by_id[dept_id] = parsed_amount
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
        target_name = template.name.strip()

        def _create_builtin_with_amount(
            tmpl=template,
            t_name=target_name,
            amt=new_amount,
        ):
            obj = DepartmentBudget(
                production=production,
                department_template=tmpl,
                name=t_name,
                code="",
                allocated_amount=amt,
                is_active=True,
                sort_order=tmpl.sort_order,
            )
            obj.save()
            return obj

        _save_with_code_retry(
            _create_builtin_with_amount,
            constraint_name="unique_dept_budget_code_ci",
            duplicate_name_message=(
                f'A department named "{target_name}" already exists in '
                f"this production."
            ),
        )

    return get_production_budget_overview(production.id, organization)