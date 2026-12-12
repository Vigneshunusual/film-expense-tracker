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


def _get_object_organization_id(obj):
    """
    Resolve organization_id from any Schedule-domain model instance so
    object-level tenant checks stay uniform.
    """
    if hasattr(obj, "organization_id"):
        return obj.organization_id
    if hasattr(obj, "production"):
        return obj.production.organization_id
    if hasattr(obj, "schedule"):
        return obj.schedule.production.organization_id
    if hasattr(obj, "shooting_day"):
        return obj.shooting_day.schedule.production.organization_id
    if hasattr(obj, "day_department"):
        return obj.day_department.shooting_day.schedule.production.organization_id
    return None


class CanViewScheduleLibrary(BasePermission):
    """
    Global built-in department and Schedule subcategory templates are read-only
    for Owners, Managers, and Accountants.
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
    - Safe (read) requests: Owner, Manager, and Accountant within their organization.
    - Write requests: Owner and Manager within their organization (Accountant is read-only).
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
        obj_org_id = _get_object_organization_id(obj)
        if membership is None or obj_org_id is None:
            return False

        if membership.organization_id != obj_org_id:
            return False

        if request.method in SAFE_METHODS:
            return membership.role in SCHEDULE_VIEW_ROLES

        return membership.role in SCHEDULE_MANAGE_ROLES
