from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from productions.permissions import get_membership

from .permissions import CanManageProductionSchedule, CanViewScheduleLibrary
from .serializers import (
    AddDayDepartmentSerializer,
    ApplyExtensionImpactOutputSerializer,
    ApplyExtensionImpactSerializer,
    AvailableScheduleDepartmentSerializer,
    BulkRepeatEstimateItemOutputSerializer,
    BulkRepeatEstimateItemSerializer,
    DayDepartmentEstimateOutputSerializer,
    DayDepartmentSubcategoryListOutputSerializer,
    DaySubcategoryCreateSerializer,
    DaySubcategoryUpdateSerializer,
    ExtensionShootingDaysCreateSerializer,
    PeriodCostCreateSerializer,
    PeriodCostExtendSerializer,
    PeriodCostOutputSerializer,
    PeriodCostUpdateSerializer,
    SaveDayDepartmentEstimateSerializer,
    ScheduleCreateSerializer,
    ScheduleCustomDepartmentCreateSerializer,
    ScheduleCustomSubcategoryCreateSerializer,
    ScheduleCustomSubcategoryOutputSerializer,
    ScheduleCustomSubcategoryUpdateSerializer,
    ScheduleDetailOutputSerializer,
    ScheduleEstimateRevisionOutputSerializer,
    ScheduleEstimateSummaryOutputSerializer,
    ScheduleLibraryDepartmentSerializer,
    ScheduleListResponseSerializer,
    ScheduleUpdateSerializer,
    SharedCostCreateSerializer,
    SharedCostOutputSerializer,
    SharedCostUpdateSerializer,
    ShootingDayDetailOutputSerializer,
    ShootingDayInfoUpdateSerializer,
    ShootingDayUpdateSerializer,
    SingleEstimateItemCreateSerializer,
    SingleEstimateItemUpdateSerializer,
    SubcategoryCustomFieldCreateSerializer,
    SubcategoryCustomFieldUpdateSerializer,
)
from .services import (
    add_department_to_shooting_day,
    add_extension_shooting_days,
    add_subcategory_custom_field,
    add_subcategory_to_day_department,
    apply_extension_impact,
    archive_schedule,
    bulk_repeat_estimate_item,
    create_estimate_item,
    create_period_cost,
    create_production_custom_subcategory,
    create_schedule,
    create_schedule_custom_department,
    create_shared_cost,
    delete_day_department_subcategory,
    delete_estimate_item,
    delete_period_cost,
    delete_production_custom_subcategory,
    delete_schedule,
    delete_shooting_day,
    delete_shared_cost,
    delete_subcategory_custom_field,
    extend_period_cost,
    get_day_department_estimate,
    get_period_cost_detail,
    get_schedule_detail,
    get_schedule_estimate_summary,
    get_schedule_library,
    get_shared_cost_detail,
    get_shooting_day_detail,
    list_available_schedule_departments,
    list_day_department_subcategories,
    list_period_costs,
    list_production_custom_subcategories,
    list_production_schedules,
    list_schedule_revisions,
    list_shared_costs,
    remove_department_from_shooting_day,
    restore_schedule,
    save_day_department_estimate,
    update_day_department_subcategory,
    update_estimate_item,
    update_period_cost,
    update_production_custom_subcategory,
    update_schedule,
    update_shared_cost,
    update_shooting_day,
    update_shooting_day_info,
    update_subcategory_custom_field,
)


def _get_request_organization(request):
    """Resolve the authenticated user's organization from their membership."""
    membership = get_membership(request.user)
    if membership is None:
        raise PermissionDenied("A valid organization membership is required.")
    return membership.organization


def _parse_optional_int(raw_value, param_name):
    if raw_value in (None, ""):
        return None
    try:
        return int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValidationError({param_name: [f"{param_name} must be an integer."]}) from exc


# ============================================================
# GLOBAL SCHEDULE SUBCATEGORY TEMPLATE LIBRARY
# ============================================================

