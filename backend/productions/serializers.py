
from rest_framework import serializers

from .models import Production
from .permissions import get_membership


class ProductionSerializer(serializers.ModelSerializer):

    # This is an instruction for the serializer, not a Production model field.
    # It tells the update method whether the existing poster should be removed.
    remove_poster = serializers.BooleanField(
        write_only=True,
        required=False,
        default=False,
    )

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
            "remove_poster",
            "director_name",
            "producer_name",
            "cast",
            "crew",
            "total_budget",
            "description",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "status",
            "created_at",
            "updated_at",
        ]

    # =========================================
    # NAME VALIDATION
    # =========================================

    def validate_name(self, value):

        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Production name cannot be empty."
            )

        return value

    # =========================================
    # CODE VALIDATION
    # =========================================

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

    # =========================================
    # POSTER VALIDATION
    # =========================================

    def validate_poster(self, value):

        if value and value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Poster image size cannot exceed 5 MB."
            )

        return value

    # =========================================
    # BUDGET VALIDATION
    # =========================================

    def validate_total_budget(self, value):

        if value is not None and value < 0:
            raise serializers.ValidationError(
                "Production budget cannot be negative."
            )

        return value

    # =========================================
    # CAST VALIDATION
    # =========================================

    def validate_cast(self, value):

        return value.strip()

    # =========================================
    # CREW VALIDATION
    # =========================================

    def validate_crew(self, value):

        return value.strip()

    # =========================================
    # GENERAL VALIDATION
    # =========================================

    def validate(self, attrs):

        if (
            self.instance
            and self.instance.status == Production.Status.ARCHIVED
        ):
            raise serializers.ValidationError(
                "Archived productions cannot be modified."
            )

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

    # =========================================
    # CREATE PRODUCTION
    # =========================================

    def create(self, validated_data):

        # remove_poster is not a field in the Production model.
        # Remove it before passing data to Django's model creation.
        validated_data.pop("remove_poster", None)

        return super().create(validated_data)

    # =========================================
    # UPDATE PRODUCTION
    # =========================================

    def update(self, instance, validated_data):

        # Read the poster-removal instruction separately.
        remove_poster = validated_data.pop(
            "remove_poster",
            False,
        )

        # If requested, clear the poster field.
        if remove_poster:
            validated_data["poster"] = None

        # Keep the old poster's file information so we can delete
        # the old file after a successful update.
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

        # Get the poster filename after the update.
        new_poster_name = (
            updated_instance.poster.name
            if updated_instance.poster
            else None
        )

        # DELETE OLD POSTER FILE
        # Only delete the old file when it has actually been replaced
        # or removed.
        if (
            old_poster_name
            and old_poster_name != new_poster_name
        ):
            old_poster_storage.delete(
                old_poster_name
            )

        return updated_instance
