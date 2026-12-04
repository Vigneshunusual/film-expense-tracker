import os
import tempfile
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from django.test import override_settings
from django.core.files.uploadedfile import SimpleUploadedFile

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import (
    User,
    Organization,
    OrganizationMembership,
)

from .models import Production
from .serializers import ProductionSerializer


class ProductionPosterAPITests(APITestCase):

    def setUp(self):

        self.media_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.media_directory.name
        )

        self.settings_override.enable()

        self.organization = Organization.objects.create(
            name="Poster Test Organization"
        )

        self.owner = User.objects.create_user(
            username="posterowner",
            email="posterowner@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=self.owner,
            organization=self.organization,
            role=OrganizationMembership.Role.OWNER,
        )

        self.production = Production.objects.create(
            organization=self.organization,
            name="Poster Test Film",
            code="POSTER-001",
            start_date="2026-01-01",
        )

        self.list_url = "/api/productions/"
        self.detail_url = (
            f"/api/productions/{self.production.pk}/"
        )

        self.client.force_authenticate(
            user=self.owner
        )

    def tearDown(self):

        self.settings_override.disable()
        self.media_directory.cleanup()

    def create_test_image(
        self,
        filename="poster.png",
        color="red",
        image_format="PNG",
        content_type="image/png",
    ):

        buffer = BytesIO()

        image = Image.new(
            "RGB",
            (100, 100),
            color=color,
        )

        image.save(
            buffer,
            format=image_format,
        )

        return SimpleUploadedFile(
            filename,
            buffer.getvalue(),
            content_type=content_type,
        )

    def get_saved_poster_files(self):
        posters_dir = os.path.join(
            self.media_directory.name,
            "productions",
            "posters",
        )
        if not os.path.exists(posters_dir):
            return []
        return os.listdir(posters_dir)

    def test_owner_can_upload_valid_poster(self):

        poster = self.create_test_image()

        response = self.client.patch(
            self.detail_url,
            {"poster": poster},
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.production.refresh_from_db()

        self.assertTrue(
            bool(self.production.poster)
        )

        self.assertTrue(
            os.path.exists(
                self.production.poster.path
            )
        )

    def test_invalid_image_is_rejected(self):

        invalid_file = SimpleUploadedFile(
            "invalid.png",
            b"This is not a valid image.",
            content_type="image/png",
        )

        response = self.client.patch(
            self.detail_url,
            {"poster": invalid_file},
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.production.refresh_from_db()

        self.assertFalse(
            bool(self.production.poster)
        )

    def test_image_larger_than_5mb_is_rejected(self):

        buffer = BytesIO()

        image = Image.effect_noise(
            (1500, 1500),
            100,
        ).convert("RGB")

        image.save(
            buffer,
            format="PNG",
            compress_level=0,
        )

        image_data = buffer.getvalue()

        self.assertGreater(
            len(image_data),
            5 * 1024 * 1024,
        )

        poster = SimpleUploadedFile(
            "large-poster.png",
            image_data,
            content_type="image/png",
        )

        response = self.client.patch(
            self.detail_url,
            {"poster": poster},
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "poster",
            response.data,
        )

    def test_existing_poster_can_be_replaced(self):

        first_poster = self.create_test_image(
            filename="first.png",
            color="red",
        )

        first_response = self.client.patch(
            self.detail_url,
            {"poster": first_poster},
            format="multipart",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()

        old_path = self.production.poster.path

        self.assertTrue(
            os.path.exists(old_path)
        )

        second_poster = self.create_test_image(
            filename="second.png",
            color="blue",
        )

        # Execute transaction.on_commit() callbacks to simulate DB commit
        # inside Django's APITestCase test transaction.
        with self.captureOnCommitCallbacks(execute=True):
            second_response = self.client.patch(
                self.detail_url,
                {"poster": second_poster},
                format="multipart",
            )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()

        new_path = self.production.poster.path

        self.assertNotEqual(
            old_path,
            new_path,
        )

        self.assertTrue(
            os.path.exists(new_path)
        )

        self.assertFalse(
            os.path.exists(old_path)
        )

    def test_existing_poster_can_be_removed(self):

        poster = self.create_test_image()

        upload_response = self.client.patch(
            self.detail_url,
            {"poster": poster},
            format="multipart",
        )

        self.assertEqual(
            upload_response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()

        old_path = self.production.poster.path

        self.assertTrue(
            os.path.exists(old_path)
        )

        with self.captureOnCommitCallbacks(execute=True):
            remove_response = self.client.patch(
                self.detail_url,
                {"poster": None},
                format="json",
            )

        self.assertEqual(
            remove_response.status_code,
            status.HTTP_200_OK,
            remove_response.data,
        )

        self.production.refresh_from_db()

        self.assertFalse(
            bool(self.production.poster)
        )

        self.assertFalse(
            os.path.exists(old_path)
        )

    # --------------------------------------------------------
    # REGRESSION TESTS: MULTIPART REMOVAL, FORMATS & ROLLBACK
    # --------------------------------------------------------

    def test_multipart_remove_poster_flag_removes_poster_and_deletes_file(self):
        # Matches the React EditProductionModal FormData payload: remove_poster="true".
        poster = self.create_test_image(filename="to-remove.png")

        upload_response = self.client.patch(
            self.detail_url,
            {"poster": poster},
            format="multipart",
        )
        self.assertEqual(upload_response.status_code, status.HTTP_200_OK)

        self.production.refresh_from_db()
        old_path = self.production.poster.path
        self.assertTrue(os.path.exists(old_path))

        with self.captureOnCommitCallbacks(execute=True):
            remove_response = self.client.patch(
                self.detail_url,
                {"remove_poster": "true"},
                format="multipart",
            )

        self.assertEqual(
            remove_response.status_code,
            status.HTTP_200_OK,
            remove_response.data,
        )

        self.production.refresh_from_db()
        self.assertFalse(bool(self.production.poster))
        self.assertIsNone(remove_response.data["poster"])
        self.assertFalse(os.path.exists(old_path))

    def test_conflicting_poster_and_remove_poster_is_rejected(self):
        initial_poster = self.create_test_image(filename="keep-me.png")

        upload_response = self.client.patch(
            self.detail_url,
            {"poster": initial_poster},
            format="multipart",
        )
        self.assertEqual(upload_response.status_code, status.HTTP_200_OK)

        self.production.refresh_from_db()
        original_path = self.production.poster.path
        files_before = self.get_saved_poster_files()

        new_poster = self.create_test_image(filename="conflict.png", color="green")

        with self.captureOnCommitCallbacks(execute=True):
            conflict_response = self.client.patch(
                self.detail_url,
                {
                    "poster": new_poster,
                    "remove_poster": "true",
                },
                format="multipart",
            )

        self.assertEqual(conflict_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("poster", conflict_response.data)

        self.production.refresh_from_db()
        self.assertEqual(self.production.poster.path, original_path)
        self.assertTrue(os.path.exists(original_path))
        self.assertEqual(self.get_saved_poster_files(), files_before)

    def test_supported_jpeg_and_webp_posters_are_accepted(self):
        jpeg_poster = self.create_test_image(
            filename="poster.jpg",
            image_format="JPEG",
            content_type="image/jpeg",
        )

        jpeg_response = self.client.patch(
            self.detail_url,
            {"poster": jpeg_poster},
            format="multipart",
        )
        self.assertEqual(jpeg_response.status_code, status.HTTP_200_OK, jpeg_response.data)

        webp_poster = self.create_test_image(
            filename="poster.webp",
            image_format="WEBP",
            content_type="image/webp",
        )

        with self.captureOnCommitCallbacks(execute=True):
            webp_response = self.client.patch(
                self.detail_url,
                {"poster": webp_poster},
                format="multipart",
            )
        self.assertEqual(webp_response.status_code, status.HTTP_200_OK, webp_response.data)

    def test_unsupported_gif_poster_format_is_rejected(self):
        gif_poster = self.create_test_image(
            filename="animated.gif",
            image_format="GIF",
            content_type="image/gif",
        )

        response = self.client.patch(
            self.detail_url,
            {"poster": gif_poster},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("poster", response.data)

    def test_old_poster_is_not_deleted_before_transaction_commit(self):
        initial_poster = self.create_test_image(filename="before-commit.png")
        self.client.patch(self.detail_url, {"poster": initial_poster}, format="multipart")
        self.production.refresh_from_db()
        old_path = self.production.poster.path

        replacement = self.create_test_image(filename="after-commit.png", color="blue")

        # Without executing on_commit callbacks, old_path must remain on disk
        # until the database transaction actually commits.
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            response = self.client.patch(
                self.detail_url,
                {"poster": replacement},
                format="multipart",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(callbacks), 1)
        self.assertTrue(os.path.exists(old_path))

    def test_poster_replacement_rollback_preserves_old_poster_and_cleans_new_file(self):
        Production.objects.create(
            organization=self.organization,
            name="Existing Film",
            code="EXISTING-001",
            start_date="2026-01-01",
        )

        initial_poster = self.create_test_image(filename="safe-old.png")
        upload_response = self.client.patch(
            self.detail_url,
            {"poster": initial_poster},
            format="multipart",
        )
        self.assertEqual(upload_response.status_code, status.HTTP_200_OK)

        self.production.refresh_from_db()
        old_path = self.production.poster.path
        files_before_rollback = self.get_saved_poster_files()

        replacement = self.create_test_image(filename="failed-new.png", color="blue")

        # Allow the serializer past validate_code() so PostgreSQL raises a real
        # IntegrityError during update(), forcing save_production_safely to roll back.
        with patch.object(
            ProductionSerializer,
            "validate_code",
            side_effect=lambda value: value.strip().upper(),
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.patch(
                    self.detail_url,
                    {
                        "code": "EXISTING-001",
                        "poster": replacement,
                    },
                    format="multipart",
                )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("code", response.data)

        self.production.refresh_from_db()
        self.assertEqual(self.production.code, "POSTER-001")
        self.assertEqual(self.production.poster.path, old_path)
        self.assertTrue(os.path.exists(old_path))
        self.assertEqual(self.get_saved_poster_files(), files_before_rollback)

    def test_poster_create_rollback_cleans_new_file(self):
        new_poster = self.create_test_image(filename="create-rollback.png")
        files_before = self.get_saved_poster_files()

        # Bypass validate_code() so PostgreSQL unique constraint rejects the INSERT
        # after FileField.pre_save() has written the file, verifying orphan cleanup.
        with patch.object(
            ProductionSerializer,
            "validate_code",
            side_effect=lambda value: value.strip().upper(),
        ):
            response = self.client.post(
                self.list_url,
                {
                    "name": "Duplicate Rollback Film",
                    "code": "POSTER-001",
                    "start_date": "2026-02-01",
                    "poster": new_poster,
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("code", response.data)
        self.assertEqual(self.get_saved_poster_files(), files_before)