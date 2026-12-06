# services.py is the business logic layer of your Film Tracker application.

# Think of your Budget Module as having four main layers:
# File	Responsibility
# models.py	Defines database tables and relationships.
# serializers.py	Validates incoming API data and formats responses.
# views.py	Handles HTTP requests (GET, POST, PATCH, DELETE).
# services.py	Executes business rules and database operations.

# Example: Allocating a camera budget
# Suppose your production has a total budget of ₹50,00,000.

# You allocate:
# - Camera: ₹10,00,000
# - Food: ₹5,00,000
# - Travel: ₹3,00,000
# When the frontend sends a PATCH request:
# 1. views.py
# Receives the PATCH request and calls the service.

# 2. serializers.py
# Validates that the amount is a valid, non-negative decimal.

# 3. services.py
# Checks:
# - Is the production valid?
# - Is it archived?
# - Is the production budget configured?
# - Will this allocation exceed ₹50,00,000?
# - Are there duplicate subcategories?
# - Should an existing subcategory be updated or a new one created?
# If everything is valid, it saves the changes inside a database transaction.

# 4. models.py
# Defines how the records are stored in PostgreSQL.

# Why is services.py important?
# Imagine putting all these financial rules directly inside views.py.


# As your SaaS grows, views become extremely complicated. You might also need the same budget validation when:
# - Updating a department.
# - Adding a subcategory.
# - Restoring a deleted department.
# - Reducing the production budget.
# With services.py, all these operations can reuse the same business logic.

# views.py = What happens when an API request arrives.

# services.py = Whether the requested business operation is allowed and how it is performed.

from decimal import Decimal, InvalidOperation
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Prefetch, Q, Sum
from rest_framework.exceptions import NotFound, ValidationError

from productions.models import Production

from .models import (
    DepartmentBudget,
    DepartmentSubcategoryTemplate,
    DepartmentTemplate,
    SubcategoryBudget,
)

ZERO = Decimal("0.00")
MAX_ALLOCATED_AMOUNT = Decimal("9999999999999999.99")

NOT_CONFIGURED_MESSAGE = (
    "Production budget has not been configured. "
    "Please set the total production budget before allocating department budgets."
)

