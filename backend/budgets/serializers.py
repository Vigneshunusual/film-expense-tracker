from rest_framework import serializers

from .models import (
    DepartmentBudget,
    DepartmentSubcategoryTemplate,
    DepartmentTemplate,
    SubcategoryBudget,
)
from .services import MAX_ALLOCATED_AMOUNT, ZERO

_DECIMAL_OUTPUT_FIELD = serializers.DecimalField(
    max_digits=18,
    decimal_places=2,
    read_only=True,
)


def _validate_unique_batch_items(items):
    seen_ids = set()
    seen_template_ids = set()
    for entry in items:
        sub_id = entry.get("id")
        if sub_id is not None:
            if sub_id in seen_ids:
                raise serializers.ValidationError(
                    f"Duplicate subcategory id {sub_id} in save payload."
                )
            seen_ids.add(sub_id)

        tmpl_id = entry.get("subcategory_template_id")
        if tmpl_id is not None:
            if tmpl_id in seen_template_ids:
                raise serializers.ValidationError(
                    f"Duplicate subcategory_template_id {tmpl_id} in save payload."
                )
            seen_template_ids.add(tmpl_id)
    return items


# ============================================================
# SHARED BUILT-IN TEMPLATE SERIALIZERS (READ-ONLY)
# ============================================================

class DepartmentSubcategoryTemplateSerializer(serializers.ModelSerializer):
    department_template_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = DepartmentSubcategoryTemplate
        fields = [
            "id",
            "department_template_id",
            "name",
            "code",
            "sort_order",
        ]
        read_only_fields = fields


class DepartmentTemplateSerializer(serializers.ModelSerializer):
    subcategories = serializers.SerializerMethodField()
    subcategory_count = serializers.SerializerMethodField()

    class Meta:
        model = DepartmentTemplate
        fields = [
            "id",
            "name",
            "code",
            "description",
            "sort_order",
            "subcategory_count",
            "subcategories",
        ]
        read_only_fields = fields

    def _get_active_subcategories(self, obj):
        prefetched = getattr(obj, "active_subcategory_templates", None)
        if prefetched is not None:
            return prefetched
        return list(
            obj.subcategory_templates.filter(is_active=True).order_by(
                "sort_order", "name"
            )
        )

    def get_subcategory_count(self, obj):
        annotated_count = getattr(obj, "active_subcategory_count", None)
        if annotated_count is not None:
            return annotated_count
        return len(self._get_active_subcategories(obj))

    def get_subcategories(self, obj):
        return DepartmentSubcategoryTemplateSerializer(
            self._get_active_subcategories(obj),
            many=True,
        ).data


# ============================================================
# SUMMARY & BUDGET HOME OVERVIEW SERIALIZERS
# ============================================================

class ProductionBudgetSummarySerializer(serializers.Serializer):
    production_id = serializers.IntegerField(read_only=True)
    production_name = serializers.CharField(read_only=True)
    production_code = serializers.CharField(read_only=True)
    production_status = serializers.CharField(read_only=True)
    total_budget = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
        read_only=True,
    )
    total_allocated = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        read_only=True,
    )
    unallocated = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
        read_only=True,
    )
    is_budget_configured = serializers.BooleanField(read_only=True)
    is_read_only = serializers.BooleanField(read_only=True)


class BudgetOverviewDepartmentSerializer(serializers.Serializer):
    department_budget_id = serializers.IntegerField(allow_null=True, read_only=True)
    department_template_id = serializers.IntegerField(allow_null=True, read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    is_custom = serializers.BooleanField(read_only=True)
    is_selected = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        read_only=True,
    )
    subcategory_count = serializers.IntegerField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)


class ProductionBudgetOverviewSerializer(serializers.Serializer):
    summary = ProductionBudgetSummarySerializer(read_only=True)
    departments = BudgetOverviewDepartmentSerializer(many=True, read_only=True)


# ============================================================
# PRODUCTION DEPARTMENT & SUBCATEGORY SERIALIZERS
# ============================================================

