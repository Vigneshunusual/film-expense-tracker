from decimal import Decimal

from django.contrib import admin
from django.db.models import Q, Sum

from .models import (
    DepartmentBudget,
    DepartmentSubcategoryTemplate,
    DepartmentTemplate,
    SubcategoryBudget,
)


class DepartmentSubcategoryTemplateInline(admin.TabularInline):
    model = DepartmentSubcategoryTemplate
    extra = 0
    fields = ("name", "code", "is_active", "sort_order", "created_at")
    readonly_fields = ("created_at",)
    ordering = ("sort_order", "name")


@admin.register(DepartmentTemplate)
class DepartmentTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "is_active",
        "sort_order",
        "created_at",
    )
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    ordering = ("sort_order", "name")
    inlines = (DepartmentSubcategoryTemplateInline,)

    def get_readonly_fields(self, request, obj=None):
        # Keep seeded/existing template codes immutable once created.
        if obj is not None:
            return ("code", "created_at")
        return ("created_at",)


@admin.register(DepartmentSubcategoryTemplate)
class DepartmentSubcategoryTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "department_template",
        "is_active",
        "sort_order",
        "created_at",
    )
    list_filter = ("is_active", "department_template")
    search_fields = (
        "name",
        "code",
        "department_template__name",
        "department_template__code",
    )
    list_select_related = ("department_template",)
    ordering = ("department_template__sort_order", "sort_order", "name")

    def get_readonly_fields(self, request, obj=None):
        if obj is not None:
            return ("code", "created_at")
        return ("created_at",)


class SubcategoryBudgetInline(admin.TabularInline):
    model = SubcategoryBudget
    extra = 0
    fields = (
        "name",
        "code",
        "subcategory_template",
        "allocated_amount",
        "is_active",
        "sort_order",
    )
    # Code is auto-generated from template or name; prevent manual edits.
    readonly_fields = ("code",)
    ordering = ("sort_order", "name")


@admin.register(DepartmentBudget)
class DepartmentBudgetAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "production",
        "department_template",
        "is_custom",
        "display_allocated_amount",
        "is_active",
        "sort_order",
    )
    list_filter = ("is_active", "production")
    search_fields = (
        "name",
        "code",
        "production__name",
        "production__code",
        "department_template__name",
    )
    list_select_related = ("production", "department_template")
    ordering = ("production", "sort_order", "name")
    inlines = (SubcategoryBudgetInline,)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        # Annotate with a distinct name (not `allocated_amount`, which is a @property)
        # to avoid N+1 queries in the admin changelist.
        return queryset.annotate(
            annotated_allocated=Sum(
                "subcategory_budgets__allocated_amount",
                filter=Q(subcategory_budgets__is_active=True),
                default=Decimal("0.00"),
            )
        )

    @admin.display(description="Allocated Amount", ordering="annotated_allocated")
    def display_allocated_amount(self, obj):
        return getattr(obj, "annotated_allocated", obj.allocated_amount)

    @admin.display(boolean=True, description="Custom")
    def is_custom(self, obj):
        return obj.department_template_id is None

    def get_readonly_fields(self, request, obj=None):
        if obj is not None:
            return ("code", "allocated_amount", "created_at", "updated_at")
        return ("allocated_amount", "created_at", "updated_at")


@admin.register(SubcategoryBudget)
class SubcategoryBudgetAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "department_budget",
        "subcategory_template",
        "allocated_amount",
        "is_active",
        "sort_order",
    )
    list_filter = ("is_active", "department_budget__production")
    search_fields = (
        "name",
        "code",
        "department_budget__name",
        "department_budget__production__name",
        "subcategory_template__name",
    )
    list_select_related = (
        "department_budget",
        "department_budget__production",
        "subcategory_template",
    )
    ordering = ("department_budget", "sort_order", "name")

    def get_readonly_fields(self, request, obj=None):
        if obj is not None:
            return ("code", "created_at", "updated_at")
        return ("created_at", "updated_at")