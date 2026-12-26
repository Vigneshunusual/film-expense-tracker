import re
from decimal import Decimal


from rest_framework import serializers

from .models import (
    Schedule,
    ScheduleEstimateItem,
    ScheduleEstimateItemComponent,
    SchedulePeriodCost,
    ScheduleSharedCost,
    ScheduleSubcategory,
    ShootingDay,
    ShootingDayArtist,
    ShootingDayEquipmentRequirement,
    ShootingDayScene,
)


# ============================================================
# SHARED DEPARTMENT & ALLOCATION VALIDATION MIXINS (OPTION A)
# ============================================================

class _DepartmentTargetValidationMixin:
    """
    Validate mutually exclusive Option A department inputs:
    - production_department_id (ProductionCustomDepartment PK)
    - department_template_id (global DepartmentTemplate PK)
    """

    require_department_target = True

    def validate(self, attrs):
        attrs = super().validate(attrs)
        prod_dept_id = attrs.get("production_department_id")
        dept_tmpl_id = attrs.get("department_template_id")

        if prod_dept_id is not None and dept_tmpl_id is not None:
            raise serializers.ValidationError(
                {
                    "production_department_id": [
                        "Provide either production_department_id or "
                        "department_template_id, not both."
                    ]
                },
                code="INVALID_DEPARTMENT_TARGET",
            )

        if self.require_department_target and prod_dept_id is None and dept_tmpl_id is None:
            raise serializers.ValidationError(
                {
                    "production_department_id": [
                        "production_department_id or department_template_id is required."
                    ]
                },
                code="PRODUCTION_DEPARTMENT_REQUIRED",
            )

        return attrs


class _SharedCostAllocationValidationMixin:
    """
    Validate CUSTOM allocation items require non-null allocated_amount while
    preserving EQUAL_SPLIT selection semantics and authoritative service checks.
    """

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("allocation_method") == ScheduleSharedCost.AllocationMethod.CUSTOM:
            allocs = attrs.get("allocations") or []
            if not allocs:
                raise serializers.ValidationError(
                    {
                        "allocations": [
                            "Provide allocations for each shooting day when using "
                            "CUSTOM split."
                        ]
                    },
                    code="ALLOCATIONS_REQUIRED",
                )
            for idx, row in enumerate(allocs):
                if row.get("allocated_amount") is None:
                    raise serializers.ValidationError(
                        {
                            "allocations": [
                                f"allocated_amount is required for CUSTOM allocation "
                                f"entry #{idx + 1}."
                            ]
                        },
                        code="ALLOCATED_AMOUNT_REQUIRED",
                    )
        return attrs


# ============================================================
# LIBRARY, PRODUCTION DEPARTMENTS & CUSTOM SUBCATEGORY SERIALIZERS
# ============================================================

class ScheduleSubcategoryTemplateOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(required=False)
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    default_unit = serializers.CharField(allow_blank=True)
    description = serializers.CharField(allow_blank=True, required=False)
    sort_order = serializers.IntegerField()


class ScheduleLibraryDepartmentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    description = serializers.CharField(allow_blank=True)
    sort_order = serializers.IntegerField()
    subcategories = ScheduleSubcategoryTemplateOutputSerializer(many=True)


class AvailableScheduleDepartmentSerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True)
    production_department_id = serializers.IntegerField(allow_null=True)
    production_id = serializers.IntegerField()
    department_key = serializers.CharField()
    source_type = serializers.ChoiceField(choices=["BUILTIN", "CUSTOM"])
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom = serializers.BooleanField()
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    description = serializers.CharField(allow_blank=True)
    sort_order = serializers.IntegerField()


class ScheduleCustomDepartmentCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True)
    code = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
        trim_whitespace=True,
    )
    description = serializers.CharField(
        max_length=1000,
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
    )
    sort_order = serializers.IntegerField(
        min_value=0,
        required=False,
        allow_null=True,
        default=None,
    )

    def validate_code(self, value):
        return (value or "").strip()

    def validate_description(self, value):
        return (value or "").strip()


class ScheduleCustomSubcategoryOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    production_id = serializers.IntegerField(required=False)
    production_department_id = serializers.IntegerField()
    department_name = serializers.CharField(required=False)
    department_template_id = serializers.IntegerField(allow_null=True, required=False)
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField()
    created_at = serializers.DateTimeField(required=False)
    updated_at = serializers.DateTimeField(required=False)


class ScheduleCustomSubcategoryCreateSerializer(
    _DepartmentTargetValidationMixin,
    serializers.Serializer,
):
    require_department_target = True

    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    name = serializers.CharField(max_length=150, trim_whitespace=True)
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class ScheduleCustomSubcategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
    is_active = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)


# ============================================================
# SCHEDULE SERIALIZERS
# ============================================================

class ScheduleSummaryOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    production_id = serializers.IntegerField()
    schedule_number = serializers.IntegerField()
    name = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    status = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)
    shooting_days_count = serializers.IntegerField()
    extension_days_count = serializers.IntegerField()
    scheduled_dates_count = serializers.IntegerField()
    date_range_start = serializers.DateField(allow_null=True)
    date_range_end = serializers.DateField(allow_null=True)
    shooting_days_estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_count = serializers.IntegerField()
    estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    cancelled_historical_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()
    can_delete = serializers.BooleanField()


class ScheduleListResponseSerializer(serializers.Serializer):
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    production_code = serializers.CharField()
    production_status = serializers.CharField()
    is_read_only = serializers.BooleanField()
    schedules = ScheduleSummaryOutputSerializer(many=True)

# ============================================================
# SCHEDULE NAME VALIDATION
# ============================================================

def validate_schedule_name(value):
    value = value.strip()

    if len(value) < 2:
        raise serializers.ValidationError(
            "Schedule name must contain at least 2 characters."
        )

    if not re.search(r"[^\W_]", value, flags=re.UNICODE):
        raise serializers.ValidationError(
            "Schedule name must contain at least one letter or number."
        )
    return value


class ScheduleCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True)
    planned_days_count = serializers.IntegerField(
        min_value=1,
        max_value=365,
        default=7,
        required=False,
    )
    start_date = serializers.DateField(
        required=False,
        allow_null=True,
        default=None,
    )
    status = serializers.ChoiceField(
        choices=[
            Schedule.Status.DRAFT,
            Schedule.Status.PLANNED,
            Schedule.Status.ACTIVE,
            Schedule.Status.COMPLETED,
        ],
        default=Schedule.Status.PLANNED,
        required=False,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    def validate_name(self, value):
        return validate_schedule_name(value)


class ScheduleUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
    start_date = serializers.DateField(
        required=False,
        allow_null=True,
    )
    status = serializers.ChoiceField(
        choices=[
            Schedule.Status.DRAFT,
            Schedule.Status.PLANNED,
            Schedule.Status.ACTIVE,
            Schedule.Status.COMPLETED,
            Schedule.Status.ARCHIVED,
        ],
        required=False,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    def validate_name(self, value):
        return validate_schedule_name(value)


class ScheduleDetailDaySummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    day_number = serializers.IntegerField()
    is_extension = serializers.BooleanField()
    shoot_date = serializers.DateField(allow_null=True)
    status = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)
    department_count = serializers.IntegerField()
    estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    updated_at = serializers.DateTimeField()


class ScheduleDepartmentBreakdownSerializer(serializers.Serializer):
    department_key = serializers.CharField()
    production_department_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom = serializers.BooleanField()
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    sort_order = serializers.IntegerField()
    shooting_days_estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    day_count = serializers.IntegerField()


class ScheduleDetailOutputSerializer(ScheduleSummaryOutputSerializer):
    production_name = serializers.CharField()
    production_code = serializers.CharField()
    production_status = serializers.CharField()
    is_read_only = serializers.BooleanField()
    days = ScheduleDetailDaySummarySerializer(many=True)
    summary_by_department = ScheduleDepartmentBreakdownSerializer(many=True)
    shared_costs_count = serializers.IntegerField()


# ============================================================
# SHOOTING DAY & SHOOTING INFORMATION SERIALIZERS
# ============================================================

class ExtensionShootingDaysCreateSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=1, max_value=30, default=1, required=False)
    copy_structure_from_day_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        default=None,
    )
    include_amounts = serializers.BooleanField(default=False, required=False)


class ShootingDayUpdateSerializer(serializers.Serializer):
    shoot_date = serializers.DateField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=ShootingDay.Status.choices,
        required=False,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class ShootingInfoCallSheetInputSerializer(serializers.Serializer):
    call_time_label = serializers.CharField(max_length=80, required=False, allow_blank=True)
    special_makeup = serializers.CharField(required=False, allow_blank=True)
    juniors_note = serializers.CharField(required=False, allow_blank=True)
    rental_costumes_note = serializers.CharField(required=False, allow_blank=True)
    special_props = serializers.CharField(required=False, allow_blank=True)
    action_vehicles = serializers.CharField(required=False, allow_blank=True)
    passing_vehicles = serializers.CharField(required=False, allow_blank=True)
    stunt_requirements = serializers.CharField(required=False, allow_blank=True)
    remarks = serializers.CharField(required=False, allow_blank=True)


class ShootingInfoLocationInputSerializer(serializers.Serializer):
    location_name = serializers.CharField(max_length=200, trim_whitespace=True)
    address_or_notes = serializers.CharField(required=False, allow_blank=True, default="")
    sort_order = serializers.IntegerField(min_value=0, required=False)