class ScheduleLibraryView(APIView):
    """GET: Return active global DepartmentTemplates and ScheduleSubcategoryTemplates."""

    permission_classes = [IsAuthenticated, CanViewScheduleLibrary]

    def get(self, request):
        dept_tmpl_id = _parse_optional_int(
            request.query_params.get("department_template_id"),
            "department_template_id",
        )
        library = get_schedule_library(department_template_id=dept_tmpl_id)
        serializer = ScheduleLibraryDepartmentSerializer(library, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ============================================================
# OPTION A DEPARTMENTS & PRODUCTION CUSTOM SUBCATEGORIES
# ============================================================

class AvailableScheduleDepartmentsView(APIView):
    """
    GET: Return active built-in and custom departments for this production via
         ProductionCustomDepartment & DepartmentTemplate without depending on Budget allocations.
    POST: Create a production-specific custom department directly from Schedule
          without creating any DepartmentBudget record.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id):
        organization = _get_request_organization(request)
        departments = list_available_schedule_departments(production_id, organization)
        serializer = AvailableScheduleDepartmentSerializer(departments, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = ScheduleCustomDepartmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = create_schedule_custom_department(
            production_id,
            organization,
            name=serializer.validated_data["name"],
            code=serializer.validated_data.get("code", ""),
            description=serializer.validated_data.get("description", ""),
            sort_order=serializer.validated_data.get("sort_order"),
        )
        out = AvailableScheduleDepartmentSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class ProductionCustomSubcategoryListCreateView(APIView):
    """
    GET: List reusable production-level custom subcategories (optionally filtered
         by production_department_id or department_template_id).
    POST: Create a reusable custom subcategory under a production department or
          built-in template identity without creating any DepartmentBudget row.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id):
        organization = _get_request_organization(request)
        production_department_id = _parse_optional_int(
            request.query_params.get("production_department_id"),
            "production_department_id",
        )
        department_template_id = _parse_optional_int(
            request.query_params.get("department_template_id"),
            "department_template_id",
        )
        include_inactive = request.query_params.get("include_inactive", "").lower() in {
            "1",
            "true",
            "yes",
        }
        items = list_production_custom_subcategories(
            production_id,
            organization,
            production_department_id=production_department_id,
            department_template_id=department_template_id,
            include_inactive=include_inactive,
        )
        serializer = ScheduleCustomSubcategoryOutputSerializer(items, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = ScheduleCustomSubcategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = create_production_custom_subcategory(
            production_id,
            organization,
            production_department_id=serializer.validated_data.get(
                "production_department_id"
            ),
            department_template_id=serializer.validated_data.get(
                "department_template_id"
            ),
            name=serializer.validated_data["name"],
            sort_order=serializer.validated_data.get("sort_order"),
            user=request.user,
        )
        out = ScheduleCustomSubcategoryOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class ProductionCustomSubcategoryDetailView(APIView):
    """
    PATCH: Rename, activate/deactivate, or reorder a production custom subcategory.
    DELETE: Delete an unused production custom subcategory.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def patch(self, request, production_id, custom_subcat_id):
        organization = _get_request_organization(request)
        serializer = ScheduleCustomSubcategoryUpdateSerializer(
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        data = update_production_custom_subcategory(
            production_id,
            custom_subcat_id,
            organization,
            name=serializer.validated_data.get("name"),
            is_active=serializer.validated_data.get("is_active"),
            sort_order=serializer.validated_data.get("sort_order"),
        )
        out = ScheduleCustomSubcategoryOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, custom_subcat_id):
        organization = _get_request_organization(request)
        delete_production_custom_subcategory(
            production_id,
            custom_subcat_id,
            organization,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ============================================================
# SCHEDULES (SCREEN 1 & SCREEN 2)
# ============================================================

class ProductionScheduleListCreateView(APIView):
    """
    GET: List schedules for the selected production (Screen 1).
    POST: Create a new independent schedule with Day 1..N (shoot_date=NULL).
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id):
        organization = _get_request_organization(request)
        include_archived = request.query_params.get("include_archived", "").lower() in {
            "1",
            "true",
            "yes",
        }
        payload = list_production_schedules(
            production_id,
            organization,
            include_archived=include_archived,
        )
        serializer = ScheduleListResponseSerializer(payload)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id):
        organization = _get_request_organization(request)
        serializer = ScheduleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = create_schedule(
            production_id,
            organization,
            name=serializer.validated_data["name"],
            planned_days_count=serializer.validated_data.get("planned_days_count", 7),
            start_date=serializer.validated_data.get("start_date"),
            status=serializer.validated_data.get("status", "PLANNED"),
            notes=serializer.validated_data.get("notes", ""),
            user=request.user,
        )
        out = ScheduleDetailOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class ScheduleDetailView(APIView):
    """
    GET: Retrieve schedule details, shooting days list, and department summary (Screen 2).
    PATCH: Update schedule name, status, or notes.
    DELETE: Safely delete an empty schedule.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        data = get_schedule_detail(production_id, schedule_id, organization)
        serializer = ScheduleDetailOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        serializer = ScheduleUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        data = update_schedule(
            production_id,
            schedule_id,
            organization,
            name=serializer.validated_data.get("name"),
            start_date_provided="start_date" in serializer.validated_data,
            start_date=serializer.validated_data.get("start_date"),
            status=serializer.validated_data.get("status"),
            notes=serializer.validated_data.get("notes"),
            user=request.user,
        )
        out = ScheduleDetailOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        delete_schedule(production_id, schedule_id, organization)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScheduleArchiveView(APIView):
    """POST: Archive a schedule while preserving all historical data."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        data = archive_schedule(
            production_id,
            schedule_id,
            organization,
            user=request.user,
        )
        serializer = ScheduleDetailOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ScheduleRestoreView(APIView):
    """POST: Restore an archived schedule back to PLANNED status."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        data = restore_schedule(
            production_id,
            schedule_id,
            organization,
            user=request.user,
        )
        serializer = ScheduleDetailOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ============================================================
# SHOOTING DAYS & OPTIONAL SHOOTING INFORMATION (SCREEN 3)
# ============================================================

class ScheduleShootingDayExtensionCreateView(APIView):
    """POST: Add Day 8, Day 9, ... extension shooting days."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        serializer = ExtensionShootingDaysCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        days = add_extension_shooting_days(
            production_id,
            schedule_id,
            organization,
            count=serializer.validated_data.get("count", 1),
            copy_structure_from_day_id=serializer.validated_data.get(
                "copy_structure_from_day_id"
            ),
            include_amounts=serializer.validated_data.get("include_amounts", False),
            user=request.user,
        )
        out = ShootingDayDetailOutputSerializer(days, many=True)
        return Response(out.data, status=status.HTTP_201_CREATED)


