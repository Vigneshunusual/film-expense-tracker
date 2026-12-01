import os
import tempfile

from io import BytesIO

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
    ):

        buffer = BytesIO()

        image = Image.new(
            "RGB",
            (100, 100),
            color=color,
        )

        image.save(
            buffer,
            format="PNG",
        )

        return SimpleUploadedFile(
            filename,
            buffer.getvalue(),
            content_type="image/png",
        )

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