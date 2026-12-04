from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from rest_framework import generics, status
from rest_framework.exceptions import (
    PermissionDenied,
    ValidationError,
)
from rest_framework.parsers import (
    MultiPartParser,
    FormParser,
    JSONParser,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Production
from .serializers import ProductionSerializer

from .permissions import (
    get_membership,
    CanAccessProduction,
    IsProductionOwner,
    CanArchiveProduction,
    CanEditProduction,
    CanRestoreProduction,
)


def save_production_safely(serializer, **kwargs):
    """
    Handle concurrent duplicate production-code requests.
    The database unique constraint remains the final protection.
    """
    try:
        with transaction.atomic():
            return serializer.save(**kwargs)

    except IntegrityError as exc:
        cause = exc.__cause__
        diagnostic = getattr(cause, "diag", None)
        constraint_name = getattr(
            diagnostic,
            "constraint_name",
            None,
        )

        if (
            constraint_name
            == "unique_production_code_per_organization"
        ):
            raise ValidationError({
                "code": (
                    "A production with this code already exists "
                    "in this organization."
                )
            }) from exc

        raise


class ProductionListCreateView(generics.ListCreateAPIView):

    serializer_class = ProductionSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    def get_permissions(self):
        if self.request.method == "POST":
            return [
                IsAuthenticated(),
                IsProductionOwner(),
            ]

        return [IsAuthenticated()]

    def get_queryset(self):
        membership = get_membership(self.request.user)

        if membership is None:
            return Production.objects.none()

        return Production.objects.filter(
            organization=membership.organization
        )

    def perform_create(self, serializer):
        membership = get_membership(self.request.user)

        if membership is None:
            raise PermissionDenied(
                "A valid organization membership is required."
            )

        save_production_safely(
            serializer,
            organization=membership.organization,
            status=Production.Status.PLANNED,
        )


class ProductionDetailView(generics.RetrieveUpdateAPIView):

    serializer_class = ProductionSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    def get_permissions(self):
        if self.request.method in ["PUT", "PATCH"]:
            return [
                IsAuthenticated(),
                CanAccessProduction(),
                CanEditProduction(),
            ]

        return [
            IsAuthenticated(),
            CanAccessProduction(),
        ]

    def get_queryset(self):
        membership = get_membership(self.request.user)

        if membership is None:
            return Production.objects.none()

        return Production.objects.filter(
            organization=membership.organization
        )

    def perform_update(self, serializer):
        save_production_safely(serializer)


class ProductionLifecycleView(APIView):

    permission_classes = [
        IsAuthenticated,
        IsProductionOwner,
    ]

    expected_status = None
    new_status = None
    success_message = None

    def post(self, request, pk):
        membership = get_membership(request.user)

        if membership is None:
            raise PermissionDenied(
                "A valid organization membership is required."
            )

        with transaction.atomic():
            production = get_object_or_404(
                Production.objects.select_for_update(),
                pk=pk,
                organization=membership.organization,
            )

            if production.status != self.expected_status:
                raise ValidationError({
                    "detail": (
                        "This action is only allowed for "
                        f"{self.expected_status.lower()} productions."
                    )
                })

            production.status = self.new_status
            production.save(
                update_fields=["status", "updated_at"]
            )

        return Response(
            {
                "message": self.success_message,
                # Pass request context so poster returns a full URL consistently.
                "production": ProductionSerializer(
                    production,
                    context={"request": request},
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class ProductionActivateView(ProductionLifecycleView):

    expected_status = Production.Status.PLANNED
    new_status = Production.Status.ACTIVE
    success_message = "Production activated successfully."


class ProductionCompleteView(ProductionLifecycleView):

    expected_status = Production.Status.ACTIVE
    new_status = Production.Status.COMPLETED
    success_message = "Production completed successfully."


class ProductionArchiveView(APIView):

    permission_classes = [
        IsAuthenticated,
        CanArchiveProduction,
    ]

    def post(self, request, pk):
        membership = get_membership(request.user)

        if membership is None:
            raise PermissionDenied(
                "A valid organization membership is required."
            )

        with transaction.atomic():
            production = get_object_or_404(
                Production.objects.select_for_update(),
                pk=pk,
                organization=membership.organization,
            )

            if production.status == Production.Status.ARCHIVED:
                raise ValidationError({
                    "detail": "Production is already archived."
                })

            production.status = Production.Status.ARCHIVED
            production.save(
                update_fields=["status", "updated_at"]
            )

        return Response(
            {
                "message": "Production archived successfully.",
                # Pass request context so poster returns a full URL consistently.
                "production": ProductionSerializer(
                    production,
                    context={"request": request},
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class ProductionRestoreView(APIView):

    permission_classes = [
        IsAuthenticated,
        CanRestoreProduction,
    ]

    def post(self, request, pk):
        membership = get_membership(request.user)

        if membership is None:
            raise PermissionDenied(
                "A valid organization membership is required."
            )

        with transaction.atomic():
            production = get_object_or_404(
                Production.objects.select_for_update(),
                pk=pk,
                organization=membership.organization,
                status=Production.Status.ARCHIVED,
            )

            production.status = Production.Status.PLANNED
            production.save(
                update_fields=["status", "updated_at"]
            )

        return Response(
            {
                "message": "Production restored successfully.",
                # Pass request context so poster returns a full URL consistently.
                "production": ProductionSerializer(
                    production,
                    context={"request": request},
                ).data,
            },
            status=status.HTTP_200_OK,
        )