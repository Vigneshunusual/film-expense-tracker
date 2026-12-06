from PIL import Image, UnidentifiedImageError

from django.db import transaction

from rest_framework import serializers

from budgets.services import validate_production_total_budget_update

from .models import Production
from .permissions import get_membership

# Supported web poster formats matching frontend recommendations.
ALLOWED_POSTER_FORMATS = {"PNG", "JPEG", "WEBP"}
MAX_POSTER_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB

# Description limits aligned with EditProductionModal.jsx on the frontend.
MAX_DESCRIPTION_CHARS = 1000
MAX_DESCRIPTION_WORDS = 100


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

        if not value:
            return value

        if value.size > MAX_POSTER_SIZE_BYTES:
            raise serializers.ValidationError(
                "Poster image size cannot exceed 5 MB."
            )

        # Verify actual image format using Pillow and rewind the stream
        # so Django storage reads all bytes from the beginning when saving.
        try:
            value.seek(0)
            with Image.open(value) as image:
                image_format = (image.format or "").upper()
        except (UnidentifiedImageError, OSError) as exc:
            raise serializers.ValidationError(
                "Upload a valid PNG, JPEG, or WEBP image file."
            ) from exc
        finally:
            value.seek(0)

        if image_format not in ALLOWED_POSTER_FORMATS:
            raise serializers.ValidationError(
                "Unsupported poster format. Only PNG, JPEG, and WEBP "
                "images are allowed."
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
    # CAST & CREW VALIDATION
    # =========================================

    def validate_cast(self, value):

        return value.strip()

    def validate_crew(self, value):

        return value.strip()

    # =========================================
    # DESCRIPTION VALIDATION
    # =========================================

    def validate_description(self, value):

        cleaned = value.strip()

        if len(cleaned) > MAX_DESCRIPTION_CHARS:
            raise serializers.ValidationError(
                f"Description cannot exceed {MAX_DESCRIPTION_CHARS} characters."
            )

        words = cleaned.split() if cleaned else []

        if len(words) > MAX_DESCRIPTION_WORDS:
            raise serializers.ValidationError(
                f"Description cannot exceed {MAX_DESCRIPTION_WORDS} words."
            )

        return cleaned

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
            if self.instance:
                status_message = (
                    "Status cannot be updated directly. "
                    "Use lifecycle actions instead."
                )
            else:
                status_message = (
                    "New productions always start as PLANNED. "
                    "Use lifecycle actions to change status."
                )

            raise serializers.ValidationError({
                "status": status_message
            })

        # Reject ambiguous requests that upload a poster and request removal
        # at the same time instead of silently dropping the uploaded file.
        if attrs.get("poster") and attrs.get("remove_poster"):
            raise serializers.ValidationError({
                "poster": (
                    "Cannot upload a new poster and remove the poster "
                    "in the same request."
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
        validated_data.pop("remove_poster", None)

        has_poster_upload = bool(validated_data.get("poster"))
        instance = Production(**validated_data)

        try:
            instance.save(force_insert=True)
        except Exception:
            # If FileField.pre_save() wrote an uploaded poster to storage before
            # the DB insert failed (e.g. IntegrityError), delete the orphan file.
            if (
                has_poster_upload
                and instance.poster
                and instance.poster.name
                and getattr(instance.poster, "_committed", False)
            ):
                instance.poster.storage.delete(instance.poster.name)
            raise

        return instance

    # =========================================
    # UPDATE PRODUCTION
    # =========================================

    def update(self, instance, validated_data):

        # Read the poster-removal instruction separately.
        remove_poster = validated_data.pop(
            "remove_poster",
            False,
        )

        new_poster_uploaded = bool(validated_data.get("poster"))

        # Only clear the existing poster when remove_poster is requested
        # without a new upload.
        if remove_poster and not new_poster_uploaded:
            validated_data["poster"] = None

        with transaction.atomic():
            # Lock the Production row so total_budget reductions/clearing
            # serialize cleanly with concurrent department budget allocations.
            locked_instance = Production.objects.select_for_update().get(
                pk=instance.pk
            )

            if locked_instance.status == Production.Status.ARCHIVED:
                raise serializers.ValidationError(
                    "Archived productions cannot be modified."
                )

            if "total_budget" in validated_data:
                validate_production_total_budget_update(
                    locked_instance,
                    validated_data["total_budget"],
                )

            # Keep the old poster's file information so we can safely delete
            # the old file AFTER the database transaction commits.
            old_poster_name = (
                locked_instance.poster.name
                if locked_instance.poster
                else None
            )

            old_poster_storage = (
                locked_instance.poster.storage
                if locked_instance.poster
                else None
            )

            try:
                updated_instance = super().update(
                    locked_instance,
                    validated_data,
                )
            except Exception:
                # Clean up a newly written upload if DB update rolls back,
                # while leaving any pre-existing poster untouched.
                if (
                    new_poster_uploaded
                    and locked_instance.poster
                    and locked_instance.poster.name
                    and locked_instance.poster.name != old_poster_name
                    and getattr(locked_instance.poster, "_committed", False)
                ):
                    locked_instance.poster.storage.delete(
                        locked_instance.poster.name
                    )
                raise

            # Get the poster filename after the update.
            new_poster_name = (
                updated_instance.poster.name
                if updated_instance.poster
                else None
            )

            # Schedule old poster deletion only after the transaction commits.
            # This guarantees a failed or rolled-back transaction never leaves
            # a production record pointing to a deleted file.
            if (
                old_poster_name
                and old_poster_name != new_poster_name
            ):
                def delete_old_poster():
                    old_poster_storage.delete(old_poster_name)

                transaction.on_commit(delete_old_poster)

            return updated_instance