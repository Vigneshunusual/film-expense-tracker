import re
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Sum
from django.db.models.functions import Lower


# ============================================================
# CODE GENERATION HELPERS (SHARED BY MODELS & SERVICES)
# ============================================================

def generate_budget_code(name, fallback="ITEM", max_length=90):
    """
    Convert a human-readable department or subcategory name into a clean
    UPPER_SNAKE_CASE internal identifier.

    Examples:
        "Camera"                   -> "CAMERA"
        "VFX Department"           -> "VFX_DEPARTMENT"
        "Drone Camera Hire"        -> "DRONE_CAMERA_HIRE"
        "Special Equipment Rental" -> "SPECIAL_EQUIPMENT_RENTAL"
    """
    cleaned = re.sub(r"[^A-Z0-9]+", "_", (name or "").strip().upper()).strip("_")
    if not cleaned:
        cleaned = fallback.strip().upper() or "ITEM"
    return cleaned[:max_length].rstrip("_") or fallback[:max_length]


def build_unique_budget_code(
    base_name,
    existing_codes_qs,
    fallback="ITEM",
    max_length=100,
):
    """
    Build a unique UPPER_SNAKE_CASE code inside the given queryset scope.
    If the base code already exists, append _2, _3, etc.
    """
    # Reserve space for numeric collision suffixes such as "_2", "_10", etc.
    base_code = generate_budget_code(
        base_name,
        fallback=fallback,
        max_length=max_length - 10,
    )
    existing_codes = {
        code.strip().upper()
        for code in existing_codes_qs.values_list("code", flat=True)
        if code and code.strip()
    }

    if base_code not in existing_codes:
        return base_code

    counter = 2
    while True:
        suffix = f"_{counter}"
        allowed_base_len = max_length - len(suffix)
        trimmed_base = (
            base_code[:allowed_base_len].rstrip("_")
            or fallback[:allowed_base_len]
        )
        candidate = f"{trimmed_base}{suffix}"
        if candidate not in existing_codes:
            return candidate
        counter += 1


# ============================================================
# SHARED BUILT-IN TEMPLATE MODELS (READ-ONLY TO CUSTOMERS)
# ============================================================

class DepartmentTemplate(models.Model):
    """
    Shared built-in film production departments (e.g. Camera, Lighting, Food).
    Available to all productions; customers cannot edit or delete these records.
    """

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="unique_department_template_name_ci",
            ),
            models.UniqueConstraint(
                Lower("code"),
                name="unique_dept_template_code_ci",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        # Keep an existing code stable even if the display name is edited later.
        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            existing_qs = DepartmentTemplate.objects.all()
            if self.pk:
                existing_qs = existing_qs.exclude(pk=self.pk)
            self.code = build_unique_budget_code(
                self.name,
                existing_qs,
                fallback="DEPARTMENT",
            )

    def clean(self):
        super().clean()
        self._normalize_fields()
        if not self.name:
            raise ValidationError({"name": "Department template name is required."})

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.code})"


class DepartmentSubcategoryTemplate(models.Model):
    """
    Shared built-in subcategories belonging to a DepartmentTemplate
    (e.g. Camera Hire, Camera Batta under Camera).
    """

    department_template = models.ForeignKey(
        DepartmentTemplate,
        on_delete=models.PROTECT,
        related_name="subcategory_templates",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                "department_template",
                Lower("code"),
                name="unique_subcat_tmpl_code_ci_per_dept",
            ),
            models.UniqueConstraint(
                "department_template",
                Lower("name"),
                name="unique_subcat_template_name_per_dept",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            if self.department_template_id is not None:
                existing_qs = DepartmentSubcategoryTemplate.objects.filter(
                    department_template_id=self.department_template_id
                )
            else:
                existing_qs = DepartmentSubcategoryTemplate.objects.none()

            if self.pk:
                existing_qs = existing_qs.exclude(pk=self.pk)

            self.code = build_unique_budget_code(
                self.name,
                existing_qs,
                fallback="SUBCATEGORY",
            )

    def clean(self):
        super().clean()
        self._normalize_fields()
        if not self.name:
            raise ValidationError({"name": "Subcategory template name is required."})

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.department_template.name} - {self.name}"


# ============================================================
# PRODUCTION-SPECIFIC BUDGET MODELS (INDEPENDENT PER MOVIE)
# ============================================================

class DepartmentBudget(models.Model):
    """
    Department selected or custom-created for ONE specific Production.

    - Built-in selection: department_template is set and code starts from the template code.
    - Custom department:  department_template is NULL and code is auto-generated from name.
    - Custom departments never modify templates or appear automatically in other productions.

    There is NO separate stored department allocation column: the department
    total is calculated dynamically from its active SubcategoryBudget records.
    """

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="department_budgets",
    )
    department_template = models.ForeignKey(
        DepartmentTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="department_budgets",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            # Same built-in template can appear only once as active per production.
            models.UniqueConstraint(
                fields=["production", "department_template"],
                condition=Q(
                    is_active=True,
                    department_template__isnull=False,
                ),
                name="unique_active_dept_budget_template",
            ),
            # Active department names must be unique (case-insensitive) within
            # the same production (prevents duplicate custom or renamed items).
            models.UniqueConstraint(
                "production",
                Lower("name"),
                condition=Q(is_active=True),
                name="unique_active_dept_budget_name",
            ),
            # Internal codes stay unique per production across both active and
            # soft-removed rows so history and restores never collide.
            models.UniqueConstraint(
                "production",
                Lower("code"),
                name="unique_dept_budget_code_ci",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        # Generate code only once on initial creation; keep it stable across renames.
        if self.code:
            self.code = self.code.strip().upper()
        else:
            seed_source = self.name
            if self.department_template_id is not None:
                template_code = getattr(self.department_template, "code", None)
                if template_code:
                    seed_source = template_code

            if seed_source:
                if self.production_id is not None:
                    existing_qs = DepartmentBudget.objects.filter(
                        production_id=self.production_id
                    )
                else:
                    existing_qs = DepartmentBudget.objects.none()

                if self.pk:
                    existing_qs = existing_qs.exclude(pk=self.pk)

                self.code = build_unique_budget_code(
                    seed_source,
                    existing_qs,
                    fallback="DEPARTMENT",
                )

    def clean(self):
        super().clean()
        self._normalize_fields()
        if not self.name:
            raise ValidationError({"name": "Department name is required."})

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        super().save(*args, **kwargs)

    @property
    def allocated_amount(self):
        """
        Return the department's total allocated amount derived from its
        active SubcategoryBudget records.

        Note: List API queries should annotate totals using a distinct field
        name (such as total_allocated) in the service/view layer to avoid N+1 queries.
        """
        if not self.pk:
            return Decimal("0.00")

        total = self.subcategory_budgets.filter(is_active=True).aggregate(
            total=Sum("allocated_amount")
        )["total"]
        return total if total is not None else Decimal("0.00")

    def __str__(self):
        return f"{self.production_id} - {self.name} ({self.code})"


class SubcategoryBudget(models.Model):
    """
    Subcategory selected or custom-created under a DepartmentBudget, holding
    the actual allocated budget amount.

    - Built-in subcategory: subcategory_template is set and code starts from the template code.
    - Custom subcategory:   subcategory_template is NULL and code is auto-generated from name.
    """

    department_budget = models.ForeignKey(
        DepartmentBudget,
        on_delete=models.PROTECT,
        related_name="subcategory_budgets",
    )
    subcategory_template = models.ForeignKey(
        DepartmentSubcategoryTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="subcategory_budgets",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    allocated_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(allocated_amount__gte=0),
                name="subcat_budget_allocated_non_negative",
            ),
            models.UniqueConstraint(
                fields=["department_budget", "subcategory_template"],
                condition=Q(
                    is_active=True,
                    subcategory_template__isnull=False,
                ),
                name="unique_active_subcat_budget_template",
            ),
            models.UniqueConstraint(
                "department_budget",
                Lower("name"),
                condition=Q(is_active=True),
                name="unique_active_subcat_budget_name",
            ),
            models.UniqueConstraint(
                "department_budget",
                Lower("code"),
                name="unique_subcat_budget_code_ci",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        # Generate code only once on initial creation; keep it stable across renames.
        if self.code:
            self.code = self.code.strip().upper()
        else:
            seed_source = self.name
            if self.subcategory_template_id is not None:
                template_code = getattr(self.subcategory_template, "code", None)
                if template_code:
                    seed_source = template_code

            if seed_source:
                if self.department_budget_id is not None:
                    existing_qs = SubcategoryBudget.objects.filter(
                        department_budget_id=self.department_budget_id
                    )
                else:
                    existing_qs = SubcategoryBudget.objects.none()

                if self.pk:
                    existing_qs = existing_qs.exclude(pk=self.pk)

                self.code = build_unique_budget_code(
                    seed_source,
                    existing_qs,
                    fallback="SUBCATEGORY",
                )

    def clean(self):
        super().clean()
        self._normalize_fields()

        if not self.name:
            raise ValidationError({"name": "Subcategory name is required."})

        if (
            self.allocated_amount is not None
            and self.allocated_amount < Decimal("0.00")
        ):
            raise ValidationError(
                {"allocated_amount": "Allocated amount cannot be negative."}
            )

        # Enforced here for full_clean()/Admin and also enforced in
        # budget services/serializers because save() does not call clean().
        if (
            self.subcategory_template_id is not None
            and self.department_budget_id is not None
        ):
            parent_template_id = self.department_budget.department_template_id
            if parent_template_id is None:
                raise ValidationError(
                    "Custom departments cannot use built-in subcategory templates."
                )
            if (
                parent_template_id
                != self.subcategory_template.department_template_id
            ):
                raise ValidationError(
                    "Subcategory template does not belong to this department's "
                    "built-in template."
                )

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.department_budget} -> {self.name} ({self.code})"