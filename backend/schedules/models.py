from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models        #Used to create Django database models.
from django.db.models import F, Q  #Creates database conditions.
from django.db.models.functions import Lower, Trim

from budgets.models import build_unique_budget_code


def _require_text(value, field_name, label):
    """Reject required text that is empty after whitespace normalization."""
    if not (value or "").strip():
        raise ValidationError({field_name: f"{label} is required."})


class ScheduleSubcategoryLayoutType(models.TextChoices):
    AUTO = "AUTO", "Auto"
    HIRE = "HIRE", "Hire (Equipment)"
    BATTA = "BATTA", "Batta (Person)"
    STANDARD = "STANDARD", "Standard"


_BUILTIN_HIRE_SUBCATEGORY_KEYWORDS = (
    "hire",
    "rental",
    "lens",
    "grip",
    "dolly",
    "crane",
    "drone",
    "track",
    "trolley",
    "walkie",
    "cart",
)


def resolve_subcategory_layout(
    *,
    layout_type=ScheduleSubcategoryLayoutType.AUTO,
    custom_subcategory_layout=None,
    name="",
    code="",
    is_template=False,
):
    """
    Resolve effective Screen 4 layout (HIRE, BATTA, STANDARD) consistently:
    1. Explicit shooting-day layout override (HIRE / BATTA / STANDARD) takes priority.
    2. Saved production custom subcategory layout takes priority over inference.
    3. Built-in templates retain Hire/Batta classification and classify general items as STANDARD.
    4. Any unclassified subcategory defaults safely to STANDARD (never silent HIRE).
    """
    explicit_layouts = {
        ScheduleSubcategoryLayoutType.HIRE,
        ScheduleSubcategoryLayoutType.BATTA,
        ScheduleSubcategoryLayoutType.STANDARD,
    }
    if layout_type in explicit_layouts:
        return layout_type

    if custom_subcategory_layout in explicit_layouts:
        return custom_subcategory_layout

    name_lower = (name or "").strip().lower()
    code_lower = (code or "").strip().lower()

    if "batta" in name_lower or "batta" in code_lower:
        return ScheduleSubcategoryLayoutType.BATTA

    if is_template:
        if any(
            kw in name_lower or kw in code_lower
            for kw in _BUILTIN_HIRE_SUBCATEGORY_KEYWORDS
        ):
            return ScheduleSubcategoryLayoutType.HIRE
        return ScheduleSubcategoryLayoutType.STANDARD

    if "hire" in name_lower or "hire" in code_lower:
        return ScheduleSubcategoryLayoutType.HIRE

    return ScheduleSubcategoryLayoutType.STANDARD


# ============================================================
# GLOBAL SCHEDULE SUBCATEGORY LIBRARY (READ-ONLY)
# ============================================================

