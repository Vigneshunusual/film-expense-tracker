
from rest_framework import serializers

from .models import (
    Schedule,
    ScheduleEstimateItem,
    ScheduleEstimateItemComponent,
    ScheduleSharedCost,
    ShootingDay,
    ShootingDayArtist,
    ShootingDayEquipmentRequirement,
    ShootingDayScene,
)


# ============================================================
# LIBRARY, PRODUCTION DEPARTMENTS & CUSTOM SUBCATEGORY SERIALIZERS
# ============================================================

class ScheduleSubcategoryTemplateOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(required=False)
    name = serializers.CharField()
    code = serializers.CharField()
    default_unit = serializers.CharField(allow_blank=True)
    description = serializers.CharField(allow_blank=True, required=False)
    sort_order = serializers.IntegerField()


class ScheduleLibraryDepartmentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    code = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    sort_order = serializers.IntegerField()
    subcategories = ScheduleSubcategoryTemplateOutputSerializer(many=True)


class AvailableScheduleDepartmentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    production_department_id = serializers.IntegerField()
    production_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    is_custom = serializers.BooleanField()
    name = serializers.CharField()
    code = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    sort_order = serializers.IntegerField()


class ScheduleCustomSubcategoryOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    production_id = serializers.IntegerField(required=False)
    production_department_id = serializers.IntegerField()
    department_name = serializers.CharField(required=False)
    department_template_id = serializers.IntegerField(allow_null=True, required=False)
    name = serializers.CharField()
    code = serializers.CharField()
    is_active = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField()
    created_at = serializers.DateTimeField(required=False)
    updated_at = serializers.DateTimeField(required=False)


class ScheduleCustomSubcategoryCreateSerializer(serializers.Serializer):
    production_department_id = serializers.IntegerField()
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
    status = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)
    shooting_days_count = serializers.IntegerField()
    extension_days_count = serializers.IntegerField()
    scheduled_dates_count = serializers.IntegerField()
    date_range_start = serializers.DateField(allow_null=True)
    date_range_end = serializers.DateField(allow_null=True)
    estimated_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    cancelled_historical_total = serializers.DecimalField(max_digits=18, decimal_places=2)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ScheduleListResponseSerializer(serializers.Serializer):
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    production_code = serializers.CharField()
    production_status = serializers.CharField()
    is_read_only = serializers.BooleanField()
    schedules = ScheduleSummaryOutputSerializer(many=True)


class ScheduleCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True)
    planned_days_count = serializers.IntegerField(
        min_value=1,
        max_value=365,
        default=7,
        required=False,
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


class ScheduleUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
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
    code = serializers.CharField()
    sort_order = serializers.IntegerField()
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
    call_time_label = serializers.CharField(max_length=100, required=False, allow_blank=True)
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
    setup_label = serializers.CharField(max_length=100, required=False, allow_blank=True)
    scene_number = serializers.CharField(max_length=50, trim_whitespace=True)
    time_of_day = serializers.ChoiceField(
        choices=ShootingDayScene.TimeOfDay.choices,
        required=False,
        default=ShootingDayScene.TimeOfDay.DAY,
    )
    scene_description = serializers.CharField(required=False, allow_blank=True)
    shoot_timing = serializers.CharField(max_length=100, required=False, allow_blank=True)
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
    makeup_time = serializers.CharField(max_length=80, required=False, allow_blank=True)
    on_set_time = serializers.CharField(max_length=80, required=False, allow_blank=True)
    sort_order = serializers.IntegerField(min_value=0, required=False)


class ShootingInfoEquipmentInputSerializer(serializers.Serializer):
    equipment_type = serializers.ChoiceField(
        choices=ShootingDayEquipmentRequirement.EquipmentType.choices,
        required=False,
        default=ShootingDayEquipmentRequirement.EquipmentType.CAMERA,
    )
    equipment_name = serializers.CharField(max_length=200, trim_whitespace=True)
    quantity = serializers.IntegerField(min_value=1, required=False, default=1)
    notes = serializers.CharField(required=False, allow_blank=True)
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

class AddDayDepartmentSerializer(serializers.Serializer):
    production_department_id = serializers.IntegerField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class EstimateItemComponentInputSerializer(serializers.Serializer):
    component_type = serializers.ChoiceField(
        choices=ScheduleEstimateItemComponent.ComponentType.choices,
        required=False,
        default=ScheduleEstimateItemComponent.ComponentType.OTHER,
    )
    label = serializers.CharField(max_length=100, trim_whitespace=True)
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    sort_order = serializers.IntegerField(min_value=0, required=False)


class EstimateItemInputSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    group_label = serializers.CharField(
        max_length=150,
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
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True,
        default="",
    )
    rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    sort_order = serializers.IntegerField(min_value=0, required=False)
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
    sort_order = serializers.IntegerField(min_value=0, required=False)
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
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class DaySubcategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)


class SingleEstimateItemCreateSerializer(EstimateItemInputSerializer):
    id = None
    reason = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default="",
    )


class SingleEstimateItemUpdateSerializer(serializers.Serializer):
    subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    group_label = serializers.CharField(max_length=150, required=False, allow_blank=True)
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
        required=False,
        allow_null=True,
    )
    unit = serializers.CharField(max_length=50, required=False, allow_blank=True)
    rate = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    fixed_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    sort_order = serializers.IntegerField(min_value=0, required=False)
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
    code = serializers.CharField()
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
        required=False,
        allow_null=True,
    )


class SharedCostCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, trim_whitespace=True)
    production_department_id = serializers.IntegerField()
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    total_amount = serializers.DecimalField(max_digits=18, decimal_places=2)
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


class SharedCostUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, trim_whitespace=True, required=False)
    production_department_id = serializers.IntegerField(required=False)
    subcategory_template_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    custom_subcategory_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )
    total_amount = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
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
# REVISION HISTORY & COMPARISON SERIALIZERS
# ============================================================

class ScheduleEstimateRevisionOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    schedule_id = serializers.IntegerField()
    shooting_day_id = serializers.IntegerField(allow_null=True)
    day_number = serializers.IntegerField(allow_null=True)
    day_department_id = serializers.IntegerField(allow_null=True)
    estimate_item_id = serializers.IntegerField(allow_null=True)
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


class ScheduleComparisonOutputSerializer(serializers.Serializer):
    schedule_id = serializers.IntegerField()
    schedule_name = serializers.CharField()
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    has_expense_module = serializers.BooleanField()
    summary = serializers.DictField()
    departments = serializers.ListField(child=serializers.DictField())
    shooting_days = serializers.ListField(child=serializers.DictField())
    unplanned_expenses = serializers.ListField(child=serializers.DictField())