class ShootingDayDetailView(APIView):
    """
    GET: Retrieve Shooting Day overview (Shooting Info + Department Estimates).
    PATCH: Update optional shoot_date (including clearing to null), status, or notes.
    DELETE: Safely delete an unused shooting day.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id, day_id):
        organization = _get_request_organization(request)
        data = get_shooting_day_detail(
            production_id,
            schedule_id,
            day_id,
            organization,
        )
        serializer = ShootingDayDetailOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, production_id, schedule_id, day_id):
        organization = _get_request_organization(request)
        serializer = ShootingDayUpdateSerializer(
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        shoot_date_provided = "shoot_date" in request.data

        data = update_shooting_day(
            production_id,
            schedule_id,
            day_id,
            organization,
            shoot_date_provided=shoot_date_provided,
            shoot_date=serializer.validated_data.get("shoot_date"),
            status=serializer.validated_data.get("status"),
            notes=serializer.validated_data.get("notes"),
            reason=serializer.validated_data.get("reason", ""),
            user=request.user,
        )

        out = ShootingDayDetailOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, schedule_id, day_id):
        organization = _get_request_organization(request)

        delete_shooting_day(
            production_id,
            schedule_id,
            day_id,
            organization,
            user=request.user,
        )

        return Response(status=status.HTTP_204_NO_CONTENT)


class ShootingDayInfoUpdateView(APIView):
    """PUT/PATCH: Update optional Shooting Information with zero financial impact."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def put(self, request, production_id, schedule_id, day_id):
        return self._save(request, production_id, schedule_id, day_id)

    def patch(self, request, production_id, schedule_id, day_id):
        return self._save(request, production_id, schedule_id, day_id)

    def _save(self, request, production_id, schedule_id, day_id):
        organization = _get_request_organization(request)
        serializer = ShootingDayInfoUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = update_shooting_day_info(
            production_id,
            schedule_id,
            day_id,
            organization,
            payload=serializer.validated_data,
            user=request.user,
        )
        out = ShootingDayDetailOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)