class ShootingInfoSceneInputSerializer(serializers.Serializer):
    location_id = serializers.IntegerField(required=False, allow_null=True)
    location_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    setup_label = serializers.CharField(max_length=200, required=False, allow_blank=True)
    scene_number = serializers.CharField(max_length=50, trim_whitespace=True)
    time_of_day = serializers.ChoiceField(
        choices=ShootingDayScene.TimeOfDay.choices,
        required=False,
        default=ShootingDayScene.TimeOfDay.DAY,
    )
    scene_description = serializers.CharField(required=False, allow_blank=True)
    shoot_timing = serializers.CharField(max_length=80, required=False, allow_blank=True)
    characters_text = serializers.CharField(required=False, allow_blank=True)
    scene_status = serializers.ChoiceField(
        choices=ShootingDayScene.SceneStatus.choices,
        required=False,
        default=ShootingDayScene.SceneStatus.PLANNED,
    )
    sort_order = serializers.IntegerField(min_value=0, required=False)


class ShootingInfoArtistInputSerializer(serializers.Serializer):
    artist_name = serializers.CharField(max_length=150, trim_whitespace=True)
    artist_category = serializers.ChoiceField(
        choices=ShootingDayArtist.ArtistCategory.choices,
        required=False,
        default=ShootingDayArtist.ArtistCategory.PRIMARY,
    )
    character_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    makeup_time = serializers.CharField(max_length=40, required=False, allow_blank=True)
    on_set_time = serializers.CharField(max_length=40, required=False, allow_blank=True)
    sort_order = serializers.IntegerField(min_value=0, required=False)


class ShootingInfoEquipmentInputSerializer(serializers.Serializer):
    equipment_type = serializers.ChoiceField(
        choices=ShootingDayEquipmentRequirement.EquipmentType.choices,
        required=False,
        default=ShootingDayEquipmentRequirement.EquipmentType.CAMERA,
    )
    equipment_name = serializers.CharField(max_length=200, trim_whitespace=True)
    quantity = serializers.IntegerField(min_value=1, required=False, default=1)
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True)
    sort_order = serializers.IntegerField(min_value=0, required=False)


class ShootingDayInfoUpdateSerializer(serializers.Serializer):
    call_sheet = ShootingInfoCallSheetInputSerializer(required=False, allow_null=True)
    locations = ShootingInfoLocationInputSerializer(many=True, required=False, allow_null=True)
    scenes = ShootingInfoSceneInputSerializer(many=True, required=False, allow_null=True)
    artists = ShootingInfoArtistInputSerializer(many=True, required=False, allow_null=True)
    equipment_requirements = ShootingInfoEquipmentInputSerializer(
        many=True,
        required=False,
        allow_null=True,
    )


class ShootingDayDetailOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    schedule_id = serializers.IntegerField()
    schedule_name = serializers.CharField()
    schedule_status = serializers.CharField()
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    production_status = serializers.CharField()
    is_read_only = serializers.BooleanField()
    day_number = serializers.IntegerField()
    is_extension = serializers.BooleanField()
    shoot_date = serializers.DateField(allow_null=True)
    status = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)
    daily_estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    shooting_info = serializers.DictField()
    departments = serializers.ListField(child=serializers.DictField())
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


# ============================================================
# DAY DEPARTMENT, SUBCATEGORY & ESTIMATE SERIALIZERS
# ============================================================

class AddDayDepartmentSerializer(
    _DepartmentTargetValidationMixin,
    serializers.Serializer,
):
    require_department_target = True

    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class EstimateItemComponentInputSerializer(serializers.Serializer):
    component_type = serializers.ChoiceField(
        choices=ScheduleEstimateItemComponent.ComponentType.choices,
        required=False,
        default=ScheduleEstimateItemComponent.ComponentType.OTHER,
    )
    label = serializers.CharField(max_length=100, trim_whitespace=True)
    amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class EstimateItemInputSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    group_label = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
    )
    item_name = serializers.CharField(max_length=200, trim_whitespace=True)
    calculation_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.CalculationMode.choices,
    )
    base_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.BaseMode.choices,
        required=False,
        allow_null=True,
    )
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(
        max_length=40,
        required=False,
        allow_blank=True,
        default="",
    )
    rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    custom_field_values = serializers.DictField(required=False, default=dict)
    components = EstimateItemComponentInputSerializer(many=True, required=False)


class DaySubcategoryBulkInputSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    items = EstimateItemInputSerializer(many=True, required=False, default=list)