ALLOWED_CODE_RETRY_CONSTRAINTS = frozenset(
    {
        "unique_dept_budget_code_ci",
        "unique_subcat_budget_code_ci",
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


def _is_code_uniqueness_error(exc, constraint_name):
    """
    Return True ONLY when IntegrityError is a PostgreSQL unique_violation
    (SQLSTATE 23505) on one of the two permitted budget code constraints.
    Unrelated database errors are never retried or hidden.
    """
    if constraint_name not in ALLOWED_CODE_RETRY_CONSTRAINTS:
        return False

    cause = getattr(exc, "__cause__", None)
    pgcode = getattr(cause, "pgcode", None) or getattr(cause, "sqlstate", None)
    if pgcode != "23505":
        return False

    diag = getattr(cause, "diag", None)
    diag_constraint = getattr(diag, "constraint_name", None) if diag else None
    return diag_constraint == constraint_name


def _save_with_code_retry(save_fn, constraint_name, max_attempts=5):
    """
    Run save inside a transaction savepoint and retry only if a concurrent
    write hit one of the permitted budget code uniqueness constraints.
    """
    if constraint_name not in ALLOWED_CODE_RETRY_CONSTRAINTS:
        raise ValueError(f"Unsupported code retry constraint: {constraint_name}")

    last_exc = None
    for _ in range(max_attempts):
        try:
            with transaction.atomic():
                return save_fn()
        except IntegrityError as exc:
            if _is_code_uniqueness_error(exc, constraint_name):
                last_exc = exc
                continue
            raise
    raise last_exc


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
    reject budget edits on archived productions.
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
    return production


def get_production_allocated_total(production_id):
    """
    Sum active subcategory allocations across all active departments for a
    production. Because department totals are never stored independently,
    there is zero risk of double counting.
    """
    total = SubcategoryBudget.objects.filter(
        department_budget__production_id=production_id,
        department_budget__is_active=True,
        is_active=True,
    ).aggregate(
        total=Sum("allocated_amount", default=ZERO)
    )["total"]
    return total if total is not None else ZERO


def validate_production_total_budget_update(production, new_total_budget):
    """
    Shared guard used when updating or clearing Production.total_budget.
    Callers editing total_budget should hold select_for_update() on Production.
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
        raise _validation_error(
            f"Total allocated budget ({projected_total}) exceeds the production "
            f"budget limit ({production.total_budget}).",
            code="BUDGET_EXCEEDED",
            field="allocated_amount",
        )


def _annotated_department_queryset(production):
    return (
        DepartmentBudget.objects.filter(production=production)
        .select_related("department_template")
        .annotate(
            total_allocated=Sum(
                "subcategory_budgets__allocated_amount",
                filter=Q(subcategory_budgets__is_active=True),
                default=ZERO,
            ),
            active_subcategory_count=Count(
                "subcategory_budgets",
                filter=Q(subcategory_budgets__is_active=True),
                distinct=True,
            ),
        )
        .order_by("sort_order", "name")
    )


def _build_budget_summary(production, total_allocated=None):
    if total_allocated is None:
        total_allocated = get_production_allocated_total(production.pk)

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
        "is_budget_configured": production.total_budget is not None,
        "is_read_only": production.status == Production.Status.ARCHIVED,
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


def _next_subcategory_sort_order(department_budget):
    current_max = SubcategoryBudget.objects.filter(
        department_budget=department_budget
    ).aggregate(max_order=Max("sort_order"))["max_order"]
    template_max = 0
    if department_budget.department_template_id is not None:
        template_max = (
            DepartmentSubcategoryTemplate.objects.filter(
                department_template_id=department_budget.department_template_id,
                is_active=True,
            ).aggregate(max_order=Max("sort_order"))["max_order"]
            or 0
        )
    baseline = max(current_max or 0, template_max)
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
    Return the Budget Home screen payload for one production:
    - Financial summary (Total Budget, Total Allocated, Unallocated)
    - Merged active department list (existing active DepartmentBudget rows +
      untouched active built-in DepartmentTemplate options at 0.00)
    """
    production = _get_production_or_404(production_id, organization, lock=False)

    all_dept_rows = list(_annotated_department_queryset(production))
    active_dept_rows = [row for row in all_dept_rows if row.is_active]

    # Templates already materialized (active OR soft-removed) for this production
    # are not shown as untouched template placeholders.
    touched_template_ids = {
        row.department_template_id
        for row in all_dept_rows
        if row.department_template_id is not None
    }

    total_allocated = sum(
        (row.total_allocated for row in active_dept_rows),
        ZERO,
    )
    summary = _build_budget_summary(production, total_allocated=total_allocated)

    entries = []
    for row in active_dept_rows:
        entries.append(
            {
                "department_budget_id": row.id,
                "department_template_id": row.department_template_id,
                "name": row.name,
                "code": row.code,
                "description": (
                    row.department_template.description
                    if row.department_template_id is not None
                    else ""
                ),
                "is_custom": row.department_template_id is None,
                "is_selected": True,
                "is_active": row.is_active,
                "allocated_amount": row.total_allocated,
                "subcategory_count": row.active_subcategory_count,
                "sort_order": row.sort_order,
            }
        )

    untouched_templates = DepartmentTemplate.objects.filter(
        is_active=True
    ).exclude(id__in=touched_template_ids).order_by("sort_order", "name")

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
                "subcategory_count": 0,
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
        entries = [item for item in entries if item["allocated_amount"] > ZERO]
    elif normalized_filter in ("not_allocated", "unallocated"):
        entries = [item for item in entries if item["allocated_amount"] == ZERO]

    return {
        "summary": summary,
        "departments": entries,
    }


def list_department_budgets(
    production_id,
    organization,
    *,
    include_inactive=False,
    search="",
    allocation_filter="all",
):
    production = _get_production_or_404(production_id, organization, lock=False)
    queryset = _annotated_department_queryset(production)
    if not include_inactive:
        queryset = queryset.filter(is_active=True)

    normalized_search = (search or "").strip()
    if normalized_search:
        queryset = queryset.filter(
            Q(name__icontains=normalized_search)
            | Q(code__icontains=normalized_search)
        )

    normalized_filter = (allocation_filter or "all").strip().lower()
    if normalized_filter == "allocated":
        queryset = queryset.filter(total_allocated__gt=ZERO)
    elif normalized_filter in ("not_allocated", "unallocated"):
        queryset = queryset.filter(total_allocated=ZERO)

    return list(queryset)


def get_department_budget_detail(
    production_id,
    department_budget_id,
    organization,
    *,
    include_inactive_subcategories=False,
):
    production = _get_production_or_404(production_id, organization, lock=False)

    subcat_filter = (
        SubcategoryBudget.objects.select_related("subcategory_template").order_by(
            "sort_order", "name"
        )
    )
    if not include_inactive_subcategories:
        subcat_filter = subcat_filter.filter(is_active=True)

    department_budget = (
        _annotated_department_queryset(production)
        .prefetch_related(
            Prefetch(
                "subcategory_budgets",
                queryset=subcat_filter,
                to_attr="prefetched_subcategories",
            )
        )
        .filter(pk=department_budget_id)
        .first()
    )
    if department_budget is None:
        raise NotFound("Department budget not found.")

    available_subcategory_templates = []
    if department_budget.department_template_id is not None:
        used_template_ids = set(
            SubcategoryBudget.objects.filter(
                department_budget=department_budget,
                subcategory_template__isnull=False,
            ).values_list("subcategory_template_id", flat=True)
        )
        available_subcategory_templates = list(
            DepartmentSubcategoryTemplate.objects.filter(
                department_template_id=department_budget.department_template_id,
                is_active=True,
            )
            .exclude(id__in=used_template_ids)
            .order_by("sort_order", "name")
        )

    return {
        "summary": _build_budget_summary(production),
        "department": department_budget,
        "subcategories": getattr(department_budget, "prefetched_subcategories", []),
        "available_subcategory_templates": available_subcategory_templates,
    }


# ============================================================
# DEPARTMENT BUDGET MUTATIONS (ALL LOCK PRODUCTION FIRST)
# ============================================================
@transaction.atomic
def add_or_create_department_budget(
    production_id,
    organization,
    *,
    department_template_id=None,
    name="",
    sort_order=None,
    reuse_existing_active=False,
    return_created=False,
):
    """
    Add a built-in department template OR create a production-only custom
    department. Never modifies the global template library.
    """
    production = _lock_writable_production(production_id, organization)

    def _finish(dept_obj, created):
        annotated = _annotated_department_queryset(production).get(pk=dept_obj.pk)
        if return_created:
            return annotated, created
        return annotated

    if department_template_id is not None:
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

            # Restore previously soft-removed row for the same built-in template.
            restored = _reactivate_department_instance(production, existing)
            return (restored, False) if return_created else restored

        target_name = template.name.strip()
        if DepartmentBudget.objects.filter(
            production=production,
            is_active=True,
            name__iexact=target_name,
        ).exists():
            raise _validation_error(
                f'An active department named "{target_name}" already exists in '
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
                is_active=True,
                sort_order=resolved_sort,
            )
            obj.save()
            return obj

        dept = _save_with_code_retry(
            _create_builtin,
            constraint_name="unique_dept_budget_code_ci",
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

    if DepartmentBudget.objects.filter(
        production=production,
        is_active=True,
        name__iexact=cleaned_name,
    ).exists():
        raise _validation_error(
            f'An active department named "{cleaned_name}" already exists in '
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
            is_active=True,
            sort_order=resolved_sort,
        )
        obj.save()
        return obj

    dept = _save_with_code_retry(
        _create_custom,
        constraint_name="unique_dept_budget_code_ci",
    )
    return _finish(dept, True)


def _reactivate_department_instance(production, dept):
    """
    Internal helper used when restoring a soft-removed department inside an
    already-locked atomic transaction. Preserves existing code and rechecks limits.
    """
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

    if (
        DepartmentBudget.objects.filter(
            production=production,
            is_active=True,
            name__iexact=dept.name,
        )
        .exclude(pk=dept.pk)
        .exists()
    ):
        raise _validation_error(
            f'Cannot restore "{dept.name}" because an active department with '
            f"the same name already exists in this production.",
            code="DUPLICATE_DEPARTMENT_NAME",
            field="name",
        )

    dept_active_subcat_total = (
        dept.subcategory_budgets.filter(is_active=True).aggregate(
            total=Sum("allocated_amount", default=ZERO)
        )["total"]
        or ZERO
    )
    if dept_active_subcat_total > ZERO:
        projected_total = (
            get_production_allocated_total(production.pk)
            + dept_active_subcat_total
        )
        _ensure_within_production_budget(production, projected_total)

    dept.is_active = True
    dept.save(update_fields=["is_active", "updated_at"])
    return _annotated_department_queryset(production).get(pk=dept.pk)


@transaction.atomic
def update_department_budget(
    production_id,
    department_budget_id,
    organization,
    *,
    name=None,
    sort_order=None,
):
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Cannot edit a removed department. Restore it first.",
            code="INACTIVE_DEPARTMENT",
        )

    update_fields = ["updated_at"]
    if name is not None:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise _validation_error(
                "Department name cannot be empty.",
                code="NAME_REQUIRED",
                field="name",
            )
        if dept.department_template_id is not None and cleaned_name != dept.name:
            raise _validation_error(
                "Built-in department names cannot be renamed.",
                code="BUILTIN_DEPARTMENT_RENAME_FORBIDDEN",
                field="name",
            )
        if cleaned_name != dept.name:
            if (
                DepartmentBudget.objects.filter(
                    production=production,
                    is_active=True,
                    name__iexact=cleaned_name,
                )
                .exclude(pk=dept.pk)
                .exists()
            ):
                raise _validation_error(
                    f'An active department named "{cleaned_name}" already exists '
                    f"in this production.",
                    code="DUPLICATE_DEPARTMENT_NAME",
                    field="name",
                )
            dept.name = cleaned_name
            update_fields.append("name")

    if sort_order is not None:
        dept.sort_order = sort_order
        update_fields.append("sort_order")

    # Never alter dept.code on rename.
    if len(update_fields) > 1:
        dept.save(update_fields=update_fields)
    return _annotated_department_queryset(production).get(pk=dept.pk)


@transaction.atomic
def soft_remove_department_budget(
    production_id,
    department_budget_id,
    organization,
):
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Department is already removed.",
            code="ALREADY_REMOVED",
        )

    active_total = (
        dept.subcategory_budgets.filter(is_active=True).aggregate(
            total=Sum("allocated_amount", default=ZERO)
        )["total"]
        or ZERO
    )
    if active_total > ZERO:
        raise _validation_error(
            "Cannot remove a department with non-zero allocations. Set its "
            "subcategory amounts to 0.00 first.",
            code="NON_ZERO_ALLOCATION",
        )

    dept.subcategory_budgets.filter(is_active=True).update(is_active=False)
    dept.is_active = False
    dept.save(update_fields=["is_active", "updated_at"])
    return _annotated_department_queryset(production).get(pk=dept.pk)


@transaction.atomic
def restore_department_budget(
    production_id,
    department_budget_id,
    organization,
):
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if dept.is_active:
        raise _validation_error(
            "Department is already active.",
            code="ALREADY_ACTIVE",
        )
    return _reactivate_department_instance(production, dept)


# ============================================================
# SUBCATEGORY BUDGET MUTATIONS (ALL LOCK PRODUCTION FIRST)
# ============================================================

def _validate_subcategory_template_for_department(
    dept,
    subcategory_template_id,
):
    if dept.department_template_id is None:
        raise _validation_error(
            "Custom departments can only use custom subcategories.",
            code="CUSTOM_DEPT_TEMPLATE_SUBCAT_FORBIDDEN",
            field="subcategory_template_id",
        )

    sub_template = DepartmentSubcategoryTemplate.objects.filter(
        pk=subcategory_template_id,
        is_active=True,
    ).first()
    if sub_template is None:
        raise _validation_error(
            "Selected subcategory template was not found or is inactive.",
            code="SUBCATEGORY_TEMPLATE_NOT_FOUND",
            field="subcategory_template_id",
        )

    if sub_template.department_template_id != dept.department_template_id:
        raise _validation_error(
            "Selected subcategory template does not belong to this department.",
            code="SUBCATEGORY_TEMPLATE_MISMATCH",
            field="subcategory_template_id",
        )

    return sub_template


@transaction.atomic
def add_subcategory_budget(
    production_id,
    department_budget_id,
    organization,
    *,
    subcategory_template_id=None,
    name="",
    allocated_amount=ZERO,
    sort_order=None,
):
    """
    Add a built-in subcategory (for built-in departments) or create a custom
    subcategory under a production department.
    """
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Cannot add subcategories to a removed department.",
            code="INACTIVE_DEPARTMENT",
        )

    amount = _to_non_negative_decimal(allocated_amount)

    if subcategory_template_id is not None:
        sub_template = _validate_subcategory_template_for_department(
            dept,
            subcategory_template_id,
        )

        existing = SubcategoryBudget.objects.filter(
            department_budget=dept,
            subcategory_template=sub_template,
        ).first()

        if existing is not None:
            if existing.is_active:
                raise _validation_error(
                    f'"{sub_template.name}" is already active in "{dept.name}".',
                    code="DUPLICATE_SUBCATEGORY",
                    field="subcategory_template_id",
                )

            return _reactivate_subcategory_instance(
                production,
                dept,
                existing,
                new_amount=amount,
            )

        target_name = sub_template.name.strip()
        if SubcategoryBudget.objects.filter(
            department_budget=dept,
            is_active=True,
            name__iexact=target_name,
        ).exists():
            raise _validation_error(
                f'An active subcategory named "{target_name}" already exists '
                f'in "{dept.name}".',
                code="DUPLICATE_SUBCATEGORY_NAME",
                field="name",
            )

        projected_total = get_production_allocated_total(production.pk) + amount
        _ensure_within_production_budget(production, projected_total)

        resolved_sort = (
            sort_order if sort_order is not None else sub_template.sort_order
        )

        def _create_builtin_sub():
            obj = SubcategoryBudget(
                department_budget=dept,
                subcategory_template=sub_template,
                name=target_name,
                code="",
                allocated_amount=amount,
                is_active=True,
                sort_order=resolved_sort,
            )
            obj.save()
            return obj

        return _save_with_code_retry(
            _create_builtin_sub,
            constraint_name="unique_subcat_budget_code_ci",
        )

    # Custom subcategory path.
    cleaned_name = (name or "").strip()
    if not cleaned_name:
        raise _validation_error(
            "Subcategory name is required.",
            code="NAME_REQUIRED",
            field="name",
        )

    if SubcategoryBudget.objects.filter(
        department_budget=dept,
        is_active=True,
        name__iexact=cleaned_name,
    ).exists():
        raise _validation_error(
            f'An active subcategory named "{cleaned_name}" already exists in '
            f'"{dept.name}".',
            code="DUPLICATE_SUBCATEGORY_NAME",
            field="name",
        )

    projected_total = get_production_allocated_total(production.pk) + amount
    _ensure_within_production_budget(production, projected_total)

    resolved_sort = (
        sort_order
        if sort_order is not None
        else _next_subcategory_sort_order(dept)
    )

    def _create_custom_sub():
        obj = SubcategoryBudget(
            department_budget=dept,
            subcategory_template=None,
            name=cleaned_name,
            code="",
            allocated_amount=amount,
            is_active=True,
            sort_order=resolved_sort,
        )
        obj.save()
        return obj

    return _save_with_code_retry(
        _create_custom_sub,
        constraint_name="unique_subcat_budget_code_ci",
    )


