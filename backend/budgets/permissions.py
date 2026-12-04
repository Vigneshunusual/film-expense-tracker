from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import OrganizationMembership
from productions.permissions import get_membership


BUDGET_VIEW_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.ACCOUNTANT,
)

BUDGET_MANAGE_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.MANAGER,
)


def _get_object_organization_id(obj):
    """
    Resolve organization_id from a Production, DepartmentBudget, or
    SubcategoryBudget instance so object-level permissions stay uniform.
    """
    if hasattr(obj, "organization_id"):
        return obj.organization_id
    if hasattr(obj, "production"):
        return obj.production.organization_id
    if hasattr(obj, "department_budget"):
        return obj.department_budget.production.organization_id
    return None


class CanViewBudgetLibrary(BasePermission):
    """
    Built-in department and subcategory templates are shared and read-only.
    Organization Owners, Managers, and Accountants can view them.
    """

    message = "You do not have permission to access the built-in budget library."

    def has_permission(self, request, view):
        if request.method not in SAFE_METHODS:
            return False

        membership = get_membership(request.user)
        return (
            membership is not None
            and membership.role in BUDGET_VIEW_ROLES
        )


class CanViewProductionBudget(BasePermission):
    """
    Owner, Manager, and Accountant can view budgets for productions
    belonging to their own organization.
    """

    message = "You do not have permission to view budgets for this production."

    def has_permission(self, request, view):
        if request.method not in SAFE_METHODS:
            return False

        membership = get_membership(request.user)
        return (
            membership is not None
            and membership.role in BUDGET_VIEW_ROLES
        )

    def has_object_permission(self, request, view, obj):
        if request.method not in SAFE_METHODS:
            return False

        membership = get_membership(request.user)
        obj_org_id = _get_object_organization_id(obj)
        return (
            membership is not None
            and obj_org_id is not None
            and membership.organization_id == obj_org_id
            and membership.role in BUDGET_VIEW_ROLES
        )


class CanManageProductionBudget(BasePermission):
    """
    - Safe (read) requests: allowed for Owner, Manager, and Accountant
      within their organization.
    - Write requests (create/edit/remove/restore): allowed only for
      Owner and Manager within their organization (Accountant is read-only).
    """

    message = "Only Organization Owners and Managers can modify production budgets."

    def has_permission(self, request, view):
        membership = get_membership(request.user)
        if membership is None:
            return False

        if request.method in SAFE_METHODS:
            return membership.role in BUDGET_VIEW_ROLES

        return membership.role in BUDGET_MANAGE_ROLES

    def has_object_permission(self, request, view, obj):
        membership = get_membership(request.user)
        obj_org_id = _get_object_organization_id(obj)
        if membership is None or obj_org_id is None:
            return False

        if membership.organization_id != obj_org_id:
            return False

        if request.method in SAFE_METHODS:
            return membership.role in BUDGET_VIEW_ROLES

        return membership.role in BUDGET_MANAGE_ROLES