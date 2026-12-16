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
        "department_template",
        "display_name",
        "display_code",
        "is_active",
        "sort_order",
        "updated_at",
    )
    list_filter = ("is_active", "production")
    search_fields = (
        "name",
        "code",
        "description",
        "department_template__name",
        "department_template__code",
        "production__name",
        "production__code",
    )
    ordering = ("production", "sort_order", "name", "id")
    readonly_fields = ("created_at", "updated_at")
    list_select_related = ("production", "department_template")

    @admin.display(description="Name")
    def display_name(self, obj):
        return obj.effective_name

    @admin.display(description="Code")
    def display_code(self, obj):
        return obj.effective_code

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj=obj))
        if obj is not None:
            for field_name in ("production", "department_template"):
                if field_name not in fields:
                    fields.append(field_name)
        return fields

    def save_model(self, request, obj, form, change):
        obj.full_clean()
        super().save_model(request, obj, form, change)


@admin.register(DepartmentBudget)
class DepartmentBudgetAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "production",
        "custom_department",
        "display_name",
        "display_code",
        "allocated_amount",
        "is_active",
        "sort_order",
        "updated_at",
    )
    list_filter = ("is_active", "production")
    search_fields = (
        "custom_department__name",
        "custom_department__code",
        "custom_department__department_template__name",
        "custom_department__department_template__code",
        "production__name",
        "production__code",
    )
    ordering = ("production", "sort_order", "id")
    readonly_fields = ("created_at", "updated_at")
    list_select_related = (
        "production",
        "custom_department",
        "custom_department__department_template",
    )

    @admin.display(description="Department")
    def display_name(self, obj):
        return obj.name

    @admin.display(description="Code")
    def display_code(self, obj):
        return obj.code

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