# ============================================================
# DAY DEPARTMENTS, SUBCATEGORIES & ESTIMATE ITEMS (SCREEN 4)
# ============================================================

class ShootingDayDepartmentListCreateView(APIView):
    """POST: Select an active Option A production department or template for this shooting day."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id, day_id):
        organization = _get_request_organization(request)
        serializer = AddDayDepartmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = add_department_to_shooting_day(
            production_id,
            schedule_id,
            day_id,
            organization,
            production_department_id=serializer.validated_data.get(
                "production_department_id"
            ),
            department_template_id=serializer.validated_data.get(
                "department_template_id"
            ),
            notes=serializer.validated_data.get("notes", ""),
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class ShootingDayDepartmentDetailView(APIView):
    """DELETE: Safely remove a department from a shooting day (if no active items/shared costs)."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def delete(self, request, production_id, schedule_id, day_id, day_dept_id):
        organization = _get_request_organization(request)
        remove_department_from_shooting_day(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            organization,
            user=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DayDepartmentEstimateView(APIView):
    """
    GET: Load Screen 4 Department Estimate Editor with available built-in templates,
         reusable production custom subcategories, and day-selected subcategories.
    PUT: Atomically replace the complete department estimate (subcategories, line
         items, and components). Omitted existing subcategories or non-shared items
         are deleted atomically; failed validation rolls back all changes.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id, day_id, day_dept_id):
        organization = _get_request_organization(request)
        data = get_day_department_estimate(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            organization,
        )
        serializer = DayDepartmentEstimateOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, production_id, schedule_id, day_id, day_dept_id):
        organization = _get_request_organization(request)
        serializer = SaveDayDepartmentEstimateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = save_day_department_estimate(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            organization,
            subcategories=serializer.validated_data["subcategories"],
            notes=serializer.validated_data.get("notes"),
            reason=serializer.validated_data.get("reason", ""),
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)


class DayDepartmentSubcategoryListCreateView(APIView):
    """
    GET: List selected subcategories plus built-in templates and production custom choices.
    POST: Add a built-in template, select a production custom subcategory, or create
          a new production custom subcategory and add it to this day department.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id, day_id, day_dept_id):
        organization = _get_request_organization(request)
        data = list_day_department_subcategories(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            organization,
        )
        serializer = DayDepartmentSubcategoryListOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id, schedule_id, day_id, day_dept_id):
        organization = _get_request_organization(request)
        serializer = DaySubcategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = add_subcategory_to_day_department(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            organization,
            subcategory_template_id=serializer.validated_data.get(
                "subcategory_template_id"
            ),
            custom_subcategory_id=serializer.validated_data.get(
                "custom_subcategory_id"
            ),
            name=serializer.validated_data.get("name", ""),
            layout_type=serializer.validated_data.get("layout_type", "AUTO"),
            sort_order=serializer.validated_data.get("sort_order"),
            user=request.user,
        )
        return Response(data, status=status.HTTP_201_CREATED)