def _reactivate_subcategory_instance(
    production,
    dept,
    sub,
    *,
    new_amount=None,
):
    if (
        sub.subcategory_template_id is not None
        and SubcategoryBudget.objects.filter(
            department_budget=dept,
            is_active=True,
            subcategory_template_id=sub.subcategory_template_id,
        )
        .exclude(pk=sub.pk)
        .exists()
    ):
        raise _validation_error(
            f'This built-in subcategory is already active in "{dept.name}".',
            code="DUPLICATE_SUBCATEGORY",
        )

    if (
        SubcategoryBudget.objects.filter(
            department_budget=dept,
            is_active=True,
            name__iexact=sub.name,
        )
        .exclude(pk=sub.pk)
        .exists()
    ):
        raise _validation_error(
            f'Cannot restore "{sub.name}" because an active subcategory with '
            f'the same name already exists in "{dept.name}".',
            code="DUPLICATE_SUBCATEGORY_NAME",
            field="name",
        )

    target_amount = (
        _to_non_negative_decimal(new_amount)
        if new_amount is not None
        else sub.allocated_amount
    )
    projected_total = get_production_allocated_total(production.pk) + target_amount
    _ensure_within_production_budget(production, projected_total)

    sub.allocated_amount = target_amount
    sub.is_active = True
    sub.save(update_fields=["allocated_amount", "is_active", "updated_at"])
    return sub


