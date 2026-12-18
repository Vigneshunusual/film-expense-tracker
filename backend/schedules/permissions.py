
from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import OrganizationMembership
from productions.permissions import get_membership


SCHEDULE_VIEW_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.ACCOUNTANT,
)

SCHEDULE_MANAGE_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.MANAGER,
)


def _get_related_object(obj, attribute):
    """
    Safely resolve a related object.

    Returns None if the relation does not exist or cannot be resolved.
    """
    try:
        return getattr(obj, attribute, None)
    except (AttributeError, ValueError):
        return None


def _get_object_production(obj):
    """
    Resolve the Production associated with any Schedule-domain object.

    Supports direct and nested relationships, including:
    - Schedule
    - ShootingDay
    - ScheduleDayDepartment
    - ScheduleSubcategory
    - ScheduleEstimateItem
    - ScheduleEstimateItemComponent
    - ScheduleSharedCost
    - ScheduleSharedCostAllocation
    - ScheduleEstimateRevision
    - Shooting information records
    """

    if obj is None:
        return None

    # Direct production relationship.
    production = _get_related_object(obj, "production")
    if production is not None:
        return production

    # Schedule-related records.
    schedule = _get_related_object(obj, "schedule")
    if schedule is not None:
        production = _get_related_object(schedule, "production")
        if production is not None:
            return production

    # Shooting-day-related records.
    shooting_day = _get_related_object(obj, "shooting_day")
    if shooting_day is not None:
        schedule = _get_related_object(shooting_day, "schedule")
        if schedule is not None:
            production = _get_related_object(schedule, "production")
            if production is not None:
                return production

    # Department/subcategory hierarchy.
    day_department = _get_related_object(obj, "day_department")
    if day_department is not None:
        shooting_day = _get_related_object(day_department, "shooting_day")
        schedule = _get_related_object(shooting_day, "schedule")
        if schedule is not None:
            production = _get_related_object(schedule, "production")
            if production is not None:
                return production

    subcategory = _get_related_object(obj, "subcategory")
    if subcategory is not None:
        day_department = _get_related_object(
            subcategory,
            "day_department",
        )
        shooting_day = _get_related_object(
            day_department,
            "shooting_day",
        )
        schedule = _get_related_object(shooting_day, "schedule")
        if schedule is not None:
            production = _get_related_object(schedule, "production")
            if production is not None:
                return production

    # Estimate item component hierarchy.
    estimate_item = _get_related_object(obj, "estimate_item")
    if estimate_item is not None:
        subcategory = _get_related_object(
            estimate_item,
            "subcategory",
        )
        day_department = _get_related_object(
            subcategory,
            "day_department",
        )
        shooting_day = _get_related_object(
            day_department,
            "shooting_day",
        )
        schedule = _get_related_object(shooting_day, "schedule")
        if schedule is not None:
            production = _get_related_object(schedule, "production")
            if production is not None:
                return production

    # Shared-cost allocation hierarchy.
    shared_cost = _get_related_object(obj, "shared_cost")
    if shared_cost is not None:
        schedule = _get_related_object(shared_cost, "schedule")
        if schedule is not None:
            production = _get_related_object(schedule, "production")
            if production is not None:
                return production

    # Shared-cost allocation may also be linked through an estimate item.
    shared_cost_allocation = _get_related_object(
        obj,
        "shared_cost_allocation",
    )
    if shared_cost_allocation is not None:
        shared_cost = _get_related_object(
            shared_cost_allocation,
            "shared_cost",
        )
        if shared_cost is not None:
            schedule = _get_related_object(shared_cost, "schedule")
            if schedule is not None:
                production = _get_related_object(schedule, "production")
                if production is not None:
                    return production

    return None


def _get_object_organization_id(obj):
    """
    Resolve the organization ID from a Schedule-domain object.

    The organization is always derived through its Production.
    """
    if obj is None:
        return None

    organization_id = getattr(obj, "organization_id", None)
    if organization_id is not None:
        return organization_id

    production = _get_object_production(obj)
    if production is None:
        return None

    return getattr(production, "organization_id", None)


class CanViewScheduleLibrary(BasePermission):
    """
    Global built-in Schedule templates are read-only.

    Allowed:
    - OWNER
    - MANAGER
    - ACCOUNTANT

    MEMBER and unauthenticated users are denied.
    """

    message = (
        "You do not have permission to access the Schedule template library."
    )

    def has_permission(self, request, view):
        if request.method not in SAFE_METHODS:
            return False

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.role in SCHEDULE_VIEW_ROLES
        )


class CanManageProductionSchedule(BasePermission):
    """
    Schedule module organization-level permissions.

    Read:
    - OWNER
    - MANAGER
    - ACCOUNTANT

    Write:
    - OWNER
    - MANAGER

    MEMBER:
    - No Schedule module access.

    Production and Schedule status restrictions are enforced separately
    by the authoritative service layer.
    """

    message = (
        "Only Organization Owners and Managers can modify schedules and estimates."
    )

    def has_permission(self, request, view):
        membership = get_membership(request.user)

        if membership is None:
            return False

        if request.method in SAFE_METHODS:
            return membership.role in SCHEDULE_VIEW_ROLES

        return membership.role in SCHEDULE_MANAGE_ROLES

    def has_object_permission(self, request, view, obj):
        membership = get_membership(request.user)

        if membership is None:
            return False

        object_organization_id = _get_object_organization_id(obj)

        if object_organization_id is None:
            return False

        if membership.organization_id != object_organization_id:
            return False

        if request.method in SAFE_METHODS:
            return membership.role in SCHEDULE_VIEW_ROLES

        return membership.role in SCHEDULE_MANAGE_ROLES