class SaveDayDepartmentEstimateSerializer(serializers.Serializer):
    """
    Full-replacement payload for Screen 4 Department Estimate PUT.
    Callers must submit the complete list of subcategories and items; any omitted
    existing subcategories or non-shared items are deleted atomically.
    """

    subcategories = DaySubcategoryBulkInputSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class DaySubcategoryCreateSerializer(serializers.Serializer):
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
        default="",
    )
    layout_type = serializers.ChoiceField(
        choices=ScheduleSubcategory.LayoutType.choices,
        required=False,
        default=ScheduleSubcategory.LayoutType.AUTO,
    )
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class DaySubcategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
    layout_type = serializers.ChoiceField(
        choices=ScheduleSubcategory.LayoutType.choices,
        required=False,
    )
    sort_order = serializers.IntegerField(min_value=0, required=False)


class SubcategoryCustomFieldCreateSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=60, trim_whitespace=True)
    effect = serializers.ChoiceField(
        choices=["AUTO", "ADDITIVE", "DEDUCTION", "INFO"],
        required=False,
        default="AUTO",
    )


class SubcategoryCustomFieldUpdateSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=60, trim_whitespace=True, required=False)
    effect = serializers.ChoiceField(
        choices=["ADDITIVE", "DEDUCTION", "INFO"],
        required=False,
    )
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class SingleEstimateItemCreateSerializer(EstimateItemInputSerializer):
    id = None
    is_extension_cost = serializers.BooleanField(required=False, default=False)
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class BulkRepeatEstimateItemSerializer(
    _DepartmentTargetValidationMixin,
    SingleEstimateItemCreateSerializer,
):
    """
    Create independent daily estimate items across multiple shooting days
    supporting both Workflow A (new item payload) and Workflow B
    (source_estimate_item_id copy), targeting either shooting_day_ids or
    (starting_day_id + repeat_count).
    """

    require_department_target = False

    source_estimate_item_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    source_subcategory_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    include_amounts = serializers.BooleanField(required=False, default=True)
    item_name = serializers.CharField(
        max_length=200,
        trim_whitespace=True,
        required=False,
    )
    calculation_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.CalculationMode.choices,
        required=False,
    )
    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    shooting_day_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
    )
    starting_day_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    repeat_count = serializers.IntegerField(
        min_value=1,
        max_value=100,
        required=False,
        allow_null=True,
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)

        source_id = attrs.get("source_estimate_item_id")
        has_dept = (
            attrs.get("production_department_id") is not None
            or attrs.get("department_template_id") is not None
        )
        has_subcat = (
            attrs.get("subcategory_template_id") is not None
            or attrs.get("custom_subcategory_id") is not None
            or bool((attrs.get("custom_subcategory_name") or "").strip())
        )

        if source_id is not None:
            if has_dept or has_subcat:
                raise serializers.ValidationError(
                    {
                        "source_estimate_item_id": [
                            "Do not specify department or subcategory targets when copying "
                            "an existing source_estimate_item_id."
                        ]
                    },
                    code="AMBIGUOUS_REPEAT_SOURCE",
                )
        else:
            if not has_dept:
                raise serializers.ValidationError(
                    {
                        "production_department_id": [
                            "production_department_id or department_template_id is required "
                            "when creating a new repeated item."
                        ]
                    },
                    code="PRODUCTION_DEPARTMENT_REQUIRED",
                )
            if not (attrs.get("item_name") or "").strip():
                raise serializers.ValidationError(
                    {"item_name": ["item_name is required."]},
                    code="ITEM_NAME_REQUIRED",
                )
            if not attrs.get("calculation_mode"):
                raise serializers.ValidationError(
                    {"calculation_mode": ["calculation_mode is required."]},
                    code="CALCULATION_MODE_REQUIRED",
                )

        has_ids = "shooting_day_ids" in attrs and attrs.get("shooting_day_ids") is not None
        has_start = attrs.get("starting_day_id") is not None
        has_count = attrs.get("repeat_count") is not None
        has_range = has_start or has_count

        if has_ids and has_range:
            raise serializers.ValidationError(
                {
                    "shooting_day_ids": [
                        "Provide either shooting_day_ids or (starting_day_id and repeat_count), not both."
                    ]
                },
                code="AMBIGUOUS_DAY_SELECTION",
            )
        if not has_ids and not has_range:
            raise serializers.ValidationError(
                {
                    "shooting_day_ids": [
                        "Select shooting_day_ids or provide starting_day_id and repeat_count."
                    ]
                },
                code="SHOOTING_DAYS_REQUIRED",
            )
        if has_ids and not attrs.get("shooting_day_ids"):
            raise serializers.ValidationError(
                {"shooting_day_ids": ["Select at least one shooting day."]},
                code="SHOOTING_DAYS_REQUIRED",
            )
        if has_range and not (has_start and has_count):
            missing = "starting_day_id" if not has_start else "repeat_count"
            raise serializers.ValidationError(
                {missing: ["Provide both starting_day_id and repeat_count together."]},
                code="INCOMPLETE_DAY_RANGE",
            )
        return attrs


class BulkRepeatCreatedItemOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    shooting_day_id = serializers.IntegerField()
    day_number = serializers.IntegerField()
    shoot_date = serializers.DateField(allow_null=True)
    day_department_id = serializers.IntegerField()
    subcategory_id = serializers.IntegerField()
    item_name = serializers.CharField()
    calculation_mode = serializers.CharField()
    base_mode = serializers.CharField(allow_null=True)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    unit = serializers.CharField(allow_blank=True)
    rate = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    fixed_amount = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    base_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    components_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    estimated_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    original_estimated_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    is_extension_cost = serializers.BooleanField()
    custom_field_values = serializers.DictField(required=False)


class BulkRepeatEstimateItemOutputSerializer(serializers.Serializer):
    created_count = serializers.IntegerField()
    production_department_id = serializers.IntegerField()
    department_name = serializers.CharField()
    subcategory_name = serializers.CharField()
    per_day_estimated_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    total_created_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    created_items = BulkRepeatCreatedItemOutputSerializer(many=True)
    shooting_days_estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)


class SingleEstimateItemUpdateSerializer(serializers.Serializer):
    subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    group_label = serializers.CharField(max_length=100, required=False, allow_blank=True)
    item_name = serializers.CharField(max_length=200, trim_whitespace=True, required=False)
    calculation_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.CalculationMode.choices,
        required=False,
    )
    base_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.BaseMode.choices,
        required=False,
        allow_null=True,
    )
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(max_length=40, required=False, allow_blank=True)
    rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    sort_order = serializers.IntegerField(min_value=0, required=False)
    custom_field_values = serializers.DictField(required=False)
    components = EstimateItemComponentInputSerializer(many=True, required=False)
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class DayDepartmentEstimateOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    shooting_day_id = serializers.IntegerField()
    day_number = serializers.IntegerField()
    shoot_date = serializers.DateField(allow_null=True)
    day_status = serializers.CharField()
    schedule_id = serializers.IntegerField()
    schedule_name = serializers.CharField()
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    is_read_only = serializers.BooleanField()
    production_department_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom = serializers.BooleanField()
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    notes = serializers.CharField(allow_blank=True)
    department_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    day_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    day_departments = serializers.ListField(child=serializers.DictField())
    available_subcategory_templates = ScheduleSubcategoryTemplateOutputSerializer(many=True)
    available_custom_subcategories = ScheduleCustomSubcategoryOutputSerializer(many=True)
    subcategories = serializers.ListField(child=serializers.DictField())


class DayDepartmentSubcategoryListOutputSerializer(serializers.Serializer):
    day_department_id = serializers.IntegerField()
    production_department_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom = serializers.BooleanField()
    available_subcategory_templates = ScheduleSubcategoryTemplateOutputSerializer(many=True)
    available_custom_subcategories = ScheduleCustomSubcategoryOutputSerializer(many=True)
    subcategories = serializers.ListField(child=serializers.DictField())


# ============================================================
# SHARED COST SERIALIZERS
# ============================================================

class SharedCostAllocationInputSerializer(serializers.Serializer):
    shooting_day_id = serializers.IntegerField()
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )


class SharedCostCreateSerializer(
    _SharedCostAllocationValidationMixin,
    _DepartmentTargetValidationMixin,
    serializers.Serializer,
):
    require_department_target = True

    title = serializers.CharField(max_length=200, trim_whitespace=True)
    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    total_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )
    allocation_method = serializers.ChoiceField(
        choices=ScheduleSharedCost.AllocationMethod.choices,
        default=ScheduleSharedCost.AllocationMethod.EQUAL_SPLIT,
        required=False,
    )
    shooting_day_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
    )
    allocations = SharedCostAllocationInputSerializer(many=True, required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class SharedCostUpdateSerializer(
    _SharedCostAllocationValidationMixin,
    _DepartmentTargetValidationMixin,
    serializers.Serializer,
):
    require_department_target = False

    title = serializers.CharField(max_length=200, trim_whitespace=True, required=False)
    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    total_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )
    allocation_method = serializers.ChoiceField(
        choices=ScheduleSharedCost.AllocationMethod.choices,
        required=False,
    )
    shooting_day_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
    )
    allocations = SharedCostAllocationInputSerializer(many=True, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class SharedCostAllocationOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    shooting_day_id = serializers.IntegerField()
    day_number = serializers.IntegerField()
    shoot_date = serializers.DateField(allow_null=True)
    allocated_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    estimate_item_id = serializers.IntegerField(allow_null=True)


class SharedCostOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    schedule_id = serializers.IntegerField()
    title = serializers.CharField()
    production_department_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom_department = serializers.BooleanField()
    department_name = serializers.CharField()
    subcategory_template_id = serializers.IntegerField(allow_null=True)
    custom_subcategory_id = serializers.IntegerField(allow_null=True)
    custom_subcategory_name = serializers.CharField(allow_blank=True)
    subcategory_name = serializers.CharField()
    total_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    allocation_method = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)
    allocations = SharedCostAllocationOutputSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