@transaction.atomic
def update_subcategory_budget(
    production_id,
    department_budget_id,
    subcategory_budget_id,
    organization,
    *,
    name=None,
    allocated_amount=None,
    sort_order=None,
):
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Cannot modify subcategories in a removed department.",
            code="INACTIVE_DEPARTMENT",
        )

    sub = SubcategoryBudget.objects.filter(
        pk=subcategory_budget_id,
        department_budget=dept,
    ).first()
    if sub is None:
        raise NotFound("Subcategory budget not found.")
    if not sub.is_active:
        raise _validation_error(
            "Cannot modify a removed subcategory. Restore it first.",
            code="INACTIVE_SUBCATEGORY",
        )

    update_fields = ["updated_at"]

    if name is not None:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise _validation_error(
                "Subcategory name cannot be empty.",
                code="NAME_REQUIRED",
                field="name",
            )
        if sub.subcategory_template_id is not None and cleaned_name != sub.name:
            raise _validation_error(
                "Built-in subcategory names cannot be renamed.",
                code="BUILTIN_SUBCATEGORY_RENAME_FORBIDDEN",
                field="name",
            )
        if cleaned_name != sub.name:
            if (
                SubcategoryBudget.objects.filter(
                    department_budget=dept,
                    is_active=True,
                    name__iexact=cleaned_name,
                )
                .exclude(pk=sub.pk)
                .exists()
            ):
                raise _validation_error(
                    f'An active subcategory named "{cleaned_name}" already exists '
                    f'in "{dept.name}".',
                    code="DUPLICATE_SUBCATEGORY_NAME",
                    field="name",
                )
            sub.name = cleaned_name
            update_fields.append("name")

    if allocated_amount is not None:
        new_amount = _to_non_negative_decimal(allocated_amount)
        current_total = get_production_allocated_total(production.pk)
        projected_total = current_total - sub.allocated_amount + new_amount
        _ensure_within_production_budget(production, projected_total)
        sub.allocated_amount = new_amount
        update_fields.append("allocated_amount")

    if sort_order is not None:
        sub.sort_order = sort_order
        update_fields.append("sort_order")

    # Never alter sub.code on rename.
    if len(update_fields) > 1:
        sub.save(update_fields=update_fields)
    return sub


