from rest_framework import serializers

from .models import Production, ProductionPerson
from .permissions import get_membership


class ProductionSerializer(serializers.ModelSerializer):

    class Meta:
        model = Production

        fields = [
            "id",
            "name",
            "code",
            "status",
            "start_date",
            "end_date",
            "poster",
            "director_name",
            "producer_name",
            "total_budget",
            "description",
            "cast_members",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "status",
            "cast_members",
            "created_at",
            "updated_at",
        ]

    def validate_name(self, value):

        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Production name cannot be empty."
            )

        return value

    def validate_code(self, value):

        value = value.strip().upper()

        if not value:
            raise serializers.ValidationError(
                "Production code cannot be empty."
            )

        request = self.context.get("request")

        if self.instance:
            organization_id = self.instance.organization_id

        else:
            membership = (
                get_membership(request.user)
                if request
                else None
            )

            if membership is None:
                raise serializers.ValidationError(
                    "A valid organization membership is required."
                )

            organization_id = membership.organization_id

        existing = Production.objects.filter(
            organization_id=organization_id,
            code=value,
        )

        if self.instance:
            existing = existing.exclude(
                pk=self.instance.pk
            )

        if existing.exists():
            raise serializers.ValidationError(
                "A production with this code already exists "
                "in this organization."
            )

        return value

    def validate_poster(self, value):

        if value and value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Poster image size cannot exceed 5 MB."
            )

        return value

    def validate_total_budget(self, value):

        if value is not None and value < 0:
            raise serializers.ValidationError(
                "Production budget cannot be negative."
            )

        return value

    def validate(self, attrs):

        # Legacy Cast & Crew API writes are no longer allowed.
        if "cast_members" in self.initial_data:
            raise serializers.ValidationError({
                "cast_members": (
                    "This field is deprecated and read-only. "
                    "Use the Cast & Crew section instead."
                )
            })

        if (
            self.instance
            and self.instance.status == Production.Status.ARCHIVED
        ):
            raise serializers.ValidationError(
                "Archived productions cannot be modified."
            )

        # Status changes must use lifecycle endpoints.
        if "status" in self.initial_data:
            raise serializers.ValidationError({
                "status": (
                    "New productions always start as PLANNED. "
                    "Use lifecycle actions to change status."
                )
            })

        start_date = attrs.get(
            "start_date",
            getattr(self.instance, "start_date", None),
        )

        end_date = attrs.get(
            "end_date",
            getattr(self.instance, "end_date", None),
        )

        if end_date and start_date and end_date < start_date:
            raise serializers.ValidationError({
                "end_date": (
                    "End date cannot be before start date."
                )
            })

        return attrs

    def update(self, instance, validated_data):

        # Remember the previous poster before updating.
        old_poster_name = (
            instance.poster.name
            if instance.poster
            else None
        )

        old_poster_storage = (
            instance.poster.storage
            if instance.poster
            else None
        )

        updated_instance = super().update(
            instance,
            validated_data,
        )

        new_poster_name = (
            updated_instance.poster.name
            if updated_instance.poster
            else None
        )

        # Remove the previous file if replaced or cleared.
        if (
            old_poster_name
            and old_poster_name != new_poster_name
        ):
            old_poster_storage.delete(old_poster_name)

        return updated_instance


class ProductionPersonSerializer(serializers.ModelSerializer):

    class Meta:
        model = ProductionPerson

        fields = [
            "id",
            "production",
            "category",
            "role",
            "name",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "production",
            "created_at",
            "updated_at",
        ]

    def validate_role(self, value):

        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Role cannot be empty."
            )

        return value

    def validate_name(self, value):

        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Person name cannot be empty."
            )

        return value