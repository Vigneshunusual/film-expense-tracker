from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from productions.permissions import get_membership

from .permissions import CanManageProductionBudget
from .serializers import (
    BulkDepartmentAllocationUpdateSerializer,
    DepartmentBudgetCreateSerializer,
    DepartmentBudgetSerializer,
    ProductionBudgetOverviewSerializer,
)
from .services import (
    add_or_create_department_budget,
    bulk_update_production_budgets,
    get_production_budget_overview,
)


def _get_request_organization(request):
    """Resolve the authenticated user's organization from their membership."""
    membership = get_membership(request.user)
    if membership is None:
        raise PermissionDenied("A valid organization membership is required.")
    return membership.organization


class ProductionBudgetOverviewView(APIView):
    """
    GET: Return production budget summary and merged department overview list.
    PATCH: Atomically save bulk department allocation changes.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def get(self, request, production_id):
        organization = _get_request_organization(request)
        search = request.query_params.get("search", "")
        allocation_filter = (
            request.query_params.get("filter")
            or request.query_params.get("allocation_filter")
            or "all"
        )
        overview = get_production_budget_overview(
            production_id,
            organization,
            search=search,
            allocation_filter=allocation_filter,
        )
        serializer = ProductionBudgetOverviewSerializer(overview)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = BulkDepartmentAllocationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        overview = bulk_update_production_budgets(
            production_id,
            organization,
            departments=serializer.validated_data["departments"],
        )
        output_serializer = ProductionBudgetOverviewSerializer(overview)
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class DepartmentBudgetListCreateView(APIView):
    """
    POST: Select a built-in department template or create a custom department.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = DepartmentBudgetCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        template_id = serializer.validated_data.get("department_template_id")
        department_budget, created = add_or_create_department_budget(
            production_id,
            organization,
            department_template_id=template_id,
            name=serializer.validated_data.get("name", ""),
            description=serializer.validated_data.get("description", ""),
            sort_order=serializer.validated_data.get("sort_order"),
            reuse_existing_active=template_id is not None,
            return_created=True,
        )
        output_serializer = DepartmentBudgetSerializer(department_budget)
        return Response(
            output_serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )