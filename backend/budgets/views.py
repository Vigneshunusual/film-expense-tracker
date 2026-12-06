from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from productions.permissions import get_membership


from .permissions import (
    CanManageProductionBudget,
    CanViewProductionBudget,
)
from .serializers import (
    DepartmentBudgetCreateSerializer,
    DepartmentBudgetDetailSerializer,
    DepartmentBudgetSerializer,
    DepartmentBudgetUpdateSerializer,
    ProductionBudgetOverviewSerializer,
    SubcategoryBudgetCreateSerializer,
    SubcategoryBudgetSerializer,
    SubcategoryBudgetUpdateSerializer,
)
from .services import (
    add_or_create_department_budget,
    add_subcategory_budget,
    get_department_budget_detail,
    get_production_budget_overview,
    list_department_budgets,
    restore_department_budget,
    restore_subcategory_budget,
    save_department_subcategories,
    soft_remove_department_budget,
    soft_remove_subcategory_budget,
    update_subcategory_budget,
)


def _require_membership(user):
    membership = get_membership(user)
    if membership is None:
        raise PermissionDenied("A valid organization membership is required.")
    return membership


def _parse_bool_param(value):
    return (value or "").strip().lower() in ("1", "true", "yes")


# ============================================================
# SCREEN 1: PRODUCTION BUDGET HOME & DEPARTMENT SELECTION
# ============================================================

class ProductionBudgetOverviewView(APIView):
    """
    Budget Home screen endpoint for a single production.
    Supports ?search=... and ?filter=all|allocated|not_allocated.
    """

    permission_classes = [IsAuthenticated, CanViewProductionBudget]

    def get(self, request, production_id):
        membership = _require_membership(request.user)
        search = request.query_params.get("search", "")
        allocation_filter = request.query_params.get("filter", "all")

        overview = get_production_budget_overview(
            production_id,
            membership.organization,
            search=search,
            allocation_filter=allocation_filter,
        )
        serializer = ProductionBudgetOverviewSerializer(overview)
        return Response(serializer.data, status=status.HTTP_200_OK)


class DepartmentBudgetListCreateView(APIView):
    """
    GET:  List DepartmentBudget records belonging to a production.
    POST: Select a predefined department (creates if needed or returns the
          existing ID without duplicating) or create a custom department.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def get(self, request, production_id):
        membership = _require_membership(request.user)
        include_inactive = _parse_bool_param(
            request.query_params.get("include_inactive")
        )
        search = request.query_params.get("search", "")
        allocation_filter = request.query_params.get("filter", "all")

        departments = list_department_budgets(
            production_id,
            membership.organization,
            include_inactive=include_inactive,
            search=search,
            allocation_filter=allocation_filter,
        )
        serializer = DepartmentBudgetSerializer(departments, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id):
        membership = _require_membership(request.user)
        input_serializer = DepartmentBudgetCreateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        template_id = input_serializer.validated_data.get(
            "department_template_id"
        )

        department, created = add_or_create_department_budget(
            production_id,
            membership.organization,
            department_template_id=template_id,
            name=input_serializer.validated_data.get("name", ""),
            sort_order=input_serializer.validated_data.get("sort_order"),
            reuse_existing_active=template_id is not None,
            return_created=True,
        )
        output_serializer = DepartmentBudgetSerializer(department)
        response_status = (
            status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )
        return Response(output_serializer.data, status=response_status)


# ============================================================
# SCREEN 2: DEPARTMENT DETAILS & SUBCATEGORY ALLOCATIONS
# ============================================================

class DepartmentBudgetDetailView(APIView):
    """
    GET:    Return department details, subcategories, available built-in
            subcategories, and production budget summary (Screen 2).
    PATCH:  Save subcategory allocations (`items`) and/or update custom
            department name or sort order in one atomic transaction.
    DELETE: Soft-remove department (only allowed when allocation is 0.00).
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def get(self, request, production_id, department_id):
        membership = _require_membership(request.user)
        include_inactive = _parse_bool_param(
            request.query_params.get("include_inactive_subcategories")
        )
        detail = get_department_budget_detail(
            production_id,
            department_id,
            membership.organization,
            include_inactive_subcategories=include_inactive,
        )
        serializer = DepartmentBudgetDetailSerializer(detail)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, production_id, department_id):
        membership = _require_membership(request.user)
        input_serializer = DepartmentBudgetUpdateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        detail = save_department_subcategories(
            production_id,
            department_id,
            membership.organization,
            items=input_serializer.validated_data.get("items"),
            name=input_serializer.validated_data.get("name"),
            sort_order=input_serializer.validated_data.get("sort_order"),
        )
        output_serializer = DepartmentBudgetDetailSerializer(detail)
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, department_id):
        membership = _require_membership(request.user)
        department = soft_remove_department_budget(
            production_id,
            department_id,
            membership.organization,
        )
        return Response(
            {
                "message": "Department removed from this production budget.",
                "department": DepartmentBudgetSerializer(department).data,
            },
            status=status.HTTP_200_OK,
        )


