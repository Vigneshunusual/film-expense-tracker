from rest_framework.permissions import BasePermission

from accounts.models import OrganizationMembership


def get_membership(user):
    """
    Safely return the user's organization membership.

    Returns None when the user is unauthenticated
    or does not have an organization membership.
    """

    if not user or not user.is_authenticated:
        return None

    try:
        return user.organization_memberships

    except OrganizationMembership.DoesNotExist:
        return None


class IsOrganizationMember(BasePermission):

    def has_permission(self, request, view):
        return get_membership(request.user) is not None


class CanAccessProduction(BasePermission):
    """
    Owner, Manager and Accountant can view productions
    belonging to their organization.
    """

    def has_object_permission(self, request, view, obj):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.organization_id == obj.organization_id
            and membership.role in [
                "OWNER",
                "MANAGER",
                "ACCOUNTANT",
            ]
        )


class IsProductionOwner(BasePermission):
    """
    Only Owner can create productions.
    """

    def has_permission(self, request, view):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.role == "OWNER"
        )


class CanEditProduction(BasePermission):
    """
    Owner and Manager can edit production details.
    """

    def has_object_permission(self, request, view, obj):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.organization_id == obj.organization_id
            and membership.role in [
                "OWNER",
                "MANAGER",
            ]
        )


class CanArchiveProduction(BasePermission):

    def has_permission(self, request, view):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.role == "OWNER"
        )

    def has_object_permission(self, request, view, obj):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.organization_id == obj.organization_id
            and membership.role == "OWNER"
        )


class CanRestoreProduction(BasePermission):

    def has_permission(self, request, view):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.role == "OWNER"
        )

    def has_object_permission(self, request, view, obj):

        membership = get_membership(request.user)

        return (
            membership is not None
            and membership.organization_id == obj.organization_id
            and membership.role == "OWNER"
        )