class DayDepartmentSubcategoryDetailView(APIView):
    """PATCH/DELETE a day-specific subcategory selection."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def patch(self, request, production_id, schedule_id, day_id, day_dept_id, subcategory_id):
        organization = _get_request_organization(request)
        serializer = DaySubcategoryUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        data = update_day_department_subcategory(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            subcategory_id,
            organization,
            name=serializer.validated_data.get("name"),
            layout_type=serializer.validated_data.get("layout_type"),
            sort_order=serializer.validated_data.get("sort_order"),
            user=request.user,
        )
        return Response(data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, schedule_id, day_id, day_dept_id, subcategory_id):
        organization = _get_request_organization(request)
        reason = request.data.get("reason", "") if isinstance(request.data, dict) else ""
        delete_day_department_subcategory(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            subcategory_id,
            organization,
            reason=reason,
            user=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class SubcategoryCustomFieldCreateView(APIView):
    """POST: Add a persistent custom column definition to a day subcategory."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id, day_id, day_dept_id, subcategory_id):
        organization = _get_request_organization(request)
        serializer = SubcategoryCustomFieldCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = add_subcategory_custom_field(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            subcategory_id,
            organization,
            label=serializer.validated_data["label"],
            effect=serializer.validated_data.get("effect", "AUTO"),
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class SubcategoryCustomFieldDetailView(APIView):
    """PATCH/DELETE a persistent custom column definition on a day subcategory."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def patch(
        self,
        request,
        production_id,
        schedule_id,
        day_id,
        day_dept_id,
        subcategory_id,
        field_key,
    ):
        organization = _get_request_organization(request)
        serializer = SubcategoryCustomFieldUpdateSerializer(
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

        data = update_subcategory_custom_field(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            subcategory_id,
            field_key,
            organization,
            label=serializer.validated_data.get("label"),
            effect=serializer.validated_data.get("effect"),
            reason=serializer.validated_data.get("reason", ""),
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(
        self,
        request,
        production_id,
        schedule_id,
        day_id,
        day_dept_id,
        subcategory_id,
        field_key,
    ):
        organization = _get_request_organization(request)
        reason = request.data.get("reason", "") if isinstance(request.data, dict) else ""
        data = delete_subcategory_custom_field(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            subcategory_id,
            field_key,
            organization,
            reason=reason,
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)


class EstimateItemCreateView(APIView):
    """POST: Add one estimate item under a day department subcategory."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id, day_id, day_dept_id, subcategory_id):
        organization = _get_request_organization(request)
        serializer = SingleEstimateItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payload = dict(serializer.validated_data)
        reason = payload.pop("reason", "")
        data = create_estimate_item(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            subcategory_id,
            organization,
            payload=payload,
            reason=reason,
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class EstimateItemDetailView(APIView):
    """PATCH/DELETE an individual estimate item (recording immutable revision)."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def patch(self, request, production_id, schedule_id, day_id, day_dept_id, item_id):
        organization = _get_request_organization(request)
        serializer = SingleEstimateItemUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        payload = dict(serializer.validated_data)
        reason = payload.pop("reason", "")
        data = update_estimate_item(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            item_id,
            organization,
            payload=payload,
            reason=reason,
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, schedule_id, day_id, day_dept_id, item_id):
        organization = _get_request_organization(request)
        reason = request.data.get("reason", "") if isinstance(request.data, dict) else ""
        data = delete_estimate_item(
            production_id,
            schedule_id,
            day_id,
            day_dept_id,
            item_id,
            organization,
            reason=reason,
            user=request.user,
        )
        out = DayDepartmentEstimateOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)


class BulkRepeatEstimateItemView(APIView):
    """
    POST: Create independent daily ScheduleEstimateItem records across multiple
    active shooting days (explicit shooting_day_ids or starting_day_id + repeat_count).
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        serializer = BulkRepeatEstimateItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payload = dict(serializer.validated_data)
        reason = payload.pop("reason", "")
        data = bulk_repeat_estimate_item(
            production_id,
            schedule_id,
            organization,
            payload=payload,
            reason=reason,
            user=request.user,
        )
        out = BulkRepeatEstimateItemOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


# ============================================================
# SHARED COSTS, REVISIONS & ESTIMATE-ONLY SUMMARY
# ============================================================

class SharedCostListCreateView(APIView):
    """GET/POST multi-day shared costs allocated across shooting days."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        items = list_shared_costs(production_id, schedule_id, organization)
        serializer = SharedCostOutputSerializer(items, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        serializer = SharedCostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = create_shared_cost(
            production_id,
            schedule_id,
            organization,
            payload=serializer.validated_data,
            user=request.user,
        )
        out = SharedCostOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class SharedCostDetailView(APIView):
    """GET/PATCH/DELETE a single ScheduleSharedCost."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id, shared_cost_id):
        organization = _get_request_organization(request)
        data = get_shared_cost_detail(
            production_id,
            schedule_id,
            shared_cost_id,
            organization,
        )
        serializer = SharedCostOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, production_id, schedule_id, shared_cost_id):
        organization = _get_request_organization(request)
        serializer = SharedCostUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        data = update_shared_cost(
            production_id,
            schedule_id,
            shared_cost_id,
            organization,
            payload=serializer.validated_data,
            user=request.user,
        )
        out = SharedCostOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, schedule_id, shared_cost_id):
        organization = _get_request_organization(request)
        delete_shared_cost(
            production_id,
            schedule_id,
            shared_cost_id,
            organization,
            user=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PeriodCostListCreateView(APIView):
    """
    GET/POST schedule-level production period & one-time estimate costs
    (software subscriptions, licences, pickup-to-return rentals, negotiated packages).
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        items = list_period_costs(production_id, schedule_id, organization)
        serializer = PeriodCostOutputSerializer(items, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        serializer = PeriodCostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payload = dict(serializer.validated_data)
        reason = payload.pop("reason", "")
        data = create_period_cost(
            production_id,
            schedule_id,
            organization,
            payload=payload,
            reason=reason,
            user=request.user,
        )
        out = PeriodCostOutputSerializer(data)
        return Response(out.data, status=status.HTTP_201_CREATED)


class PeriodCostDetailView(APIView):
    """GET/PATCH/DELETE a single SchedulePeriodCost."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id, period_cost_id):
        organization = _get_request_organization(request)
        data = get_period_cost_detail(
            production_id,
            schedule_id,
            period_cost_id,
            organization,
        )
        serializer = PeriodCostOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request, production_id, schedule_id, period_cost_id):
        organization = _get_request_organization(request)
        serializer = PeriodCostUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        payload = dict(serializer.validated_data)
        reason = payload.pop("reason", "")
        data = update_period_cost(
            production_id,
            schedule_id,
            period_cost_id,
            organization,
            payload=payload,
            reason=reason,
            user=request.user,
        )
        out = PeriodCostOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)

    def delete(self, request, production_id, schedule_id, period_cost_id):
        organization = _get_request_organization(request)
        reason = request.data.get("reason", "") if isinstance(request.data, dict) else ""
        delete_period_cost(
            production_id,
            schedule_id,
            period_cost_id,
            organization,
            reason=reason,
            user=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PeriodCostExtendView(APIView):
    """POST: Selectively extend a SchedulePeriodCost without modifying original_estimated_amount."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id, period_cost_id):
        organization = _get_request_organization(request)
        serializer = PeriodCostExtendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = extend_period_cost(
            production_id,
            schedule_id,
            period_cost_id,
            organization,
            payload=serializer.validated_data,
            user=request.user,
        )
        out = PeriodCostOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)


class ApplyExtensionImpactView(APIView):
    """POST: Atomically confirm selective extensions across chosen period costs."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def post(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        serializer = ApplyExtensionImpactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = apply_extension_impact(
            production_id,
            schedule_id,
            organization,
            payload=serializer.validated_data,
            user=request.user,
        )
        out = ApplyExtensionImpactOutputSerializer(data)
        return Response(out.data, status=status.HTTP_200_OK)


