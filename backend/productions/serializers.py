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
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise serializers.ValidationError(
                "A production with this code already exists "
                "in this organization's productions."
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

        if (
            self.instance
            and self.instance.status == Production.Status.ARCHIVED
        ):
            raise serializers.ValidationError(
                "Archived productions cannot be modified."
            )

        # Status can only be changed through lifecycle endpoints.
        # Reject it if submitted during creation or update.
        if "status" in self.initial_data:
            raise serializers.ValidationError({
                "status": (
                    "New productions start as PLANNED. "
                    "Production status must be changed "
                    "using the lifecycle actions."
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
                "end_date": "End date cannot be before start date."
            })

        return attrs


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