class ScheduleSubcategoryTemplate(models.Model):
    # """
    # Global built-in subcategory library owned by the Schedule module and
    # linked to budgets.DepartmentTemplate (e.g., Camera -> Camera Hire, Camera Batta).
    # """

    department_template = models.ForeignKey(
        "budgets.DepartmentTemplate",
        on_delete=models.PROTECT,
        related_name="schedule_subcategory_templates",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    default_unit = models.CharField(max_length=40, blank=True, default="")
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["department_template_id", "sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                "department_template",
                Lower(Trim("name")),
                name="unique_sched_subcat_tmpl_name_ci",
            ),
            models.UniqueConstraint(
                "department_template",
                Lower("code"),
                name="unique_sched_subcat_tmpl_code_ci",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()
        self.default_unit = (self.default_unit or "").strip()
        self.description = (self.description or "").strip()

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            if self.department_template_id is not None:
                existing_qs = ScheduleSubcategoryTemplate.objects.filter(
                    department_template_id=self.department_template_id
                )
            else:
                existing_qs = ScheduleSubcategoryTemplate.objects.none()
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
        return f"{self.department_template_id} - {self.name} ({self.code})"

    @property
    def effective_layout(self):
        return resolve_subcategory_layout(
            layout_type=ScheduleSubcategoryLayoutType.AUTO,
            name=self.name,
            code=self.code,
            is_template=True,
        )


# ============================================================
# SCHEDULE & SHOOTING DAYS
# ============================================================

class Schedule(models.Model):
    """
    Independent shooting block within a Production (e.g., Schedule 1, Schedule 2).
    Date ranges are derived dynamically from assigned ShootingDay.shoot_date values.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        ARCHIVED = "ARCHIVED", "Archived"

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="schedules",
    )
    schedule_number = models.PositiveIntegerField()
    name = models.CharField(max_length=150)
    start_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_schedules",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_schedules",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["schedule_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["production", "schedule_number"],
                name="unique_schedule_number_per_production",
            ),
            models.UniqueConstraint(
                "production",
                Lower(Trim("name")),
                name="unique_schedule_name_ci",
            ),
            models.CheckConstraint(
                condition=Q(schedule_number__gte=1),
                name="schedule_number_gte_1",
            ),
        ]
        indexes = [
            models.Index(
                fields=["production", "status", "-updated_at"],
                name="sched_prod_status_upd_idx",
            ),
        ]

    def clean(self):
        super().clean()
        if self.name:
            self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Schedule name is required."})

    def save(self, *args, **kwargs):
        if self.name:
            self.name = self.name.strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.production_id} - {self.name} (#{self.schedule_number})"


class ShootingDay(models.Model):
    """
    Single shooting day belonging to a Schedule. Anchors both optional Shooting
    Information and Department Estimates. shoot_date is always optional (NULL initially).
    """

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.PROTECT,
        related_name="shooting_days",
    )
    day_number = models.PositiveIntegerField()
    is_extension = models.BooleanField(default=False)
    shoot_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "day_number"],
                name="unique_shooting_day_number_per_schedule",
            ),
            models.CheckConstraint(
                condition=Q(day_number__gte=1),
                name="shooting_day_number_gte_1",
            ),
        ]

    def __str__(self):
        return f"Schedule {self.schedule_id} - Day {self.day_number}"


# ============================================================
# SHOOTING INFORMATION DOMAIN (OPTIONAL, ZERO FINANCIAL EFFECT)
# ============================================================

class ShootingDayCallSheet(models.Model):
    """
    Optional call-sheet instructions and production requirements for a ShootingDay.
    Contains zero financial fields.
    """

    shooting_day = models.OneToOneField(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="call_sheet",
    )
    call_time_label = models.CharField(max_length=80, blank=True, default="")
    special_makeup = models.TextField(blank=True, default="")
    juniors_note = models.TextField(blank=True, default="")
    rental_costumes_note = models.TextField(blank=True, default="")
    special_props = models.TextField(blank=True, default="")
    action_vehicles = models.TextField(blank=True, default="")
    passing_vehicles = models.TextField(blank=True, default="")
    stunt_requirements = models.TextField(blank=True, default="")
    remarks = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Call Sheet - Day {self.shooting_day_id}"


class ShootingDayLocation(models.Model):
    """Optional shooting location planned for a ShootingDay."""

    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="locations",
    )
    location_name = models.CharField(max_length=200)
    address_or_notes = models.TextField(blank=True, default="")
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                "shooting_day",
                Lower(Trim("location_name")),
                name="unique_shooting_day_location_ci",
            ),
        ]

    def clean(self):
        super().clean()
        self.location_name = (self.location_name or "").strip()
        self.address_or_notes = (self.address_or_notes or "").strip()
        _require_text(self.location_name, "location_name", "Location name")

    def save(self, *args, **kwargs):
        self.location_name = (self.location_name or "").strip()
        self.address_or_notes = (self.address_or_notes or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.shooting_day_id} - {self.location_name}"


class ShootingDayScene(models.Model):
    """Optional planned scenes for a ShootingDay."""

    class TimeOfDay(models.TextChoices):
        DAY = "DAY", "Day"
        NIGHT = "NIGHT", "Night"
        MORNING = "MORNING", "Morning"
        EVENING = "EVENING", "Evening"

    class SceneStatus(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        SHOT = "SHOT", "Shot"
        PARTIAL = "PARTIAL", "Partial"
        DEFERRED = "DEFERRED", "Deferred"

    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="scenes",
    )
    location = models.ForeignKey(
        ShootingDayLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scenes",
    )
    setup_label = models.CharField(max_length=200, blank=True, default="")
    scene_number = models.CharField(max_length=50)
    time_of_day = models.CharField(
        max_length=20,
        choices=TimeOfDay.choices,
        default=TimeOfDay.DAY,
    )
    scene_description = models.TextField(blank=True, default="")
    shoot_timing = models.CharField(max_length=80, blank=True, default="")
    characters_text = models.TextField(blank=True, default="")
    scene_status = models.CharField(
        max_length=20,
        choices=SceneStatus.choices,
        default=SceneStatus.PLANNED,
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        indexes = [
            models.Index(
                fields=["shooting_day", "sort_order"],
                name="sched_scene_day_sort_idx",
            ),
        ]

    def clean(self):
        super().clean()
        self.scene_number = (self.scene_number or "").strip()
        if self.scene_number:
            _require_text(self.scene_number, "scene_number", "Scene number")
        if self.location_id and self.shooting_day_id:
            if self.location.shooting_day_id != self.shooting_day_id:
                raise ValidationError({
                    "location": "Selected location must belong to the same shooting day as the scene."
                })

    def save(self, *args, **kwargs):
        self.scene_number = (self.scene_number or "").strip()
        self.setup_label = (self.setup_label or "").strip()
        self.scene_description = (self.scene_description or "").strip()
        self.shoot_timing = (self.shoot_timing or "").strip()
        self.characters_text = (self.characters_text or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Day {self.shooting_day_id} - Scene {self.scene_number}"


class ShootingDayArtist(models.Model):
    """Optional primary and other artists scheduled for a ShootingDay."""

    class ArtistCategory(models.TextChoices):
        PRIMARY = "PRIMARY", "Primary Artist"
        OTHER = "OTHER", "Other Artist"

    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="artists",
    )
    artist_name = models.CharField(max_length=150)
    artist_category = models.CharField(
        max_length=20,
        choices=ArtistCategory.choices,
        default=ArtistCategory.PRIMARY,
    )
    character_name = models.CharField(max_length=150, blank=True, default="")
    makeup_time = models.CharField(max_length=40, blank=True, default="")
    on_set_time = models.CharField(max_length=40, blank=True, default="")
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["artist_category", "sort_order", "id"]
        indexes = [
            models.Index(
                fields=["shooting_day", "artist_category", "sort_order"],
                name="sched_artist_day_cat_idx",
            ),
        ]

    def clean(self):
        super().clean()
        self.artist_name = (self.artist_name or "").strip()
        _require_text(self.artist_name, "artist_name", "Artist name")

    def save(self, *args, **kwargs):
        self.artist_name = (self.artist_name or "").strip()
        self.character_name = (self.character_name or "").strip()
        self.makeup_time = (self.makeup_time or "").strip()
        self.on_set_time = (self.on_set_time or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.shooting_day_id} - {self.artist_name}"


class ShootingDayEquipmentRequirement(models.Model):
    """Optional planned equipment notes for a ShootingDay (no rental cost)."""

    class EquipmentType(models.TextChoices):
        CAMERA = "CAMERA", "Camera"
        LENS = "LENS", "Lens"
        SPECIAL_EQUIPMENT = "SPECIAL_EQUIPMENT", "Special Equipment"
        LIGHTING = "LIGHTING", "Lighting"
        SOUND = "SOUND", "Sound"
        OTHER = "OTHER", "Other"

    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="equipment_requirements",
    )
    equipment_type = models.CharField(
        max_length=30,
        choices=EquipmentType.choices,
        default=EquipmentType.CAMERA,
    )
    equipment_name = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(default=1)
    notes = models.CharField(max_length=255, blank=True, default="")
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def clean(self):
        super().clean()
        self.equipment_name = (self.equipment_name or "").strip()
        _require_text(self.equipment_name, "equipment_name", "Equipment name")

    def save(self, *args, **kwargs):
        self.equipment_name = (self.equipment_name or "").strip()
        self.notes = (self.notes or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.shooting_day_id} - {self.equipment_name}"


# ============================================================
# DEPARTMENT ESTIMATES, SHARED COSTS & REVISIONS
# ============================================================

class ScheduleDayDepartment(models.Model):
    """
    Department selected for a specific ShootingDay.

    References ProductionCustomDepartment directly.
    Schedule usage does not require a DepartmentBudget allocation.
    """

    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="day_departments",
    )
    production_department = models.ForeignKey(
        "budgets.ProductionCustomDepartment",
        on_delete=models.PROTECT,
        related_name="schedule_day_departments",
       
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["shooting_day", "production_department"],
                name="unique_sched_day_prod_dept",
            ),
            models.UniqueConstraint(
                "shooting_day",
                Lower(Trim("name")),
                name="unique_sched_day_dept_name_ci",
            ),
            models.UniqueConstraint(
                "shooting_day",
                Lower("code"),
                name="unique_sched_day_dept_code_ci",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        self.notes = (self.notes or "").strip()

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            existing_qs = ScheduleDayDepartment.objects.filter(
                shooting_day_id=self.shooting_day_id
            ) if self.shooting_day_id else ScheduleDayDepartment.objects.none()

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

        if not self.shooting_day_id:
            raise ValidationError({
                "shooting_day": "A shooting day is required."
            })

        if not self.production_department_id:
            raise ValidationError({
                "production_department": "A production department is required."
            })

        if not self.shooting_day.schedule_id:
            raise ValidationError({
                "shooting_day": "Shooting day must belong to a schedule."
            })

        if (
            self.production_department.production_id
            != self.shooting_day.schedule.production_id
        ):
            raise ValidationError({
                "production_department": (
                    "Selected department does not belong to this schedule's production."
                )
            })

        if not self.name:
            raise ValidationError({
                "name": "Department name is required."
            })

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Day {self.shooting_day_id} - {self.name}"

class ScheduleCustomSubcategory(models.Model):
    """
    Production-scoped reusable custom subcategory belonging to a
    ProductionCustomDepartment identity.

    Shared across Budget and Schedule department identities.
    Does not require a Budget allocation.
    """

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="schedule_custom_subcategories",
    )
    production_department = models.ForeignKey(
        "budgets.ProductionCustomDepartment",
        on_delete=models.PROTECT,
        related_name="schedule_custom_subcategories",
        \
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    layout_type = models.CharField(
        max_length=20,
        choices=ScheduleSubcategoryLayoutType.choices,
        default=ScheduleSubcategoryLayoutType.STANDARD,
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_schedule_custom_subcategories",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name", "id"]
        constraints = [
            models.UniqueConstraint(
                "production",
                "production_department",
                Lower(Trim("name")),
                name="unique_sched_custom_subcat_name_ci",
            ),
            models.UniqueConstraint(
                "production",
                "production_department",
                Lower("code"),
                name="unique_sched_custom_subcat_code_ci",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "production",
                    "production_department",
                    "is_active",
                ],
                name="sched_csub_prod_dept_act_idx",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        if not self.layout_type:
            self.layout_type = ScheduleSubcategoryLayoutType.STANDARD

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            if self.production_id and self.production_department_id:
                existing_qs = ScheduleCustomSubcategory.objects.filter(
                    production_id=self.production_id,
                    production_department_id=self.production_department_id,
                )
            else:
                existing_qs = ScheduleCustomSubcategory.objects.none()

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
            raise ValidationError({
            "name": "Custom subcategory name is required."
        })

        if not self.production_id:
            raise ValidationError({
            "production": "A production is required."
        })

        if not self.production_department_id:
            raise ValidationError({
            "production_department": "A production department is required."
        })

        if (
            self.production_department.production_id
            != self.production_id
    ):
            raise ValidationError({
            "production_department": (
                "Selected department does not belong to this production."
            )
        })

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.production_id} - "
            f"{self.production_department_id} - {self.name}"
        )

    @property
    def effective_layout(self):
        return resolve_subcategory_layout(
            layout_type=self.layout_type,
            name=self.name,
            code=self.code,
            is_template=False,
        )

class ScheduleSubcategory(models.Model):
    """
    Subcategory explicitly selected for a specific ScheduleDayDepartment.

    References either a global built-in subcategory template or a
    production-level custom subcategory, and stores optional per-day layout
    override (Hire, Batta, or Standard) and persistent custom field definitions.
    """

    LayoutType = ScheduleSubcategoryLayoutType

    day_department = models.ForeignKey(
        ScheduleDayDepartment,
        on_delete=models.CASCADE,
        related_name="subcategories",
    )
    subcategory_template = models.ForeignKey(
        ScheduleSubcategoryTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="schedule_subcategories",
    )
    custom_subcategory = models.ForeignKey(
        ScheduleCustomSubcategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="schedule_subcategories",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=100, blank=True)
    layout_type = models.CharField(
        max_length=20,
        choices=LayoutType.choices,
        default=LayoutType.AUTO,
    )
    custom_fields = models.JSONField(default=list, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def effective_layout(self):
        if self.custom_subcategory_id is not None:
            csub = self.custom_subcategory
            return resolve_subcategory_layout(
                layout_type=self.layout_type,
                custom_subcategory_layout=csub.layout_type if csub else None,
                name=self.name,
                code=self.code,
                is_template=False,
            )
        tmpl = (
            self.subcategory_template
            if self.subcategory_template_id is not None
            else None
        )
        return resolve_subcategory_layout(
            layout_type=self.layout_type,
            name=self.name,
            code=(tmpl.code if tmpl else self.code),
            is_template=self.subcategory_template_id is not None,
        )

    class Meta:
        ordering = ["sort_order", "name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        subcategory_template__isnull=False,
                        custom_subcategory__isnull=True,
                    )
                    | Q(
                        subcategory_template__isnull=True,
                        custom_subcategory__isnull=False,
                    )
                ),
                name="sched_subcat_single_source",
            ),
            models.UniqueConstraint(
                fields=["day_department", "subcategory_template"],
                condition=Q(subcategory_template__isnull=False),
                name="unique_sched_subcat_template",
            ),
            models.UniqueConstraint(
                fields=["day_department", "custom_subcategory"],
                condition=Q(custom_subcategory__isnull=False),
                name="unique_sched_subcat_custom",
            ),
            models.UniqueConstraint(
                "day_department",
                Lower(Trim("name")),
                name="unique_sched_subcat_name_ci",
            ),
            models.UniqueConstraint(
                "day_department",
                Lower("code"),
                name="unique_sched_subcat_code_ci",
            ),
        ]

    def _normalize_fields(self):
        if self.name:
            self.name = self.name.strip()

        if not self.layout_type:
            self.layout_type = ScheduleSubcategoryLayoutType.STANDARD

        if self.code:
            self.code = self.code.strip().upper()
        elif self.name:
            if self.day_department_id:
                existing_qs = ScheduleSubcategory.objects.filter(
                    day_department_id=self.day_department_id
                )
            else:
                existing_qs = ScheduleSubcategory.objects.none()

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

        has_tmpl = self.subcategory_template_id is not None
        has_custom = self.custom_subcategory_id is not None

        if has_tmpl == has_custom:
            raise ValidationError(
                "Provide either subcategory_template or custom_subcategory, not both."
            )

        if not self.day_department_id:
            raise ValidationError({
                "day_department": "A schedule day department is required."
            })

        production_department = (
            self.day_department.production_department
        )

        schedule_prod_id = (
            self.day_department.shooting_day.schedule.production_id
        )

        if production_department.production_id != schedule_prod_id:
            raise ValidationError({
                "day_department": (
                    "Selected day department belongs to a different production."
                )
            })

        if has_tmpl:
            if production_department.department_template_id is None:
                raise ValidationError({
                    "subcategory_template": (
                        "Built-in subcategory templates cannot be used "
                        "on a custom department."
                    )
                })

            if (
                self.subcategory_template.department_template_id
                != production_department.department_template_id
            ):
                raise ValidationError({
                    "subcategory_template": (
                        "Selected subcategory template does not belong "
                        "to the selected department."
                    )
                })

        else:
            custom_subcategory = self.custom_subcategory

            if custom_subcategory.production_id != schedule_prod_id:
                raise ValidationError({
                    "custom_subcategory": (
                        "Selected custom subcategory belongs to a different production."
                    )
                })

            if (
                custom_subcategory.production_department_id
                != production_department.id
            ):
                raise ValidationError({
                    "custom_subcategory": (
                        "Selected custom subcategory does not belong "
                        "to this department."
                    )
                })

        if not self.name:
            raise ValidationError({
                "name": "Subcategory name is required."
            })

    def save(self, *args, **kwargs):
        had_code = bool(self.code and self.code.strip())
        self._normalize_fields()

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not had_code and self.code:
            kwargs["update_fields"] = list(set(update_fields) | {"code"})

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.day_department_id} - {self.name}"
    

class ScheduleSharedCost(models.Model):
    """
    Represents a multi-day cost within a Schedule.

    Department identity is independent of Budget allocation.
    """

    class AllocationMethod(models.TextChoices):
        EQUAL_SPLIT = "EQUAL_SPLIT", "Equal Split"
        CUSTOM = "CUSTOM", "Custom Allocation"

    class PricingMethod(models.TextChoices):
        TOTAL_PACKAGE = "TOTAL_PACKAGE", "Total Package Amount"
        PER_SHOOTING_DAY = "PER_SHOOTING_DAY", "Per Shooting Day"
        PER_RENTAL_DAY = "PER_RENTAL_DAY", "Per Rental Day"
        QUANTITY_RATE = "QUANTITY_RATE", "Quantity × Rate"

    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.CASCADE,
        related_name="shared_costs",
    )
    production_department = models.ForeignKey(
        "budgets.ProductionCustomDepartment",
        on_delete=models.PROTECT,
        related_name="schedule_shared_costs",
        
    )
    subcategory_template = models.ForeignKey(
        ScheduleSubcategoryTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="schedule_shared_costs",
    )
    custom_subcategory = models.ForeignKey(
        ScheduleCustomSubcategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="schedule_shared_costs",
    )
    title = models.CharField(max_length=200)
    pricing_method = models.CharField(
        max_length=25,
        choices=PricingMethod.choices,
        default=PricingMethod.TOTAL_PACKAGE,
    )
    rate_per_unit = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    chargeable_days = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    unit = models.CharField(max_length=40, blank=True, default="")
    base_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    additions_total = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    deductions_total = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    total_amount = models.DecimalField(max_digits=18, decimal_places=2)
    custom_fields = models.JSONField(default=list, blank=True)
    custom_field_values = models.JSONField(default=dict, blank=True)
    allocation_method = models.CharField(
        max_length=20,
        choices=AllocationMethod.choices,
        default=AllocationMethod.EQUAL_SPLIT,
    )
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_schedule_shared_costs",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        subcategory_template__isnull=False,
                        custom_subcategory__isnull=True,
                    )
                    | Q(
                        subcategory_template__isnull=True,
                        custom_subcategory__isnull=False,
                    )
                ),
                name="sched_shared_cost_single_subcat",
            ),
            models.CheckConstraint(
                condition=Q(rate_per_unit__isnull=True) | Q(rate_per_unit__gte=0),
                name="sched_shared_cost_rate_per_unit_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(chargeable_days__isnull=True) | Q(chargeable_days__gt=0),
                name="sched_shared_cost_chargeable_days_positive",
            ),
            models.CheckConstraint(
                condition=Q(quantity__isnull=True) | Q(quantity__gt=0),
                name="sched_shared_cost_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(base_amount__gte=0),
                name="sched_shared_cost_base_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(additions_total__gte=0),
                name="sched_shared_cost_additions_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(deductions_total__gte=0),
                name="sched_shared_cost_deductions_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(total_amount__gte=0),
                name="sched_shared_cost_non_negative",
            ),
        ]

    def clean(self):
        super().clean()

        self.title = (self.title or "").strip()
        _require_text(self.title, "title", "Shared cost title")

        if not self.schedule_id:
            raise ValidationError({
                "schedule": "A schedule is required."
            })

        if not self.production_department_id:
            raise ValidationError({
                "production_department": "A production department is required."
            })

        if (
            self.production_department.production_id
            != self.schedule.production_id
        ):
            raise ValidationError({
                "production_department": (
                    "Selected department does not belong to this schedule's production."
                )
            })

        has_template = self.subcategory_template_id is not None
        has_custom = self.custom_subcategory_id is not None

        if has_template == has_custom:
            raise ValidationError(
                "Provide either subcategory_template or custom_subcategory, not both."
            )

        if has_template:
            if (
                self.production_department.department_template_id is None
                or self.subcategory_template.department_template_id
                != self.production_department.department_template_id
            ):
                raise ValidationError({
                    "subcategory_template": (
                        "Selected subcategory template does not belong "
                        "to this department."
                    )
                })
        else:
            if (
                self.custom_subcategory.production_department_id
                != self.production_department_id
                or self.custom_subcategory.production_id
                != self.schedule.production_id
            ):
                raise ValidationError({
                    "custom_subcategory": (
                        "Selected custom subcategory does not belong "
                        "to this department and production."
                    )
                })

        self.unit = (self.unit or "").strip()

        if self.rate_per_unit is not None and self.rate_per_unit < 0:
            raise ValidationError({
                "rate_per_unit": "Rate per unit cannot be negative."
            })

        if self.chargeable_days is not None and self.chargeable_days <= 0:
            raise ValidationError({
                "chargeable_days": "Chargeable days must be greater than zero."
            })

        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({
                "quantity": "Quantity must be greater than zero."
            })

        if self.pricing_method == self.PricingMethod.PER_SHOOTING_DAY:
            if self.rate_per_unit is None:
                raise ValidationError({
                    "rate_per_unit": (
                        "Rate per shooting day is required when pricing method is PER_SHOOTING_DAY."
                    )
                })
        elif self.pricing_method == self.PricingMethod.PER_RENTAL_DAY:
            if self.rate_per_unit is None:
                raise ValidationError({
                    "rate_per_unit": (
                        "Rate per rental day is required when pricing method is PER_RENTAL_DAY."
                    )
                })
            if self.chargeable_days is None:
                raise ValidationError({
                    "chargeable_days": (
                        "Chargeable days are required when pricing method is PER_RENTAL_DAY."
                    )
                })
        elif self.pricing_method == self.PricingMethod.QUANTITY_RATE:
            if self.rate_per_unit is None:
                raise ValidationError({
                    "rate_per_unit": (
                        "Rate per unit is required when pricing method is QUANTITY_RATE."
                    )
                })
            if self.quantity is None:
                raise ValidationError({
                    "quantity": (
                        "Quantity is required when pricing method is QUANTITY_RATE."
                    )
                })

        if self.base_amount is not None and self.base_amount < 0:
            raise ValidationError({
                "base_amount": "Base shared cost cannot be negative."
            })

        if self.additions_total is not None and self.additions_total < 0:
            raise ValidationError({
                "additions_total": "Shared cost additions cannot be negative."
            })

        if self.deductions_total is not None and self.deductions_total < 0:
            raise ValidationError({
                "deductions_total": "Shared cost deductions cannot be negative."
            })

        if self.total_amount is not None and self.total_amount < 0:
            raise ValidationError({
                "total_amount": "Shared cost cannot be negative."
            })

    def save(self, *args, **kwargs):
        if self.title:
            self.title = self.title.strip()

        self.unit = (self.unit or "").strip()
        self.notes = (self.notes or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Schedule {self.schedule_id} - "
            f"{self.title} ({self.total_amount})"
        )

    
class ScheduleSharedCostAllocation(models.Model):
    """Per-day monetary slice of a ScheduleSharedCost."""

    shared_cost = models.ForeignKey(
        ScheduleSharedCost,
        on_delete=models.CASCADE,
        related_name="allocations",
    )
    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.CASCADE,
        related_name="shared_cost_allocations",
    )
    allocated_amount = models.DecimalField(max_digits=18, decimal_places=2)

    class Meta:
        ordering = ["shooting_day__day_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["shared_cost", "shooting_day"],
                name="unique_shared_cost_day_allocation",
            ),
            models.CheckConstraint(
                condition=Q(allocated_amount__gte=0),
                name="sched_shared_alloc_non_negative",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.shared_cost_id or not self.shooting_day_id:
            return

        if self.shooting_day.schedule_id != self.shared_cost.schedule_id:
            raise ValidationError({
                "shooting_day": "Allocation day must belong to the shared cost's schedule."
            })

        if self.allocated_amount is None or self.allocated_amount < 0:
            raise ValidationError({
                "allocated_amount": "Allocated amount cannot be negative."
            })

        # This check is safe against ordinary sequential writes. The service layer
        # must lock the ScheduleSharedCost row in a transaction for concurrency safety.
        existing = self.shared_cost.allocations.all()
        if self.pk:
            existing = existing.exclude(pk=self.pk)
        allocated_so_far = sum(
            (row.allocated_amount for row in existing), Decimal("0.00")
        )
        proposed_total = allocated_so_far + self.allocated_amount
        if proposed_total > self.shared_cost.total_amount:
            raise ValidationError({
                "allocated_amount": (
                    "Total shared-cost allocations cannot exceed the shared cost amount."
                )
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"SharedCost {self.shared_cost_id} -> "
            f"Day {self.shooting_day_id}: {self.allocated_amount}"
        )


class ScheduleEstimateItem(models.Model):
    """
    Detailed line item inside a ScheduleSubcategory supporting 6 calculation
    modes, authoritative backend Decimal totals, and shared-cost linkage.
    """

    class CalculationMode(models.TextChoices):
        FIXED = "FIXED", "Fixed Amount"
        QUANTITY_RATE = "QUANTITY_RATE", "Quantity × Rate"
        DAYS_RATE = "DAYS_RATE", "Days × Rate"
        HOURS_RATE = "HOURS_RATE", "Hours × Rate"
        CALL_SHEET_RATE = "CALL_SHEET_RATE", "Call Sheet × Rate"
        MULTI_COMPONENT = "MULTI_COMPONENT", "Multi-Component"

    class BaseMode(models.TextChoices):
        FIXED = "FIXED", "Fixed Base"
        QUANTITY_RATE = "QUANTITY_RATE", "Quantity × Rate"
        DAYS_RATE = "DAYS_RATE", "Days × Rate"
        HOURS_RATE = "HOURS_RATE", "Hours × Rate"
        CALL_SHEET_RATE = "CALL_SHEET_RATE", "Call Sheet × Rate"

    subcategory = models.ForeignKey(
        ScheduleSubcategory,
        on_delete=models.CASCADE,
        related_name="items",
    )
    item_name = models.CharField(max_length=200)
    group_label = models.CharField(max_length=100, blank=True, default="")
    calculation_mode = models.CharField(
        max_length=25,
        choices=CalculationMode.choices,
        default=CalculationMode.FIXED,
    )
    base_mode = models.CharField(
        max_length=25,
        choices=BaseMode.choices,
        null=True,
        blank=True,
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    unit = models.CharField(max_length=40, blank=True, default="")
    rate = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    fixed_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    base_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    components_total = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    estimated_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    original_estimated_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    shared_cost_allocation = models.OneToOneField(
        ScheduleSharedCostAllocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="estimate_item",
    )
    is_extension_cost = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    custom_field_values = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_schedule_estimate_items",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_schedule_estimate_items",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__isnull=True) | Q(quantity__gte=0),
                name="sched_item_qty_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(rate__isnull=True) | Q(rate__gte=0),
                name="sched_item_rate_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(fixed_amount__isnull=True) | Q(fixed_amount__gte=0),
                name="sched_item_fixed_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(base_amount__gte=0),
                name="sched_item_base_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(components_total__gte=0),
                name="sched_item_comps_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(estimated_amount__gte=0),
                name="sched_item_est_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(original_estimated_amount__gte=0),
                name="sched_item_orig_est_non_negative",
            ),
        ]

    def clean(self):
        super().clean()
        self.item_name = (self.item_name or "").strip()
        _require_text(self.item_name, "item_name", "Estimate item name")

        if self.shared_cost_allocation_id and self.subcategory_id:
            day_department = self.subcategory.day_department
            allocation = self.shared_cost_allocation
            if allocation.shooting_day_id != day_department.shooting_day_id:
                raise ValidationError({
                    "shared_cost_allocation": (
                        "Shared-cost allocation must belong to the estimate item's shooting day."
                    )
                })
            if (
                allocation.shared_cost.production_department_id
                != day_department.production_department_id
            ):
                raise ValidationError({
                    "shared_cost_allocation": (
                        "Shared-cost allocation must belong to the estimate item's department."
                    )
                })

    def save(self, *args, **kwargs):
        self.item_name = (self.item_name or "").strip()
        self.group_label = (self.group_label or "").strip()
        self.unit = (self.unit or "").strip()
        self.notes = (self.notes or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.subcategory_id} - {self.item_name}: {self.estimated_amount}"


class ScheduleEstimateItemComponent(models.Model):
    """
    Structured additive component for MULTI_COMPONENT estimate items
    (e.g., Conveyance, Breakfast, Lunch, Dinner, Coffee/Tea, Snacks, Batta).
    """

    class ComponentType(models.TextChoices):
        CONVEYANCE = "CONVEYANCE", "Conveyance"
        BREAKFAST = "BREAKFAST", "Breakfast"
        LUNCH = "LUNCH", "Lunch"
        DINNER = "DINNER", "Dinner"
        COFFEE_TEA = "COFFEE_TEA", "Coffee & Tea"
        SNACKS = "SNACKS", "Snacks"
        ALLOWANCE = "ALLOWANCE", "Allowance"
        BATTA = "BATTA", "Batta"
        BASE_ADJUSTMENT = "BASE_ADJUSTMENT", "Base Adjustment"
        OTHER = "OTHER", "Other"

    estimate_item = models.ForeignKey(
        ScheduleEstimateItem,
        on_delete=models.CASCADE,
        related_name="components",
    )
    component_type = models.CharField(
        max_length=25,
        choices=ComponentType.choices,
        default=ComponentType.OTHER,
    )
    label = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gte=0),
                name="sched_item_comp_non_negative",
            ),
        ]

    def clean(self):
        super().clean()
        self.label = (self.label or "").strip()
        _require_text(self.label, "label", "Component label")

    def save(self, *args, **kwargs):
        self.label = (self.label or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.estimate_item_id} - {self.label}: {self.amount}"


class ScheduleEstimateRevision(models.Model):
    """
    Append-only immutable audit history preserving full before/after calculation
    inputs (mode, quantity, unit, rate, fixed amount, and components).
    """

    class ActionType(models.TextChoices):
        INITIAL = "INITIAL", "Initial Estimate"
        ITEM_CREATED = "ITEM_CREATED", "Item Created"
        ITEM_UPDATED = "ITEM_UPDATED", "Item Updated"
        ITEM_DELETED = "ITEM_DELETED", "Item Deleted"
        DAY_CANCELLED = "DAY_CANCELLED", "Day Cancelled"
        DAY_RESTORED = "DAY_RESTORED", "Day Restored"
        SHARED_COST_ALLOCATED = "SHARED_COST_ALLOCATED", "Shared Cost Allocated"
        SHARED_COST_UPDATED = "SHARED_COST_UPDATED", "Shared Cost Updated"
        SHARED_COST_REMOVED = "SHARED_COST_REMOVED", "Shared Cost Removed"

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.PROTECT,
        related_name="schedule_estimate_revisions",
    )
    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.PROTECT,
        related_name="estimate_revisions",
    )
    shooting_day = models.ForeignKey(
        ShootingDay,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="estimate_revisions",
    )
    day_department = models.ForeignKey(
        ScheduleDayDepartment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="estimate_revisions",
    )
    estimate_item = models.ForeignKey(
        ScheduleEstimateItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revisions",
    )
    estimate_item_id_snapshot = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
    )
    department_name_snapshot = models.CharField(max_length=150, blank=True, default="")
    subcategory_name_snapshot = models.CharField(max_length=150, blank=True, default="")
    item_name_snapshot = models.CharField(max_length=200, blank=True, default="")
    revision_number = models.PositiveIntegerField(default=1)
    action_type = models.CharField(max_length=30, choices=ActionType.choices)
    previous_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    new_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    previous_state = models.JSONField(null=True, blank=True)
    new_state = models.JSONField(null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="schedule_estimate_revisions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["schedule", "-created_at"],
                name="sched_rev_sched_created_idx",
            ),
            models.Index(
                fields=["estimate_item", "revision_number"],
                name="sched_rev_item_num_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["estimate_item", "revision_number"],
                condition=Q(estimate_item__isnull=False),
                name="unique_sched_item_revision_num",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.production_id or not self.schedule_id:
            raise ValidationError("A revision must reference a production and schedule.")
        if self.schedule.production_id != self.production_id:
            raise ValidationError({
                "schedule": "Revision schedule must belong to the selected production."
            })
        if self.shooting_day_id and self.shooting_day.schedule_id != self.schedule_id:
            raise ValidationError({
                "shooting_day": "Revision shooting day must belong to the selected schedule."
            })
        if self.day_department_id:
            if not self.shooting_day_id:
                raise ValidationError({
                    "day_department": "A revision department requires a shooting day."
                })
            if self.day_department.shooting_day_id != self.shooting_day_id:
                raise ValidationError({
                    "day_department": "Revision department must belong to the selected shooting day."
                })
        if self.estimate_item_id:
            item_day_department = (
                self.estimate_item.subcategory.day_department
            )
            item_day = item_day_department.shooting_day
            if item_day.schedule_id != self.schedule_id:
                raise ValidationError({
                    "estimate_item": "Revision estimate item must belong to the selected schedule."
                })
            if self.shooting_day_id and item_day.id != self.shooting_day_id:
                raise ValidationError({
                    "estimate_item": "Revision estimate item must belong to the selected shooting day."
                })
            if (
                self.day_department_id
                and item_day_department.id != self.day_department_id
            ):
                raise ValidationError({
                    "estimate_item": "Revision estimate item must belong to the selected department."
                })

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError(
                "Estimate revisions are immutable and cannot be modified."
            )
        self.department_name_snapshot = (self.department_name_snapshot or "").strip()
        self.subcategory_name_snapshot = (self.subcategory_name_snapshot or "").strip()
        self.item_name_snapshot = (self.item_name_snapshot or "").strip()
        self.reason = (self.reason or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Estimate revisions are immutable and cannot be deleted."
        )

    def __str__(self):
        return (
            f"Schedule {self.schedule_id} Rev#{self.revision_number} "
            f"({self.action_type})"
        )
