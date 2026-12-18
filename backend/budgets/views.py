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
    DepartmentBudgetDescriptionUpdateSerializer,
    DepartmentBudgetSerializer,
    DepartmentSelectionOutputSerializer,
    ManageDepartmentListItemSerializer,
    ProductionBudgetOverviewSerializer,
    ProductionCustomDepartmentCreateSerializer,
    ProductionCustomDepartmentOutputSerializer,
    ProductionCustomDepartmentUpdateSerializer,
)
from .services import (
    ZERO,
    add_or_create_department_budget,
    bulk_update_production_budgets,
    create_production_custom_department,
    deactivate_builtin_department,
    deactivate_production_custom_department,
    get_production_budget_overview,
    list_production_custom_departments,
    list_production_department_budgets,
    restore_builtin_department,
    restore_department_budget,
    restore_production_custom_department,
    soft_delete_department_budget,
    update_builtin_department_description,
    update_department_budget_description,
    update_production_custom_department,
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
    GET: List combined active, not-added built-in, and inactive departments for Manage Departments.
    POST: Select a built-in department template or create a custom department.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def get(self, request, production_id):
        organization = _get_request_organization(request)
        departments = list_production_department_budgets(
            production_id,
            organization,
        )
        output_serializer = ManageDepartmentListItemSerializer(
            departments,
            many=True,
        )
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = DepartmentBudgetCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        template_id = serializer.validated_data.get("department_template_id")
        custom_id = serializer.validated_data.get("custom_department_id")
        result, created = add_or_create_department_budget(
            production_id,
            organization,
            department_template_id=template_id,
            custom_department_id=custom_id,
            name=serializer.validated_data.get("name", ""),
            description="",
            sort_order=serializer.validated_data.get("sort_order"),
            reuse_existing_active=True,
            return_created=True,
        )
        output_serializer = DepartmentSelectionOutputSerializer(result)
        return Response(
            output_serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ProductionCustomDepartmentListCreateView(APIView):
    """
    GET: List production-scoped custom departments (active only by default;
         pass ?include_inactive=true to include deactivated custom departments).
    POST: Create a new ProductionCustomDepartment and, if initial_amount > 0,
          atomically create its DepartmentBudget allocation.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def get(self, request, production_id):
        organization = _get_request_organization(request)
        include_inactive = (
            str(request.query_params.get("include_inactive", "")).lower()
            == "true"
        )
        items = list_production_custom_departments(
            production_id,
            organization,
            include_inactive=include_inactive,
        )
        output_serializer = ProductionCustomDepartmentOutputSerializer(
            items,
            many=True,
        )
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = ProductionCustomDepartmentCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        created_item = create_production_custom_department(
            production_id,
            organization,
            name=serializer.validated_data["name"],
            code=serializer.validated_data.get("code", ""),
            description=serializer.validated_data.get("description", ""),
            initial_amount=serializer.validated_data.get("initial_amount", ZERO),
            sort_order=serializer.validated_data.get("sort_order"),
        )
        output_serializer = ProductionCustomDepartmentOutputSerializer(
            created_item
        )
        return Response(
            output_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class ProductionCustomDepartmentDetailView(APIView):
    """
    PATCH: Update metadata on a ProductionCustomDepartment without altering allocations.
    DELETE: Soft-deactivate a ProductionCustomDepartment without deleting allocations.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def patch(self, request, production_id, custom_dept_id):
        organization = _get_request_organization(request)
        serializer = ProductionCustomDepartmentUpdateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        updated_item = update_production_custom_department(
            production_id,
            custom_dept_id,
            organization,
            name=serializer.validated_data.get("name"),
            description=serializer.validated_data.get("description"),
            sort_order=serializer.validated_data.get("sort_order"),
        )
        output_serializer = ProductionCustomDepartmentOutputSerializer(
            updated_item
        )
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, custom_dept_id):
        organization = _get_request_organization(request)
        deactivated_item = deactivate_production_custom_department(
            production_id,
            custom_dept_id,
            organization,
        )
        output_serializer = ProductionCustomDepartmentOutputSerializer(
            deactivated_item
        )
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class ProductionCustomDepartmentRestoreView(APIView):
    """
    POST: Explicitly restore an inactive ProductionCustomDepartment without
    creating DepartmentBudget or modifying existing allocated_amount.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id, custom_dept_id):
        organization = _get_request_organization(request)
        restored_item = restore_production_custom_department(
            production_id,
            custom_dept_id,
            organization,
        )
        output_serializer = ProductionCustomDepartmentOutputSerializer(
            restored_item
        )
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class BuiltinDepartmentManageView(APIView):
    """
    PATCH: Create, update, or clear a production-specific description override
    for a global built-in DepartmentTemplate without creating a DepartmentBudget
    or altering allocation amount / status.
    DELETE: Soft-deactivate a built-in department for one production without
    mutating the global DepartmentTemplate or historical allocations.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def patch(self, request, production_id, template_id):
        organization = _get_request_organization(request)
        serializer = DepartmentBudgetDescriptionUpdateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        updated_item = update_builtin_department_description(
            production_id,
            template_id,
            organization,
            description=serializer.validated_data["description"],
        )
        output_serializer = DepartmentSelectionOutputSerializer(updated_item)
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, template_id):
        organization = _get_request_organization(request)
        deactivated_item = deactivate_builtin_department(
            production_id,
            template_id,
            organization,
        )
        output_serializer = DepartmentSelectionOutputSerializer(deactivated_item)
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class BuiltinDepartmentRestoreView(APIView):
    """
    POST: Restore an inactive built-in department for one production.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id, template_id):
        organization = _get_request_organization(request)
        restored_item = restore_builtin_department(
            production_id,
            template_id,
            organization,
        )
        output_serializer = DepartmentSelectionOutputSerializer(restored_item)
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class DepartmentBudgetManageView(APIView):
    """
    PATCH: Update the production-specific description for one department.
    DELETE: Soft-delete (deactivate) one department when saved allocation is zero.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def patch(self, request, production_id, department_id):
        organization = _get_request_organization(request)
        serializer = DepartmentBudgetDescriptionUpdateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        department_budget = update_department_budget_description(
            production_id,
            department_id,
            organization,
            description=serializer.validated_data["description"],
        )
        output_serializer = DepartmentBudgetSerializer(department_budget)
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, department_id):
        organization = _get_request_organization(request)
        department_budget = soft_delete_department_budget(
            production_id,
            department_id,
            organization,
        )
        output_serializer = DepartmentBudgetSerializer(department_budget)
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class DepartmentBudgetRestoreView(APIView):
    """
    POST: Restore (reactivate) an inactive production department record.
    """

    permission_classes = [IsAuthenticated, CanManageProductionBudget]

    def post(self, request, production_id, department_id):
        organization = _get_request_organization(request)
        department_budget = restore_department_budget(
            production_id,
            department_id,
            organization,
        )
        output_serializer = DepartmentBudgetSerializer(department_budget)
        return Response(output_serializer.data, status=status.HTTP_200_OK)