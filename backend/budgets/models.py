import re
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower, Trim


# ============================================================
# CODE GENERATION HELPERS (SHARED BY MODELS & SERVICES)
# ============================================================

def generate_budget_code(name, fallback="ITEM", max_length=90):
    """
    Convert a human-readable department name into a clean
    UPPER_SNAKE_CASE internal identifier.

    Examples:
        "Camera"         -> "CAMERA"
        "VFX Department" -> "VFX_DEPARTMENT"
        "Drone Unit"     -> "DRONE_UNIT"
        "Hair & Makeup"  -> "HAIR_MAKEUP"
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
# MODEL 1: GLOBAL BUILT-IN DEPARTMENT LIBRARY (READ-ONLY)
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


# ============================================================
# MODEL 2: PRODUCTION-SPECIFIC CUSTOM DEPARTMENT IDENTITY
# ============================================================

class ProductionCustomDepartment(models.Model):
    """
    Production-scoped custom department identity shared between Budget and
    Schedule. Creating or deactivating a custom department does not create
    or mutate DepartmentBudget allocations.
    """

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="custom_departments",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                "production",
                Lower(Trim("name")),
                name="unique_prod_custom_dept_name_ci",
            ),
            models.UniqueConstraint(
                "production",
                Lower("code"),
                name="unique_prod_custom_dept_code_ci",
            ),
            models.UniqueConstraint(
                fields=["production", "id"],
                name="unique_prod_custom_dept_id_prod",
            ),
        ]
        indexes = [
            models.Index(
                fields=["production", "is_active", "sort_order", "name"],
                name="prod_cust_dept_list_idx",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()
        self.description = (self.description or "").strip()

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            if self.production_id is not None:
                existing_qs = ProductionCustomDepartment.objects.filter(
                    production_id=self.production_id
                )
            else:
                existing_qs = ProductionCustomDepartment.objects.none()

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
            raise ValidationError({"name": "Department name is required."})

        if self.pk is not None:
            orig_prod_id = (
                ProductionCustomDepartment.objects.filter(pk=self.pk)
                .values_list("production_id", flat=True)
                .first()
            )
            if (
                orig_prod_id is not None
                and self.production_id != orig_prod_id
                and DepartmentBudget.objects.filter(
                    custom_department_id=self.pk
                ).exists()
            ):
                raise ValidationError(
                    {
                        "production": (
                            "Cannot reassign production while DepartmentBudget "
                            "records reference this custom department."
                        )
                    }
                )

        if self.is_active:
            normalized_target = self.name.strip().lower()
            builtin_collision = (
                DepartmentTemplate.objects.filter(is_active=True)
                .annotate(normalized_name=Lower(Trim("name")))
                .filter(normalized_name=normalized_target)
                .exists()
            )
            if builtin_collision:
                raise ValidationError(
                    {
                        "name": (
                            f'"{self.name}" matches an active built-in '
                            f"department template. Select it from the built-in "
                            f"library instead."
                        )
                    }
                )

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.production_id} - {self.name} ({self.code})"


# ============================================================
# MODEL 2B: PRODUCTION-SPECIFIC BUILT-IN DEPARTMENT DESCRIPTION
# ============================================================

class ProductionDepartmentDescription(models.Model):
    """
    Production-scoped description override for a global built-in
    DepartmentTemplate. Stored independently of DepartmentBudget so built-in
    departments can carry production-specific descriptions without an allocation.
    """

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="builtin_department_descriptions",
    )
    department_template = models.ForeignKey(
        DepartmentTemplate,
        on_delete=models.PROTECT,
        related_name="production_descriptions",
    )
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["production", "department_template_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["production", "department_template"],
                name="unique_prod_builtin_dept_desc",
            ),
        ]

    def _normalize_fields(self):
        self.description = (self.description or "").strip()

    def clean(self):
        super().clean()
        self._normalize_fields()

    def save(self, *args, **kwargs):
        self._normalize_fields()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.production_id} - {self.department_template_id}"


# ============================================================
# MODEL 3: PRODUCTION-SPECIFIC DEPARTMENT BUDGET ALLOCATION
# ============================================================

class DepartmentBudget(models.Model):
    """
    Financial allocation for ONE department identity within ONE Production,
    referencing either a global built-in DepartmentTemplate or a
    production-scoped ProductionCustomDepartment.

    - Built-in allocation: department_template is set, custom_department is NULL.
    - Custom allocation: custom_department is set, department_template is NULL.
    - Created only when the user explicitly saves a budget allocation.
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
    custom_department = models.ForeignKey(
        ProductionCustomDepartment,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="department_budgets",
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
                name="dept_budget_allocated_non_negative",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        department_template__isnull=False,
                        custom_department__isnull=True,
                    )
                    | Q(
                        department_template__isnull=True,
                        custom_department__isnull=False,
                    )
                ),
                name="dept_budget_single_source",
            ),
            models.UniqueConstraint(
                fields=["production", "department_template"],
                condition=Q(department_template__isnull=False),
                name="unique_dept_budget_template_per_prod",
            ),
            models.UniqueConstraint(
                fields=["production", "custom_department"],
                condition=Q(custom_department__isnull=False),
                name="unique_dept_budget_custom_per_prod",
            ),
            # Department names must be unique (case-insensitive, trimmed) within
            # the same production across both active and inactive records.
            models.UniqueConstraint(
                "production",
                Lower(Trim("name")),
                name="unique_dept_budget_name_ci",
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
        if not self.name:
            if self.custom_department_id is not None and self.custom_department:
                self.name = self.custom_department.name
            elif self.department_template_id is not None and self.department_template:
                self.name = self.department_template.name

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
            elif self.custom_department_id is not None:
                custom_code = getattr(self.custom_department, "code", None)
                if custom_code:
                    seed_source = custom_code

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

        has_template = self.department_template_id is not None
        has_custom = self.custom_department_id is not None
        if has_template == has_custom:
            raise ValidationError(
                "Select either a built-in department template or a custom "
                "department, not both or neither."
            )

        if (
            has_custom
            and self.production_id is not None
            and self.custom_department.production_id != self.production_id
        ):
            raise ValidationError(
                {
                    "custom_department": (
                        "Selected custom department does not belong to this "
                        "production."
                    )
                }
            )

        if not self.name:
            raise ValidationError({"name": "Department name is required."})

        if (
            self.allocated_amount is not None
            and self.allocated_amount < Decimal("0.00")
        ):
            raise ValidationError(
                {"allocated_amount": "Allocated amount cannot be negative."}
            )

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.production_id} - {self.name} ({self.code})"