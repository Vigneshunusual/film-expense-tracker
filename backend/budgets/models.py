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
# MODEL 2: PRODUCTION-SPECIFIC DEPARTMENT IDENTITY & DESCRIPTION
# ============================================================

class ProductionCustomDepartment(models.Model):
    """
    Production-scoped department identity and description customization,
    shared across Budget and Schedule without requiring a financial allocation:
    - Built-in link (department_template set): links to global DepartmentTemplate
      and stores a production-specific description override (blank = use template default).
    - Custom department (department_template NULL): stores production-custom name,
      code, optional description, active/inactive status, and sort order.
    """

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="custom_departments",
    )
    department_template = models.ForeignKey(
        DepartmentTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="production_custom_departments",
    )
    name = models.CharField(max_length=150, blank=True, default="")
    code = models.CharField(max_length=100, blank=True, default="")
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["production", "department_template"],
                condition=Q(department_template__isnull=False),
                name="unique_prod_dept_template_per_prod",
            ),
            models.UniqueConstraint(
                "production",
                Lower(Trim("name")),
                condition=Q(department_template__isnull=True),
                name="unique_prod_custom_dept_name_ci",
            ),
            models.UniqueConstraint(
                "production",
                Lower("code"),
                condition=Q(department_template__isnull=True),
                name="unique_prod_custom_dept_code_ci",
            ),
            models.UniqueConstraint(
                fields=["production", "id"],
                name="unique_prod_custom_dept_id_prod",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        department_template__isnull=False,
                        name="",
                        code="",
                    )
                    | Q(
                        department_template__isnull=True,
                        name__regex=r"\S",
                    )
                ),
                name="prod_custom_dept_valid_identity",
            ),
        ]
        indexes = [
            models.Index(
                fields=["production", "is_active", "sort_order", "name"],
                name="prod_cust_dept_list_idx",
            ),
        ]

    @property
    def is_custom(self):
        return self.department_template_id is None

    @property
    def is_builtin(self):
        return self.department_template_id is not None

    @property
    def effective_name(self):
        if (
            self.department_template_id is not None
            and self.department_template is not None
        ):
            return self.department_template.name
        return self.name

    @property
    def effective_code(self):
        if (
            self.department_template_id is not None
            and self.department_template is not None
        ):
            return self.department_template.code
        return self.code

    @property
    def effective_description(self):
        cleaned = (self.description or "").strip()
        if self.department_template_id is not None:
            if cleaned:
                return cleaned
            if self.department_template is not None:
                return (self.department_template.description or "").strip()
            return ""
        return cleaned

    def _normalize_fields(self):
        self.description = (self.description or "").strip()

        if self.department_template_id is not None:
            # Built-in identities keep identity name/code solely in DepartmentTemplate.
            self.name = ""
            self.code = ""
            return

        if self.name:
            self.name = self.name.strip()

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            if self.production_id is not None:
                existing_qs = ProductionCustomDepartment.objects.filter(
                    production_id=self.production_id,
                    department_template__isnull=True,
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

        if self.production_id is None:
            raise ValidationError({"production": "Production is required."})

        if self.department_template_id is None and not self.name:
            raise ValidationError({"name": "Department name is required."})

        if self.pk is not None:
            orig_row = (
                ProductionCustomDepartment.objects.filter(pk=self.pk)
                .values_list("production_id", "department_template_id")
                .first()
            )
            if orig_row is not None:
                orig_prod_id, orig_tmpl_id = orig_row
                if (orig_tmpl_id is None) != (self.department_template_id is None):
                    raise ValidationError(
                        {
                            "department_template": (
                                "Cannot switch between built-in and custom department "
                                "identity types after creation."
                            )
                        }
                    )
                if (
                    self.production_id != orig_prod_id
                    and DepartmentBudget.objects.filter(
                        custom_department_id=self.pk
                    ).exists()
                ):
                    raise ValidationError(
                        {
                            "production": (
                                "Cannot reassign production while DepartmentBudget "
                                "records reference this department."
                            )
                        }
                    )

        if self.department_template_id is None and self.is_active:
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
        if update_fields is not None:
            extra_fields = set()
            if self.department_template_id is None and not had_code and self.code:
                extra_fields.add("code")
            elif self.department_template_id is not None:
                extra_fields.update({"name", "code"})
            if extra_fields:
                kwargs["update_fields"] = list(set(update_fields) | extra_fields)

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.production_id} - {self.effective_name} ({self.effective_code})"


# ============================================================
# MODEL 3: PRODUCTION-SPECIFIC DEPARTMENT BUDGET ALLOCATION
# ============================================================

class DepartmentBudget(models.Model):
    """
    Financial allocation for ONE department identity (ProductionCustomDepartment)
    within ONE Production.

    - Identity, template link, name, code, and descriptions belong to
      ProductionCustomDepartment / DepartmentTemplate, never duplicated here.
    - Created only when the user explicitly saves a budget allocation.
    """

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="department_budgets",
    )
    custom_department = models.ForeignKey(
        ProductionCustomDepartment,
        on_delete=models.PROTECT,
        related_name="department_budgets",
    )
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
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(allocated_amount__gte=0),
                name="dept_budget_allocated_non_negative",
            ),
            models.UniqueConstraint(
                fields=["production", "custom_department"],
                name="unique_dept_budget_custom_per_prod",
            ),
        ]

    @property
    def department_template(self):
        if self.custom_department_id is not None and self.custom_department:
            return self.custom_department.department_template
        return None

    @property
    def department_template_id(self):
        if self.custom_department_id is not None and self.custom_department:
            return self.custom_department.department_template_id
        return None

    @property
    def is_custom(self):
        return self.department_template_id is None

    @property
    def name(self):
        if self.custom_department_id is not None and self.custom_department:
            return self.custom_department.effective_name
        return ""

    @property
    def code(self):
        if self.custom_department_id is not None and self.custom_department:
            return self.custom_department.effective_code
        return ""

    @property
    def effective_description(self):
        if self.custom_department_id is not None and self.custom_department:
            return self.custom_department.effective_description
        return ""

    def clean(self):
        super().clean()

        if self.custom_department_id is None:
            raise ValidationError(
                {"custom_department": "A production department identity is required."}
            )

        if (
            self.production_id is not None
            and self.custom_department.production_id != self.production_id
        ):
            raise ValidationError(
                {
                    "custom_department": (
                        "Selected department does not belong to this production."
                    )
                }
            )

        if (
            self.allocated_amount is not None
            and self.allocated_amount < Decimal("0.00")
        ):
            raise ValidationError(
                {"allocated_amount": "Allocated amount cannot be negative."}
            )

    def __str__(self):
        return f"{self.production_id} - {self.name} ({self.code})"