# ============================================================
# PRODUCTION PERIOD & ONE-TIME COST SERIALIZERS
# ============================================================

class _PeriodCostDateValidationMixin:
    def validate(self, attrs):
        attrs = super().validate(attrs)
        outward = attrs.get("outward_travel_date")
        start_date = attrs.get("period_start_date")
        end_date = attrs.get("period_end_date")
        ret = attrs.get("return_travel_date")

        if outward is not None and start_date is not None and outward > start_date:
            raise serializers.ValidationError(
                {"outward_travel_date": ["Outward travel date cannot be after period start date."]},
                code="INVALID_PERIOD_DATES",
            )
        if start_date is not None and end_date is not None and end_date < start_date:
            raise serializers.ValidationError(
                {"period_end_date": ["Period end date cannot be earlier than period start date."]},
                code="INVALID_PERIOD_DATES",
            )
        if outward is not None and end_date is not None and outward > end_date:
            raise serializers.ValidationError(
                {"outward_travel_date": ["Outward travel date cannot be after period end date."]},
                code="INVALID_PERIOD_DATES",
            )
        if end_date is not None and ret is not None and ret < end_date:
            raise serializers.ValidationError(
                {"return_travel_date": ["Return travel date cannot be earlier than period end date."]},
                code="INVALID_PERIOD_DATES",
            )
        if start_date is not None and ret is not None and ret < start_date:
            raise serializers.ValidationError(
                {"return_travel_date": ["Return travel date cannot be earlier than period start date."]},
                code="INVALID_PERIOD_DATES",
            )
        if outward is not None and ret is not None and ret < outward:
            raise serializers.ValidationError(
                {"return_travel_date": ["Return travel date cannot be earlier than outward travel date."]},
                code="INVALID_PERIOD_DATES",
            )
        return attrs


class PeriodCostCreateSerializer(
    _PeriodCostDateValidationMixin,
    _DepartmentTargetValidationMixin,
    serializers.Serializer,
):
    require_department_target = True

    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    item_name = serializers.CharField(max_length=200, trim_whitespace=True)
    group_label = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
    )
    period_type = serializers.ChoiceField(
        choices=SchedulePeriodCost.PeriodType.choices,
        default=SchedulePeriodCost.PeriodType.ONE_TIME_LICENCE,
        required=False,
    )
    chargeable_day_rule = serializers.ChoiceField(
        choices=SchedulePeriodCost.ChargeableDayRule.choices,
        default=SchedulePeriodCost.ChargeableDayRule.MANUAL,
        required=False,
    )
    is_manual_quantity_override = serializers.BooleanField(required=False, default=False)
    outward_travel_date = serializers.DateField(required=False, allow_null=True)
    period_start_date = serializers.DateField(required=False, allow_null=True)
    period_end_date = serializers.DateField(required=False, allow_null=True)
    return_travel_date = serializers.DateField(required=False, allow_null=True)
    outward_travel_days = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    return_travel_days = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    engagement_days = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    calculation_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.CalculationMode.choices,
    )
    base_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.BaseMode.choices,
        required=False,
        allow_null=True,
    )
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(
        max_length=40,
        required=False,
        allow_blank=True,
        default="",
    )
    rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    hold_days = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    hold_rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    extension_unit_rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    is_extension_cost = serializers.BooleanField(required=False, default=False)
    triggered_by_shooting_day_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    custom_field_values = serializers.DictField(required=False, default=dict)
    components = EstimateItemComponentInputSerializer(many=True, required=False)
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class PeriodCostUpdateSerializer(
    _PeriodCostDateValidationMixin,
    _DepartmentTargetValidationMixin,
    serializers.Serializer,
):
    require_department_target = False

    production_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    item_name = serializers.CharField(max_length=200, trim_whitespace=True, required=False)
    group_label = serializers.CharField(max_length=100, required=False, allow_blank=True)
    period_type = serializers.ChoiceField(
        choices=SchedulePeriodCost.PeriodType.choices,
        required=False,
    )
    chargeable_day_rule = serializers.ChoiceField(
        choices=SchedulePeriodCost.ChargeableDayRule.choices,
        required=False,
    )
    is_manual_quantity_override = serializers.BooleanField(required=False)
    recalculate_quantity = serializers.BooleanField(required=False, default=False)
    outward_travel_date = serializers.DateField(required=False, allow_null=True)
    period_start_date = serializers.DateField(required=False, allow_null=True)
    period_end_date = serializers.DateField(required=False, allow_null=True)
    return_travel_date = serializers.DateField(required=False, allow_null=True)
    outward_travel_days = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    return_travel_days = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    engagement_days = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    calculation_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.CalculationMode.choices,
        required=False,
    )
    base_mode = serializers.ChoiceField(
        choices=ScheduleEstimateItem.BaseMode.choices,
        required=False,
        allow_null=True,
    )
    quantity = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(max_length=40, required=False, allow_blank=True)
    rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    hold_days = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    hold_rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    extension_unit_rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    triggered_by_shooting_day_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    components = EstimateItemComponentInputSerializer(many=True, required=False)
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class PeriodCostExtendSerializer(serializers.Serializer):
    additional_days = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        default=Decimal("0.00"),
    )
    override_rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    use_existing_rate = serializers.BooleanField(required=False, default=False)
    additional_hold_days = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        default=Decimal("0.00"),
    )
    override_hold_rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    use_existing_hold_rate = serializers.BooleanField(required=False, default=False)
    additional_fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        default=Decimal("0.00"),
    )
    new_period_end_date = serializers.DateField(required=False, allow_null=True)
    new_return_travel_date = serializers.DateField(required=False, allow_null=True)
    triggered_by_shooting_day_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        add_days = attrs.get("additional_days") or Decimal("0.00")
        add_hold = attrs.get("additional_hold_days") or Decimal("0.00")
        add_fixed = attrs.get("additional_fixed_amount") or Decimal("0.00")
        if add_days <= 0 and add_hold <= 0 and add_fixed <= 0:
            raise serializers.ValidationError(
                {
                    "additional_days": [
                        "Provide a positive additional_days, additional_hold_days, or additional_fixed_amount."
                    ]
                },
                code="EXTENSION_DELTA_REQUIRED",
            )
        new_end = attrs.get("new_period_end_date")
        new_ret = attrs.get("new_return_travel_date")
        if new_end is not None and new_ret is not None and new_ret < new_end:
            raise serializers.ValidationError(
                {"new_return_travel_date": ["Return travel date cannot be earlier than period end date."]},
                code="INVALID_PERIOD_DATES",
            )
        return attrs


