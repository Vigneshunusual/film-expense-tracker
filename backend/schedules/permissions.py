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


def _resolve_chain(obj, *attributes):
    """Walk an attribute chain safely, returning None if any link is missing."""
    current = obj
    for attr in attributes:
        current = _get_related_object(current, attr)
        if current is None:
            return None
    return current


def _get_object_production(obj):
    """
    Resolve the Production associated with any Schedule-domain or Option A object.

    Supports direct and nested relationships across:
    - ProductionCustomDepartment, ScheduleCustomSubcategory, Schedule
    - ShootingDay and shooting-information records
    - ScheduleDayDepartment, ScheduleSubcategory, ScheduleEstimateItem,
      ScheduleEstimateItemComponent
    - ScheduleSharedCost, ScheduleSharedCostAllocation, ScheduleEstimateRevision
    """
    if obj is None:
        return None

    candidate_chains = (
        ("production",),
        ("production_department", "production"),
        ("schedule", "production"),
        ("shooting_day", "schedule", "production"),
        ("day_department", "shooting_day", "schedule", "production"),
        ("subcategory", "day_department", "shooting_day", "schedule", "production"),
        (
            "estimate_item",
            "subcategory",
            "day_department",
            "shooting_day",
            "schedule",
            "production",
        ),
        ("shared_cost", "schedule", "production"),
        ("shared_cost_allocation", "shared_cost", "schedule", "production"),
        ("period_cost", "schedule", "production"),
    )
    for chain in candidate_chains:
        production = _resolve_chain(obj, *chain)
        if production is not None:
            return production

    return None


def _get_object_organization_id(obj):
    """
    Resolve the organization ID from a Schedule-domain object.

    The organization is always derived directly or through its Production.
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

    message = "You do not have permission to access the Schedule template library."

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

    message = "Only Organization Owners and Managers can modify schedules and estimates."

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
