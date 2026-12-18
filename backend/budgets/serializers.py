from rest_framework import serializers

from .models import DepartmentBudget, DepartmentTemplate
from .services import (
    MAX_ALLOCATED_AMOUNT,
    MAX_DESCRIPTION_LENGTH,
    ZERO,
    is_department_identity_active,
    resolve_department_description,
)


class DepartmentTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentTemplate
        fields = [
            "id",
            "name",
            "code",
            "description",
            "is_active",
            "sort_order",
        ]
        read_only_fields = fields


class ProductionBudgetSummarySerializer(serializers.Serializer):
    production_id = serializers.IntegerField()
    production_name = serializers.CharField()
    production_code = serializers.CharField()
    production_status = serializers.CharField()
    total_budget = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    total_allocated = serializers.DecimalField(max_digits=18, decimal_places=2)
    unallocated = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    department_count = serializers.IntegerField()
    active_department_count = serializers.IntegerField()
    total_department_count = serializers.IntegerField()
    allocation_status = serializers.CharField()
    is_budget_configured = serializers.BooleanField()
    is_read_only = serializers.BooleanField()


class BudgetOverviewDepartmentSerializer(serializers.Serializer):
    department_budget_id = serializers.IntegerField(allow_null=True)
    department_key = serializers.CharField()
    source_type = serializers.CharField()
    department_template_id = serializers.IntegerField(allow_null=True)
    custom_department_id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    code = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    is_custom = serializers.BooleanField()
    is_selected = serializers.BooleanField()
    is_active = serializers.BooleanField()
    is_department_active = serializers.BooleanField()
    has_budget_allocation = serializers.BooleanField()
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    sort_order = serializers.IntegerField()


class ProductionBudgetOverviewSerializer(serializers.Serializer):
    summary = ProductionBudgetSummarySerializer()
    departments = BudgetOverviewDepartmentSerializer(many=True)


class ProductionCustomDepartmentOutputSerializer(serializers.Serializer):
    department_key = serializers.CharField()
    source_type = serializers.CharField()
    production_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    custom_department_id = serializers.IntegerField(allow_null=True)
    department_budget_id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    code = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    is_custom = serializers.BooleanField()
    is_active = serializers.BooleanField()
    is_department_active = serializers.BooleanField()
    is_allocation_active = serializers.BooleanField()
    has_budget_allocation = serializers.BooleanField()
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    sort_order = serializers.IntegerField()
    created_at = serializers.DateTimeField(allow_null=True)
    updated_at = serializers.DateTimeField(allow_null=True)


class DepartmentSelectionOutputSerializer(
    ProductionCustomDepartmentOutputSerializer
):
    id = serializers.IntegerField(
        source="department_budget_id",
        allow_null=True,
    )


class DepartmentBudgetSerializer(serializers.ModelSerializer):
    production_id = serializers.IntegerField(read_only=True)
    department_budget_id = serializers.IntegerField(
        source="id",
        read_only=True,
    )
    department_template_id = serializers.IntegerField(
        read_only=True,
        allow_null=True,
    )
    custom_department_id = serializers.SerializerMethodField()
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    department_key = serializers.SerializerMethodField()
    source_type = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    is_custom = serializers.SerializerMethodField()
    is_department_active = serializers.SerializerMethodField()
    has_budget_allocation = serializers.SerializerMethodField()
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = DepartmentBudget
        fields = [
            "id",
            "department_budget_id",
            "department_key",
            "source_type",
            "production_id",
            "department_template_id",
            "custom_department_id",
            "name",
            "code",
            "description",
            "is_custom",
            "has_budget_allocation",
            "allocated_amount",
            "is_active",
            "is_department_active",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_custom_department_id(self, obj):
        if (
            obj.custom_department_id is not None
            and obj.department_template_id is None
        ):
            return obj.custom_department_id
        return None

    def get_department_key(self, obj):
        if obj.department_template_id is not None:
            return f"DT:{obj.department_template_id}"
        if obj.custom_department_id is not None:
            return f"CD:{obj.custom_department_id}"
        return f"DB:{obj.id}"

    def get_source_type(self, obj):
        return "CUSTOM" if obj.department_template_id is None else "BUILTIN"

    def get_description(self, obj):
        return resolve_department_description(obj)

    def get_is_custom(self, obj):
        return obj.department_template_id is None

    def get_is_department_active(self, obj):
        return is_department_identity_active(
            obj.custom_department if obj.custom_department_id is not None else None
        )

    def get_has_budget_allocation(self, obj):
        return True


class ManageDepartmentListItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True)
    department_budget_id = serializers.IntegerField(allow_null=True)
    department_key = serializers.CharField()
    source_type = serializers.CharField()
    production_id = serializers.IntegerField()
    department_template_id = serializers.IntegerField(allow_null=True)
    custom_department_id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    description = serializers.CharField(allow_blank=True)
    is_custom = serializers.BooleanField()
    has_budget_allocation = serializers.BooleanField()
    allocated_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        allow_null=True,
    )
    is_active = serializers.BooleanField()
    is_department_active = serializers.BooleanField()
    is_allocation_active = serializers.BooleanField()
    status = serializers.ChoiceField(
        choices=["ACTIVE", "NOT_ADDED", "INACTIVE"]
    )
    sort_order = serializers.IntegerField()
    created_at = serializers.DateTimeField(allow_null=True)
    updated_at = serializers.DateTimeField(allow_null=True)


class ProductionCustomDepartmentCreateSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=150,
    )
    code = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
        max_length=100,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
        max_length=MAX_DESCRIPTION_LENGTH,
    )
    initial_amount = serializers.DecimalField(
        required=False,
        allow_null=True,
        default=ZERO,
        max_digits=18,
        decimal_places=2,
        min_value=ZERO,
        max_value=MAX_ALLOCATED_AMOUNT,
    )
    sort_order = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
    )

    def to_internal_value(self, data):
        if hasattr(data, "get") and data.get("initial_amount") == "":
            copied = data.copy()
            copied["initial_amount"] = None
            data = copied
        return super().to_internal_value(data)

    def validate_name(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("Department name is required.")
        return cleaned

    def validate_code(self, value):
        return (value or "").strip().upper()

    def validate_description(self, value):
        return (value or "").strip()

    def validate_initial_amount(self, value):
        return ZERO if value is None else value


class ProductionCustomDepartmentUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=False,
        allow_blank=False,
        max_length=150,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=MAX_DESCRIPTION_LENGTH,
    )
    sort_order = serializers.IntegerField(
        required=False,
        allow_null=False,
        min_value=0,
    )

    def validate_name(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("Department name is required.")
        return cleaned

    def validate_description(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide at least one field to update (name, description, or sort_order)."
            )
        return attrs


class DepartmentBudgetCreateSerializer(serializers.Serializer):
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    custom_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
        max_length=MAX_DESCRIPTION_LENGTH,
    )
    sort_order = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
    )

    def validate(self, attrs):
        template_id = attrs.get("department_template_id")
        custom_id = attrs.get("custom_department_id")
        cleaned_name = (attrs.get("name") or "").strip()
        cleaned_description = (attrs.get("description") or "").strip()

        provided = sum(
            [
                template_id is not None,
                custom_id is not None,
                bool(cleaned_name),
            ]
        )
        if provided != 1:
            raise serializers.ValidationError(
                "Provide exactly one of department_template_id, custom_department_id, or a custom department name."
            )
        if cleaned_description:
            raise serializers.ValidationError(
                {
                    "description": (
                        "Department descriptions can only be added or edited in Manage Departments."
                    )
                }
            )

        attrs["name"] = cleaned_name
        attrs["description"] = ""
        return attrs


class DepartmentBudgetDescriptionUpdateSerializer(serializers.Serializer):
    description = serializers.CharField(
        required=True,
        allow_blank=True,
        allow_null=True,
        max_length=MAX_DESCRIPTION_LENGTH,
    )

    def validate_description(self, value):
        return (value or "").strip()


class BulkDepartmentAllocationItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    department_template_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    custom_department_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
    )
    allocated_amount = serializers.DecimalField(
        required=True,
        max_digits=18,
        decimal_places=2,
        min_value=ZERO,
        max_value=MAX_ALLOCATED_AMOUNT,
    )

    def validate(self, attrs):
        dept_id = attrs.get("id")
        template_id = attrs.get("department_template_id")
        custom_id = attrs.get("custom_department_id")

        provided = sum(
            val is not None for val in (dept_id, template_id, custom_id)
        )
        if provided != 1:
            raise serializers.ValidationError(
                "Each item must provide exactly one of id, department_template_id, or custom_department_id."
            )

        return attrs


class BulkDepartmentAllocationUpdateSerializer(serializers.Serializer):
    departments = BulkDepartmentAllocationItemSerializer(
        many=True,
        allow_empty=False,
    )

    def validate_departments(self, items):
        seen_ids = set()
        seen_template_ids = set()
        seen_custom_ids = set()

        for item in items:
            dept_id = item.get("id")
            template_id = item.get("department_template_id")
            custom_id = item.get("custom_department_id")

            if dept_id is not None:
                if dept_id in seen_ids:
                    raise serializers.ValidationError(
                        "Duplicate department id values are not allowed in a single save request."
                    )
                seen_ids.add(dept_id)

            if template_id is not None:
                if template_id in seen_template_ids:
                    raise serializers.ValidationError(
                        "Duplicate department_template_id values are not allowed in a single save request."
                    )
                seen_template_ids.add(template_id)

            if custom_id is not None:
                if custom_id in seen_custom_ids:
                    raise serializers.ValidationError(
                        "Duplicate custom_department_id values are not allowed in a single save request."
                    )
                seen_custom_ids.add(custom_id)

        return items