class ScheduleRevisionListView(APIView):
    """GET: Read-only immutable estimate revision audit log."""

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        shooting_day_id = _parse_optional_int(
            request.query_params.get("shooting_day_id"),
            "shooting_day_id",
        )
        day_department_id = _parse_optional_int(
            request.query_params.get("day_department_id"),
            "day_department_id",
        )
        estimate_item_id = _parse_optional_int(
            request.query_params.get("estimate_item_id"),
            "estimate_item_id",
        )
        period_cost_id = _parse_optional_int(
            request.query_params.get("period_cost_id"),
            "period_cost_id",
        )
        revisions = list_schedule_revisions(
            production_id,
            schedule_id,
            organization,
            shooting_day_id=shooting_day_id,
            day_department_id=day_department_id,
            estimate_item_id=estimate_item_id,
            period_cost_id=period_cost_id,
        )
        serializer = ScheduleEstimateRevisionOutputSerializer(revisions, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ScheduleEstimateSummaryView(APIView):
    """
    GET: Read-only estimate-only Schedule summary (Original vs Revised estimates
    across departments, subcategories, items, and shooting days). Actual expenses
    and Estimate vs Actual comparison live in the future Expense Module.
    """

    permission_classes = [IsAuthenticated, CanManageProductionSchedule]

    def get(self, request, production_id, schedule_id):
        organization = _get_request_organization(request)
        data = get_schedule_estimate_summary(
            production_id,
            schedule_id,
            organization,
        )
        serializer = ScheduleEstimateSummaryOutputSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)