class DepartmentBudgetRestoreView(APIView):
    """
    Restore a soft-removed department inside a production.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id, department_id):
        membership = _require_membership(request.user)
        department = restore_department_budget(
            production_id,
            department_id,
            membership.organization,
        )
        return Response(
            {
                "message": "Department restored successfully.",
                "department": DepartmentBudgetSerializer(department).data,
            },
            status=status.HTTP_200_OK,
        )


class SubcategoryBudgetCreateView(APIView):
    """
    Add a built-in subcategory (for built-in departments) or create a custom
    subcategory under a production department.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id, department_id):
        membership = _require_membership(request.user)
        input_serializer = SubcategoryBudgetCreateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        subcategory = add_subcategory_budget(
            production_id,
            department_id,
            membership.organization,
            subcategory_template_id=input_serializer.validated_data.get(
                "subcategory_template_id"
            ),
            name=input_serializer.validated_data.get("name", ""),
            allocated_amount=input_serializer.validated_data.get(
                "allocated_amount",
                0,
            ),
            sort_order=input_serializer.validated_data.get("sort_order"),
        )
        output_serializer = SubcategoryBudgetSerializer(subcategory)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class SubcategoryBudgetDetailView(APIView):
    """
    PATCH:  Update allocated amount, sort order, or custom subcategory name.
    DELETE: Soft-remove subcategory (only allowed when allocation is 0.00).
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def patch(self, request, production_id, department_id, subcategory_id):
        membership = _require_membership(request.user)
        input_serializer = SubcategoryBudgetUpdateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        subcategory = update_subcategory_budget(
            production_id,
            department_id,
            subcategory_id,
            membership.organization,
            name=input_serializer.validated_data.get("name"),
            allocated_amount=input_serializer.validated_data.get(
                "allocated_amount"
            ),
            sort_order=input_serializer.validated_data.get("sort_order"),
        )
        output_serializer = SubcategoryBudgetSerializer(subcategory)
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, department_id, subcategory_id):
        membership = _require_membership(request.user)
        subcategory = soft_remove_subcategory_budget(
            production_id,
            department_id,
            subcategory_id,
            membership.organization,
        )
        return Response(
            {
                "message": "Subcategory removed from department budget.",
                "subcategory": SubcategoryBudgetSerializer(subcategory).data,
            },
            status=status.HTTP_200_OK,
        )


class SubcategoryBudgetRestoreView(APIView):
    """
    Restore a soft-removed subcategory under an active department budget.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id, department_id, subcategory_id):
        membership = _require_membership(request.user)
        subcategory = restore_subcategory_budget(
            production_id,
            department_id,
            subcategory_id,
            membership.organization,
        )
        return Response(
            {
                "message": "Subcategory restored successfully.",
                "subcategory": SubcategoryBudgetSerializer(subcategory).data,
            },
            status=status.HTTP_200_OK,
        )