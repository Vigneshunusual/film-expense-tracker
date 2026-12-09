import re
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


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
# MODEL 2: PRODUCTION-SPECIFIC DEPARTMENT BUDGET ALLOCATION
# ============================================================

class DepartmentBudget(models.Model):
    """
    Department selected or custom-created for ONE specific Production, storing
    its single direct allocated budget amount.

    - Built-in selection: department_template is set and code starts from template code.
    - Custom department:  department_template is NULL and code is auto-generated from name.
    - Custom departments belong strictly to this production and never modify templates.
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
    description = models.TextField(blank=True, default="")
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
        self.description = (self.description or "").strip()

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