@transaction.atomic
def save_department_subcategories(
    production_id,
    department_budget_id,
    organization,
    *,
    items=None,
    name=None,
    sort_order=None,
):
    """
    Atomically update custom department fields and/or subcategory allocations
    in one batch when the user saves changes on Screen 2 (Department Details).

    Supports items referencing:
    - an existing active SubcategoryBudget (`id`)
    - an untouched/inactive built-in template (`subcategory_template_id`)
    - a new custom subcategory (`name` without `id` or `subcategory_template_id`)
    """
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Cannot save allocations for a removed department.",
            code="INACTIVE_DEPARTMENT",
        )

    dept_update_fields = ["updated_at"]
    if name is not None:
        cleaned_dept_name = name.strip()
        if not cleaned_dept_name:
            raise _validation_error(
                "Department name cannot be empty.",
                code="NAME_REQUIRED",
                field="name",
            )
        if (
            dept.department_template_id is not None
            and cleaned_dept_name != dept.name
        ):
            raise _validation_error(
                "Built-in department names cannot be renamed.",
                code="BUILTIN_DEPARTMENT_RENAME_FORBIDDEN",
                field="name",
            )
        if cleaned_dept_name != dept.name:
            if (
                DepartmentBudget.objects.filter(
                    production=production,
                    is_active=True,
                    name__iexact=cleaned_dept_name,
                )
                .exclude(pk=dept.pk)
                .exists()
            ):
                raise _validation_error(
                    f'An active department named "{cleaned_dept_name}" already '
                    f"exists in this production.",
                    code="DUPLICATE_DEPARTMENT_NAME",
                    field="name",
                )
            dept.name = cleaned_dept_name
            dept_update_fields.append("name")

    if sort_order is not None:
        dept.sort_order = sort_order
        dept_update_fields.append("sort_order")

    if len(dept_update_fields) > 1:
        dept.save(update_fields=dept_update_fields)

    if items is None:
        return get_department_budget_detail(
            production.id,
            dept.id,
            organization,
        )

    all_subs = list(
        SubcategoryBudget.objects.filter(department_budget=dept).select_related(
            "subcategory_template"
        )
    )
    existing_subs = {sub.id: sub for sub in all_subs if sub.is_active}
    by_template_id = {
        sub.subcategory_template_id: sub
        for sub in all_subs
        if sub.subcategory_template_id is not None
    }

    updates_by_id = {}
    reactivations = {}
    new_builtin_entries = []
    new_custom_entries = []
    seen_template_ids = set()

    for entry in items:
        sub_id = entry.get("id")
        tmpl_id = entry.get("subcategory_template_id")

        if sub_id is not None and tmpl_id is not None:
            raise _validation_error(
                "Provide either id or subcategory_template_id for an item, "
                "not both.",
                code="INVALID_SUBCATEGORY_ITEM",
            )

        if sub_id is not None:
            if sub_id not in existing_subs:
                raise _validation_error(
                    f"Subcategory #{sub_id} is not an active item in this "
                    f"department.",
                    code="SUBCATEGORY_NOT_FOUND",
                )
            if sub_id in updates_by_id:
                raise _validation_error(
                    f"Duplicate subcategory id {sub_id} in save payload.",
                    code="DUPLICATE_SUBCATEGORY_ID",
                )
            updates_by_id[sub_id] = entry
            continue

        if tmpl_id is not None:
            if tmpl_id in seen_template_ids:
                raise _validation_error(
                    f"Duplicate subcategory_template_id {tmpl_id} in save "
                    f"payload.",
                    code="DUPLICATE_SUBCATEGORY_TEMPLATE_ID",
                )
            seen_template_ids.add(tmpl_id)

            sub_template = _validate_subcategory_template_for_department(
                dept,
                tmpl_id,
            )
            matched = by_template_id.get(tmpl_id)
            if matched is not None:
                if matched.is_active:
                    if matched.id in updates_by_id:
                        raise _validation_error(
                            f'Subcategory "{sub_template.name}" appears multiple '
                            f"times in save payload.",
                            code="DUPLICATE_SUBCATEGORY",
                        )
                    updates_by_id[matched.id] = entry
                else:
                    reactivations[matched.id] = (matched, entry)
            else:
                new_builtin_entries.append((sub_template, entry))
            continue

        cleaned_custom_name = (entry.get("name") or "").strip()
        if not cleaned_custom_name:
            raise _validation_error(
                "Subcategory name is required when creating a custom subcategory.",
                code="NAME_REQUIRED",
                field="name",
            )
        new_custom_entries.append((cleaned_custom_name, entry))

    # Validate final post-edit state before writing so partial batches never leak.
    final_names_seen = set()
    projected_dept_total = ZERO
    pending_name_changes = {}

    for sub_id, sub in existing_subs.items():
        patch = updates_by_id.get(sub_id, {})
        if patch.get("name") is not None:
            cleaned_patch_name = patch["name"].strip()
            if not cleaned_patch_name:
                raise _validation_error(
                    "Subcategory name cannot be empty.",
                    code="NAME_REQUIRED",
                    field="name",
                )
            if (
                sub.subcategory_template_id is not None
                and cleaned_patch_name != sub.name
            ):
                raise _validation_error(
                    "Built-in subcategory names cannot be renamed.",
                    code="BUILTIN_SUBCATEGORY_RENAME_FORBIDDEN",
                    field="name",
                )
            candidate_name = cleaned_patch_name
            if cleaned_patch_name != sub.name:
                pending_name_changes[sub_id] = cleaned_patch_name
        else:
            candidate_name = sub.name.strip()

        lowered = candidate_name.lower()
        if lowered in final_names_seen:
            raise _validation_error(
                f'Duplicate subcategory name "{candidate_name}" in "{dept.name}".',
                code="DUPLICATE_SUBCATEGORY_NAME",
                field="name",
            )
        final_names_seen.add(lowered)

        candidate_amount = (
            _to_non_negative_decimal(patch["allocated_amount"])
            if "allocated_amount" in patch
            else sub.allocated_amount
        )
        projected_dept_total += candidate_amount

    for matched, entry in reactivations.values():
        if entry.get("name") is not None:
            cleaned_name = entry["name"].strip()
            if not cleaned_name:
                raise _validation_error(
                    "Subcategory name cannot be empty.",
                    code="NAME_REQUIRED",
                    field="name",
                )
            if cleaned_name != matched.name:
                raise _validation_error(
                    "Built-in subcategory names cannot be renamed.",
                    code="BUILTIN_SUBCATEGORY_RENAME_FORBIDDEN",
                    field="name",
                )

        lowered = matched.name.strip().lower()
        if lowered in final_names_seen:
            raise _validation_error(
                f'Duplicate subcategory name "{matched.name}" in "{dept.name}".',
                code="DUPLICATE_SUBCATEGORY_NAME",
                field="name",
            )
        final_names_seen.add(lowered)

        candidate_amount = (
            _to_non_negative_decimal(entry["allocated_amount"])
            if "allocated_amount" in entry
            else matched.allocated_amount
        )
        projected_dept_total += candidate_amount

    for sub_template, entry in new_builtin_entries:
        if entry.get("name") is not None:
            cleaned_name = entry["name"].strip()
            if not cleaned_name:
                raise _validation_error(
                    "Subcategory name cannot be empty.",
                    code="NAME_REQUIRED",
                    field="name",
                )
            if cleaned_name != sub_template.name.strip():
                raise _validation_error(
                    "Built-in subcategory names cannot be renamed.",
                    code="BUILTIN_SUBCATEGORY_RENAME_FORBIDDEN",
                    field="name",
                )

        target_name = sub_template.name.strip()
        lowered = target_name.lower()
        if lowered in final_names_seen:
            raise _validation_error(
                f'Duplicate subcategory name "{target_name}" in "{dept.name}".',
                code="DUPLICATE_SUBCATEGORY_NAME",
                field="name",
            )
        final_names_seen.add(lowered)

        candidate_amount = _to_non_negative_decimal(
            entry.get("allocated_amount", ZERO)
        )
        projected_dept_total += candidate_amount

    for custom_name, entry in new_custom_entries:
        lowered = custom_name.lower()
        if lowered in final_names_seen:
            raise _validation_error(
                f'Duplicate subcategory name "{custom_name}" in "{dept.name}".',
                code="DUPLICATE_SUBCATEGORY_NAME",
                field="name",
            )
        final_names_seen.add(lowered)

        candidate_amount = _to_non_negative_decimal(
            entry.get("allocated_amount", ZERO)
        )
        projected_dept_total += candidate_amount

    other_depts_total = (
        SubcategoryBudget.objects.filter(
            department_budget__production=production,
            department_budget__is_active=True,
            is_active=True,
        )
        .exclude(department_budget=dept)
        .aggregate(total=Sum("allocated_amount", default=ZERO))["total"]
        or ZERO
    )
    _ensure_within_production_budget(
        production,
        other_depts_total + projected_dept_total,
    )

    # If two or more renames collide with each other's current names (e.g. A <-> B
    # swap), stage temporary unique names inside this atomic transaction first so
    # PostgreSQL's immediate unique constraint never fails mid-loop.
    needs_swap_staging = any(
        any(
            other_id != sub_id and new_name.lower() == other_sub.name.lower()
            for other_id, other_sub in existing_subs.items()
        )
        for sub_id, new_name in pending_name_changes.items()
    )

    if needs_swap_staging:
        for sub_id in pending_name_changes:
            sub = existing_subs[sub_id]
            sub.name = f"__swap_{dept.id}_{sub.id}_{uuid4().hex[:12]}"[:150]
            sub.save(update_fields=["name", "updated_at"])

    for sub_id, patch in updates_by_id.items():
        sub = existing_subs[sub_id]
        update_fields = ["updated_at"]

        if sub_id in pending_name_changes:
            sub.name = pending_name_changes[sub_id]
            update_fields.append("name")

        if "allocated_amount" in patch:
            sub.allocated_amount = _to_non_negative_decimal(
                patch["allocated_amount"]
            )
            update_fields.append("allocated_amount")

        if patch.get("sort_order") is not None:
            sub.sort_order = patch["sort_order"]
            update_fields.append("sort_order")

        # Keep existing code untouched.
        if len(update_fields) > 1:
            sub.save(update_fields=update_fields)

    for matched, entry in reactivations.values():
        matched.allocated_amount = (
            _to_non_negative_decimal(entry["allocated_amount"])
            if "allocated_amount" in entry
            else matched.allocated_amount
        )
        if entry.get("sort_order") is not None:
            matched.sort_order = entry["sort_order"]
        matched.is_active = True
        matched.save(
            update_fields=[
                "allocated_amount",
                "sort_order",
                "is_active",
                "updated_at",
            ]
        )

    for sub_template, entry in new_builtin_entries:
        resolved_amount = _to_non_negative_decimal(
            entry.get("allocated_amount", ZERO)
        )
        resolved_sort = (
            entry["sort_order"]
            if entry.get("sort_order") is not None
            else sub_template.sort_order
        )
        target_name = sub_template.name.strip()

        def _create_builtin_sub(
            tmpl=sub_template,
            t_name=target_name,
            amt=resolved_amount,
            s_order=resolved_sort,
        ):
            obj = SubcategoryBudget(
                department_budget=dept,
                subcategory_template=tmpl,
                name=t_name,
                code="",
                allocated_amount=amt,
                is_active=True,
                sort_order=s_order,
            )
            obj.save()
            return obj

        _save_with_code_retry(
            _create_builtin_sub,
            constraint_name="unique_subcat_budget_code_ci",
        )

    next_custom_sort = _next_subcategory_sort_order(dept)
    for custom_name, entry in new_custom_entries:
        resolved_amount = _to_non_negative_decimal(
            entry.get("allocated_amount", ZERO)
        )
        if entry.get("sort_order") is not None:
            resolved_sort = entry["sort_order"]
        else:
            resolved_sort = next_custom_sort
            next_custom_sort += 10

        def _create_custom_sub(
            c_name=custom_name,
            amt=resolved_amount,
            s_order=resolved_sort,
        ):
            obj = SubcategoryBudget(
                department_budget=dept,
                subcategory_template=None,
                name=c_name,
                code="",
                allocated_amount=amt,
                is_active=True,
                sort_order=s_order,
            )
            obj.save()
            return obj

        _save_with_code_retry(
            _create_custom_sub,
            constraint_name="unique_subcat_budget_code_ci",
        )

    return get_department_budget_detail(
        production.id,
        dept.id,
        organization,
    )