class BatchExtensionEntrySerializer(PeriodCostExtendSerializer):
    period_cost_id = serializers.IntegerField(min_value=1)


class ApplyExtensionImpactSerializer(serializers.Serializer):
    triggered_by_shooting_day_id = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )
    extensions = BatchExtensionEntrySerializer(many=True)

    def validate_extensions(self, value):
        if not value:
            raise serializers.ValidationError("Provide at least one extension entry.")
        seen = set()
        for row in value:
            pid = row["period_cost_id"]
            if pid in seen:
                raise serializers.ValidationError(
                    f"Duplicate period_cost_id #{pid} in extensions batch."
                )
            seen.add(pid)
        return value


class PeriodCostComponentOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    component_type = serializers.CharField()
    label = serializers.CharField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    sort_order = serializers.IntegerField()


class PeriodCostOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    schedule_id = serializers.IntegerField()
    item_name = serializers.CharField()
    group_label = serializers.CharField(allow_blank=True)
    period_type = serializers.CharField()
    chargeable_day_rule = serializers.CharField()
    is_manual_quantity_override = serializers.BooleanField()
    outward_travel_date = serializers.DateField(allow_null=True)
    period_start_date = serializers.DateField(allow_null=True)
    period_end_date = serializers.DateField(allow_null=True)
    return_travel_date = serializers.DateField(allow_null=True)
    outward_travel_days = serializers.DecimalField(max_digits=5, decimal_places=2, allow_null=True)
    return_travel_days = serializers.DecimalField(max_digits=5, decimal_places=2, allow_null=True)
    engagement_days = serializers.DecimalField(max_digits=8, decimal_places=2, allow_null=True)
    production_department_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom_department = serializers.BooleanField()
    department_name = serializers.CharField()
    department_code = serializers.CharField(allow_blank=True)
    subcategory_template_id = serializers.IntegerField(allow_null=True)
    custom_subcategory_id = serializers.IntegerField(allow_null=True)
    custom_subcategory_name = serializers.CharField(allow_blank=True)
    subcategory_name = serializers.CharField()
    calculation_mode = serializers.CharField()
    base_mode = serializers.CharField(allow_null=True)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    unit = serializers.CharField(allow_blank=True)
    rate = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    fixed_amount = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    hold_days = serializers.DecimalField(max_digits=8, decimal_places=2, allow_null=True)
    hold_rate = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    hold_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    extension_unit_rate = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    extension_days_added = serializers.DecimalField(max_digits=8, decimal_places=2)
    extension_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    is_extension_cost = serializers.BooleanField()
    triggered_by_shooting_day_id = serializers.IntegerField(allow_null=True)
    base_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    components_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    estimated_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    original_estimated_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    sort_order = serializers.IntegerField()
    notes = serializers.CharField(allow_blank=True)
    components = PeriodCostComponentOutputSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ApplyExtensionImpactOutputSerializer(serializers.Serializer):
    updated_period_costs = PeriodCostOutputSerializer(many=True)
    shooting_days_estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)