class DepartmentBudgetSerializer(serializers.ModelSerializer):
    production_id = serializers.IntegerField(read_only=True)
    department_template_id = serializers.IntegerField(read_only=True)
    department_template_name = serializers.SerializerMethodField()
    is_custom = serializers.SerializerMethodField()
    allocated_amount = serializers.SerializerMethodField()
    subcategory_count = serializers.SerializerMethodField()

    class Meta:
        model = DepartmentBudget
        fields = [
            "id",
            "production_id",
            "department_template_id",
            "department_template_name",
            "is_custom",
            "name",
            "code",
            "allocated_amount",
            "subcategory_count",
            "is_active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_department_template_name(self, obj):
        if obj.department_template_id is None:
            return None
        return obj.department_template.name

    def get_is_custom(self, obj):
        return obj.department_template_id is None

    def get_allocated_amount(self, obj):
        # Prefer service queryset annotation to avoid N+1 queries.
        amount = getattr(obj, "total_allocated", None)
        if amount is None:
            amount = obj.allocated_amount
        return _DECIMAL_OUTPUT_FIELD.to_representation(amount)

    def get_subcategory_count(self, obj):
        count = getattr(obj, "active_subcategory_count", None)
        if count is not None:
            return count
        prefetched = getattr(obj, "prefetched_subcategories", None)
        if prefetched is not None:
            return sum(1 for item in prefetched if item.is_active)
        return obj.subcategory_budgets.filter(is_active=True).count()


class DepartmentBudgetCreateSerializer(serializers.Serializer):
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    sort_order = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
    )

    def validate(self, attrs):
        template_id = attrs.get("department_template_id")
        cleaned_name = (attrs.get("name") or "").strip()

        if template_id is None and not cleaned_name:
            raise serializers.ValidationError(
                {
                    "name": (
                        "Department name is required when creating a custom "
                        "department."
                    )
                }
            )

        if "name" in attrs:
            attrs["name"] = cleaned_name
        return attrs


class SubcategoryBatchItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    subcategory_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        min_value=ZERO,
        max_value=MAX_ALLOCATED_AMOUNT,
    )
    sort_order = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
    )

    def validate(self, attrs):
        sub_id = attrs.get("id")
        tmpl_id = attrs.get("subcategory_template_id")

        if sub_id is not None and tmpl_id is not None:
            raise serializers.ValidationError(
                "Provide either id or subcategory_template_id, not both."
            )

        if "name" in attrs:
            attrs["name"] = attrs["name"].strip()
            if not attrs["name"]:
                raise serializers.ValidationError(
                    {"name": "Subcategory name cannot be empty."}
                )
        elif sub_id is None and tmpl_id is None:
            raise serializers.ValidationError(
                {
                    "name": (
                        "Subcategory name is required when creating a custom "
                        "subcategory."
                    )
                }
            )

        return attrs


class DepartmentBudgetUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, max_length=150)
    sort_order = serializers.IntegerField(required=False, min_value=0)
    items = SubcategoryBatchItemSerializer(
        many=True,
        required=False,
        allow_empty=True,
    )

    def validate_items(self, value):
        return _validate_unique_batch_items(value)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide at least one field or subcategory item to update."
            )
        if "name" in attrs:
            attrs["name"] = attrs["name"].strip()
            if not attrs["name"]:
                raise serializers.ValidationError(
                    {"name": "Department name cannot be empty."}
                )
        return attrs


class SubcategoryBudgetSerializer(serializers.ModelSerializer):
    department_budget_id = serializers.IntegerField(read_only=True)
    subcategory_template_id = serializers.IntegerField(read_only=True)
    is_custom = serializers.SerializerMethodField()

    class Meta:
        model = SubcategoryBudget
        fields = [
            "id",
            "department_budget_id",
            "subcategory_template_id",
            "is_custom",
            "name",
            "code",
            "allocated_amount",
            "is_active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_is_custom(self, obj):
        return obj.subcategory_template_id is None


class DepartmentBudgetDetailSerializer(serializers.Serializer):
    summary = ProductionBudgetSummarySerializer(read_only=True)
    department = DepartmentBudgetSerializer(read_only=True)
    subcategories = SubcategoryBudgetSerializer(many=True, read_only=True)
    available_subcategory_templates = DepartmentSubcategoryTemplateSerializer(
        many=True,
        read_only=True,
    )


class SubcategoryBudgetCreateSerializer(serializers.Serializer):
    subcategory_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        default=ZERO,
        min_value=ZERO,
        max_value=MAX_ALLOCATED_AMOUNT,
    )
    sort_order = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
    )

    def validate(self, attrs):
        template_id = attrs.get("subcategory_template_id")
        cleaned_name = (attrs.get("name") or "").strip()

        if template_id is None and not cleaned_name:
            raise serializers.ValidationError(
                {
                    "name": (
                        "Subcategory name is required when creating a custom "
                        "subcategory."
                    )
                }
            )

        if "name" in attrs:
            attrs["name"] = cleaned_name
        return attrs


class SubcategoryBudgetUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, max_length=150)
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        min_value=ZERO,
        max_value=MAX_ALLOCATED_AMOUNT,
    )
    sort_order = serializers.IntegerField(required=False, min_value=0)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide at least one field to update."
            )
        if "name" in attrs:
            attrs["name"] = attrs["name"].strip()
            if not attrs["name"]:
                raise serializers.ValidationError(
                    {"name": "Subcategory name cannot be empty."}
                )
        return attrs


class DepartmentBudgetBatchSaveSerializer(serializers.Serializer):
    items = SubcategoryBatchItemSerializer(many=True, allow_empty=True)

    def validate_items(self, value):
        return _validate_unique_batch_items(value)