@transaction.atomic
def soft_remove_subcategory_budget(
    production_id,
    department_budget_id,
    subcategory_budget_id,
    organization,
):
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Cannot remove a subcategory from an inactive department.",
            code="INACTIVE_DEPARTMENT",
        )

    sub = SubcategoryBudget.objects.filter(
        pk=subcategory_budget_id,
        department_budget=dept,
    ).first()
    if sub is None:
        raise NotFound("Subcategory budget not found.")
    if not sub.is_active:
        raise _validation_error(
            "Subcategory is already removed.",
            code="ALREADY_REMOVED",
        )

    if sub.allocated_amount > ZERO:
        raise _validation_error(
            "Set the subcategory allocation to 0.00 before removing it.",
            code="NON_ZERO_ALLOCATION",
        )

    sub.is_active = False
    sub.save(update_fields=["is_active", "updated_at"])
    return sub


@transaction.atomic
def restore_subcategory_budget(
    production_id,
    department_budget_id,
    subcategory_budget_id,
    organization,
):
    production = _lock_writable_production(production_id, organization)
    dept = DepartmentBudget.objects.filter(
        pk=department_budget_id,
        production=production,
    ).first()
    if dept is None:
        raise NotFound("Department budget not found.")
    if not dept.is_active:
        raise _validation_error(
            "Restore the parent department before restoring its subcategories.",
            code="INACTIVE_DEPARTMENT",
        )

    sub = SubcategoryBudget.objects.filter(
        pk=subcategory_budget_id,
        department_budget=dept,
    ).first()
    if sub is None:
        raise NotFound("Subcategory budget not found.")
    if sub.is_active:
        raise _validation_error(
            "Subcategory is already active.",
            code="ALREADY_ACTIVE",
        )

    return _reactivate_subcategory_instance(production, dept, sub) 