from django.contrib import admin

from .models import (
    DepartmentBudget,
    DepartmentTemplate,
    ProductionCustomDepartment,
    ProductionDepartmentDescription,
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

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj=obj))
        if obj is not None and "production" not in fields:
            fields.append("production")
        return fields


@admin.register(ProductionDepartmentDescription)
class ProductionDepartmentDescriptionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "production",
        "department_template",
        "updated_at",
    )
    list_filter = ("production",)
    search_fields = (
        "description",
        "department_template__name",
        "department_template__code",
        "production__name",
        "production__code",
    )
    ordering = ("production", "department_template_id", "id")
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
        "production__name",
        "production__code",
    )
    ordering = ("production", "sort_order", "name", "id")
    readonly_fields = ("created_at", "updated_at")

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj=obj))
        if obj is not None and "production" not in fields:
            fields.append("production")
        return fields

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "custom_department":
            object_id = (
                request.resolver_match.kwargs.get("object_id")
                if request.resolver_match
                else None
            )
            if object_id:
                existing = (
                    DepartmentBudget.objects.filter(pk=object_id)
                    .values_list("production_id", flat=True)
                    .first()
                )
                if existing is not None:
                    kwargs["queryset"] = ProductionCustomDepartment.objects.filter(
                        production_id=existing
                    )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        obj.full_clean()
        super().save_model(request, obj, form, change)