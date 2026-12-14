from django.contrib import admin

from .models import (
    Schedule,
    ScheduleCustomSubcategory,
    ScheduleDayDepartment,
    ScheduleEstimateItem,
    ScheduleEstimateItemComponent,
    ScheduleEstimateRevision,
    ScheduleSharedCost,
    ScheduleSharedCostAllocation,
    ScheduleSubcategory,
    ScheduleSubcategoryTemplate,
    ShootingDay,
    ShootingDayArtist,
    ShootingDayCallSheet,
    ShootingDayEquipmentRequirement,
    ShootingDayLocation,
    ShootingDayScene,
)


@admin.register(ScheduleSubcategoryTemplate)
class ScheduleSubcategoryTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "department_template",
        "name",
        "code",
        "default_unit",
        "sort_order",
        "is_active",
    )
    list_filter = ("is_active", "department_template")
    search_fields = ("name", "code", "department_template__name")
    ordering = ("department_template", "sort_order", "name", "id")


@admin.register(ScheduleCustomSubcategory)
class ScheduleCustomSubcategoryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "production",
        "department_budget",
        "name",
        "code",
        "is_active",
        "sort_order",
        "updated_at",
    )
    list_filter = ("is_active", "production")
    search_fields = ("name", "code", "production__name", "department_budget__name")
    ordering = ("production", "department_budget", "sort_order", "name", "id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Schedule)
class ScheduleAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "production",
        "schedule_number",
        "name",
        "status",
        "updated_at",
    )
    list_filter = ("status", "production")
    search_fields = ("name", "notes", "production__name", "production__code")
    ordering = ("production", "schedule_number", "id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ShootingDay)
class ShootingDayAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "schedule",
        "day_number",
        "is_extension",
        "shoot_date",
        "status",
    )
    list_filter = ("status", "is_extension")
    search_fields = ("schedule__name", "notes")
    ordering = ("schedule", "day_number", "id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ShootingDayCallSheet)
class ShootingDayCallSheetAdmin(admin.ModelAdmin):
    list_display = ("id", "shooting_day", "call_time_label", "updated_at")
    readonly_fields = ("updated_at",)


@admin.register(ShootingDayLocation)
class ShootingDayLocationAdmin(admin.ModelAdmin):
    list_display = ("id", "shooting_day", "location_name", "sort_order")


@admin.register(ShootingDayScene)
class ShootingDaySceneAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "shooting_day",
        "scene_number",
        "time_of_day",
        "scene_status",
        "sort_order",
    )
    list_filter = ("time_of_day", "scene_status")


@admin.register(ShootingDayArtist)
class ShootingDayArtistAdmin(admin.ModelAdmin):
    list_display = ("id", "shooting_day", "artist_name", "artist_category", "character_name")
    list_filter = ("artist_category",)


@admin.register(ShootingDayEquipmentRequirement)
class ShootingDayEquipmentRequirementAdmin(admin.ModelAdmin):
    list_display = ("id", "shooting_day", "equipment_type", "equipment_name", "quantity")
    list_filter = ("equipment_type",)


@admin.register(ScheduleDayDepartment)
class ScheduleDayDepartmentAdmin(admin.ModelAdmin):
    list_display = ("id", "shooting_day", "department_budget", "name", "code", "sort_order")
    search_fields = ("name", "code")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ScheduleSubcategory)
class ScheduleSubcategoryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "day_department",
        "name",
        "code",
        "subcategory_template",
        "custom_subcategory",
        "sort_order",
    )
    search_fields = ("name", "code")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ScheduleEstimateItem)
class ScheduleEstimateItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "subcategory",
        "item_name",
        "calculation_mode",
        "estimated_amount",
        "is_active",
    )
    list_filter = ("calculation_mode", "is_active")
    search_fields = ("item_name", "group_label", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ScheduleEstimateItemComponent)
class ScheduleEstimateItemComponentAdmin(admin.ModelAdmin):
    list_display = ("id", "estimate_item", "component_type", "label", "amount", "sort_order")
    list_filter = ("component_type",)


@admin.register(ScheduleSharedCost)
class ScheduleSharedCostAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "schedule",
        "title",
        "department_budget",
        "total_amount",
        "allocation_method",
    )
    list_filter = ("allocation_method",)
    search_fields = ("title", "notes")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ScheduleSharedCostAllocation)
class ScheduleSharedCostAllocationAdmin(admin.ModelAdmin):
    list_display = ("id", "shared_cost", "shooting_day", "allocated_amount")


@admin.register(ScheduleEstimateRevision)
class ScheduleEstimateRevisionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "schedule",
        "revision_number",
        "action_type",
        "department_name_snapshot",
        "subcategory_name_snapshot",
        "item_name_snapshot",
        "previous_amount",
        "new_amount",
        "changed_by",
        "created_at",
    )
    list_filter = ("action_type", "schedule")
    search_fields = (
        "department_name_snapshot",
        "subcategory_name_snapshot",
        "item_name_snapshot",
        "reason",
    )
    readonly_fields = (
        "production",
        "schedule",
        "shooting_day",
        "day_department",
        "estimate_item",
        "department_name_snapshot",
        "subcategory_name_snapshot",
        "item_name_snapshot",
        "revision_number",
        "action_type",
        "previous_amount",
        "new_amount",
        "previous_state",
        "new_state",
        "reason",
        "changed_by",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