# ============================================================
# REVISION HISTORY & ESTIMATE-ONLY SUMMARY SERIALIZERS
# ============================================================

class ScheduleEstimateRevisionOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    schedule_id = serializers.IntegerField()
    shooting_day_id = serializers.IntegerField(allow_null=True)
    day_number = serializers.IntegerField(allow_null=True)
    day_department_id = serializers.IntegerField(allow_null=True)
    estimate_item_id = serializers.IntegerField(allow_null=True)
    estimate_item_id_snapshot = serializers.IntegerField(allow_null=True)
    period_cost_id = serializers.IntegerField(allow_null=True)
    period_cost_id_snapshot = serializers.IntegerField(allow_null=True)
    department_name = serializers.CharField(allow_blank=True)
    subcategory_name = serializers.CharField(allow_blank=True)
    item_name = serializers.CharField(allow_blank=True)
    revision_number = serializers.IntegerField()
    action_type = serializers.CharField()
    previous_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    new_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    previous_state = serializers.JSONField(allow_null=True)
    new_state = serializers.JSONField(allow_null=True)
    reason = serializers.CharField(allow_blank=True)
    changed_by_email = serializers.EmailField(allow_null=True)
    created_at = serializers.DateTimeField()


class ScheduleEstimateAmbiguousHistorySerializer(serializers.Serializer):
    shooting_day_id = serializers.IntegerField(allow_null=True)
    department_name = serializers.CharField(allow_blank=True)
    subcategory_name = serializers.CharField(allow_blank=True)
    item_name = serializers.CharField(allow_blank=True)
    revision_ids = serializers.ListField(child=serializers.IntegerField())
    reason = serializers.CharField()


class ScheduleEstimateSummaryHeaderSerializer(serializers.Serializer):
    shooting_days_original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    shooting_days_revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    period_costs_revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    has_ambiguous_history = serializers.BooleanField()
    ambiguous_histories = ScheduleEstimateAmbiguousHistorySerializer(many=True)


class ScheduleEstimateSummaryItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True)
    scope = serializers.CharField(required=False)
    shooting_day_id = serializers.IntegerField(allow_null=True)
    day_number = serializers.IntegerField(allow_null=True)
    shoot_date = serializers.DateField(allow_null=True)
    item_name = serializers.CharField()
    calculation_mode = serializers.CharField()
    period_type = serializers.CharField(allow_null=True, required=False)
    period_start_date = serializers.DateField(allow_null=True, required=False)
    period_end_date = serializers.DateField(allow_null=True, required=False)
    is_deleted = serializers.BooleanField(required=False)
    original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)


class ScheduleEstimateSummaryPeriodCostRowSerializer(ScheduleEstimateSummaryItemSerializer):
    department_name = serializers.CharField(allow_blank=True)
    subcategory_name = serializers.CharField(allow_blank=True)


class ScheduleEstimateSummarySubcategorySerializer(serializers.Serializer):
    name = serializers.CharField()
    original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    items = ScheduleEstimateSummaryItemSerializer(many=True)


class ScheduleEstimateSummaryDepartmentSerializer(serializers.Serializer):
    department_key = serializers.CharField()
    production_department_id = serializers.IntegerField(allow_null=True)
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom = serializers.BooleanField()
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    subcategories = ScheduleEstimateSummarySubcategorySerializer(many=True)


class ScheduleEstimateSummaryDaySerializer(serializers.Serializer):
    shooting_day_id = serializers.IntegerField()
    day_number = serializers.IntegerField()
    shoot_date = serializers.DateField(allow_null=True)
    original_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)
    revised_estimate = serializers.DecimalField(max_digits=18, decimal_places=2)


class ScheduleEstimateSummaryOutputSerializer(serializers.Serializer):
    """
    Estimate-only baseline output matching get_schedule_estimate_summary():
    original_estimate, revised_estimate, and ambiguous revision-chain metadata.
    Contains zero actual-expense, variance, or recording-status fields.
    """

    schedule_id = serializers.IntegerField()
    schedule_name = serializers.CharField()
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    summary = ScheduleEstimateSummaryHeaderSerializer()
    departments = ScheduleEstimateSummaryDepartmentSerializer(many=True)
    shooting_days = ScheduleEstimateSummaryDaySerializer(many=True)
    period_costs = ScheduleEstimateSummaryPeriodCostRowSerializer(many=True)