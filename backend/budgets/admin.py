from django.contrib import admin

from .models import (
    DepartmentBudget,
    DepartmentTemplate,
    ProductionCustomDepartment,
)


@admin.register(DepartmentTemplate)
class DepartmentTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "code",
        "sort_order",
        "is_active",
    )
    list_filter = ("is_active",)
    search_fields = ("name", "code", "description")
    ordering = ("sort_order", "name", "id")


@admin.register(ProductionCustomDepartment)
class ProductionCustomDepartmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "production",
        "name",
        "code",
        "is_active",
        "sort_order",
        "updated_at",
    )
    list_filter = ("is_active", "production")
    search_fields = (
        "name",
        "code",
        "description",
        "production__name",
        "production__code",
    )
    ordering = ("production", "sort_order", "name", "id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(DepartmentBudget)
class DepartmentBudgetAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "production",
        "department_template",
        "custom_department",
        "name",
        "code",
        "allocated_amount",
        "is_active",
        "sort_order",
        "updated_at",
    )
    list_filter = ("is_active", "production")
    search_fields = (
        "name",
        "code",
        "description",
        "production__name",
        "production__code",
    )
    ordering = ("production", "sort_order", "name", "id")
    readonly_fields = ("created_at", "updated_at")