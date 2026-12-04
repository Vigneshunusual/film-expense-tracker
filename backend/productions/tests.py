from datetime import date
import os
import tempfile
from io import BytesIO

from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import (
    User,
    Organization,
    OrganizationMembership,
)

from .models import Production


# ============================================================
# 1. PRODUCTION MODEL TESTS
# ============================================================

class ProductionModelTests(TestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Test Organization"
        )

    def create_production(
        self,
        name="Test Film",
        code="FILM-001",
        start_date=date(2026, 1, 1),
        end_date=None,
        production_status=None,
    ):
        data = {
            "organization": self.organization,
            "name": name,
            "code": code,
            "start_date": start_date,
            "end_date": end_date,
        }

        if production_status is not None:
            data["status"] = production_status

        return Production.objects.create(**data)

    def test_production_creation(self):
        production = self.create_production()

        self.assertEqual(production.name, "Test Film")
        self.assertEqual(production.code, "FILM-001")
        self.assertEqual(production.organization, self.organization)

    def test_default_status_is_planned(self):
        production = self.create_production()

        self.assertEqual(
            production.status,
            Production.Status.PLANNED,
        )

    def test_production_status_choices(self):
        expected = {
            "PLANNED",
            "ACTIVE",
            "COMPLETED",
            "ARCHIVED",
        }

        actual = {
            value for value, label in Production.Status.choices
        }

        self.assertEqual(actual, expected)

    def test_production_string_representation(self):
        production = self.create_production()

        self.assertEqual(
            str(production),
            "Test Film (FILM-001)",
        )

    def test_production_code_unique_within_organization(self):
        self.create_production(code="FILM-001")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_production(
                    name="Another Film",
                    code="FILM-001",
                )

    def test_same_code_allowed_in_different_organizations(self):
        self.create_production(code="FILM-001")

        another_organization = Organization.objects.create(
            name="Another Organization"
        )

        production = Production.objects.create(
            organization=another_organization,
            name="Another Film",
            code="FILM-001",
            start_date=date(2026, 2, 1),
        )

        self.assertEqual(production.code, "FILM-001")

    def test_production_can_have_null_end_date(self):
        production = self.create_production(end_date=None)

        self.assertIsNone(production.end_date)

    def test_production_can_have_valid_end_date(self):
        production = self.create_production(
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
        )

        self.assertEqual(
            production.end_date,
            date(2026, 12, 31),
        )

    def test_production_can_store_cast_and_crew(self):
        production = self.create_production()

        production.cast = "Vijay, Trisha"
        production.crew = "Sandy, GVM"
        production.save()

        production.refresh_from_db()

        self.assertEqual(production.cast, "Vijay, Trisha")
        self.assertEqual(production.crew, "Sandy, GVM")

    def test_cast_and_crew_are_optional(self):
        production = self.create_production()

        self.assertEqual(production.cast, "")
        self.assertEqual(production.crew, "")


# ============================================================
# 2. PRODUCTION API TESTS
# ============================================================

class ProductionAPITests(APITestCase):

    def setUp(self):

        self.organization = Organization.objects.create(
            name="API Test Organization"
        )

        self.owner = User.objects.create_user(
            username="apiowner",
            email="apiowner@test.com",
            password="TestPassword123!",
        )

        self.manager = User.objects.create_user(
            username="apimanager",
            email="apimanager@test.com",
            password="TestPassword123!",
        )

        self.accountant = User.objects.create_user(
            username="apiaccountant",
            email="apiaccountant@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=self.owner,
            organization=self.organization,
            role=OrganizationMembership.Role.OWNER,
        )

        OrganizationMembership.objects.create(
            user=self.manager,
            organization=self.organization,
            role=OrganizationMembership.Role.MANAGER,
        )

        OrganizationMembership.objects.create(
            user=self.accountant,
            organization=self.organization,
            role=OrganizationMembership.Role.ACCOUNTANT,
        )

        self.production1 = Production.objects.create(
            organization=self.organization,
            name="API Test Film One",
            code="API-001",
            start_date="2026-01-01",
        )

        self.production2 = Production.objects.create(
            organization=self.organization,
            name="API Test Film Two",
            code="API-002",
            start_date="2026-02-01",
        )

        self.production_url = "/api/productions/"

    # --------------------------------------------------------
    # PRODUCTION CREATION
    # --------------------------------------------------------

    def test_owner_can_create_production(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.production_url,
            {
                "name": "New Film",
                "code": "API-003",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            Production.objects.filter(
                organization=self.organization,
                code="API-003",
            ).exists()
        )

    def test_manager_cannot_create_production(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.post(
            self.production_url,
            {
                "name": "Unauthorized Film",
                "code": "API-004",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_accountant_cannot_create_production(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.post(
            self.production_url,
            {
                "name": "Accountant Film",
                "code": "API-005",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------------
    # PRODUCTION LIST
    # --------------------------------------------------------

    def test_owner_can_view_all_productions(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.production_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_manager_can_view_all_productions(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.get(self.production_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_accountant_can_view_all_productions(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.get(self.production_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    # --------------------------------------------------------
    # PRODUCTION DETAILS
    # --------------------------------------------------------

    def test_owner_can_view_production_details(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            f"{self.production_url}{self.production1.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_manager_can_view_production_details(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.get(
            f"{self.production_url}{self.production1.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_accountant_can_view_production_details(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.get(
            f"{self.production_url}{self.production1.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    # --------------------------------------------------------
    # PRODUCTION UPDATE
    # --------------------------------------------------------

    def test_owner_can_update_production(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            f"{self.production_url}{self.production1.id}/",
            {"name": "Updated Film"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.production1.refresh_from_db()
        self.assertEqual(self.production1.name, "Updated Film")

    def test_manager_can_update_production(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.patch(
            f"{self.production_url}{self.production1.id}/",
            {"name": "Manager Updated Film"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_accountant_cannot_update_production(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.patch(
            f"{self.production_url}{self.production1.id}/",
            {"name": "Unauthorized Update"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------------
    # PRODUCTION LIFECYCLE
    # --------------------------------------------------------

    def test_owner_can_activate_production(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/activate/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.production1.refresh_from_db()
        self.assertEqual(
            self.production1.status,
            Production.Status.ACTIVE,
        )

    def test_manager_cannot_activate_production(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/activate/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_accountant_cannot_activate_production(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/activate/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_owner_can_complete_active_production(self):
        self.production1.status = Production.Status.ACTIVE
        self.production1.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/complete/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.production1.refresh_from_db()
        self.assertEqual(
            self.production1.status,
            Production.Status.COMPLETED,
        )

    def test_manager_cannot_complete_production(self):
        self.production1.status = Production.Status.ACTIVE
        self.production1.save()

        self.client.force_authenticate(user=self.manager)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/complete/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.production1.refresh_from_db()
        self.assertEqual(self.production1.status, Production.Status.ACTIVE)

    def test_accountant_cannot_complete_production(self):
        self.production1.status = Production.Status.ACTIVE
        self.production1.save()

        self.client.force_authenticate(user=self.accountant)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/complete/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.production1.refresh_from_db()
        self.assertEqual(self.production1.status, Production.Status.ACTIVE)

    def test_owner_cannot_complete_planned_production(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/complete/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_owner_cannot_activate_non_planned_production(self):
        self.client.force_authenticate(user=self.owner)

        for non_planned_status in [
            Production.Status.ACTIVE,
            Production.Status.COMPLETED,
            Production.Status.ARCHIVED,
        ]:
            self.production1.status = non_planned_status
            self.production1.save()

            response = self.client.post(
                f"{self.production_url}{self.production1.id}/activate/"
            )

            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("detail", response.data)

    def test_owner_cannot_complete_completed_or_archived_production(self):
        self.client.force_authenticate(user=self.owner)

        for invalid_status in [
            Production.Status.COMPLETED,
            Production.Status.ARCHIVED,
        ]:
            self.production1.status = invalid_status
            self.production1.save()

            response = self.client.post(
                f"{self.production_url}{self.production1.id}/complete/"
            )

            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("detail", response.data)

    def test_lifecycle_response_includes_absolute_poster_url(self):
        # Verify Activate, Complete, Archive, and Restore views all pass
        # request context so poster returns a full http://testserver/ URL.
        with tempfile.TemporaryDirectory() as media_dir:
            with self.settings(MEDIA_ROOT=media_dir):
                self.client.force_authenticate(user=self.owner)

                buffer = BytesIO()
                Image.new("RGB", (50, 50), color="red").save(buffer, format="PNG")
                poster = SimpleUploadedFile(
                    "lifecycle.png",
                    buffer.getvalue(),
                    content_type="image/png",
                )

                patch_response = self.client.patch(
                    f"{self.production_url}{self.production1.id}/",
                    {"poster": poster},
                    format="multipart",
                )
                self.assertEqual(patch_response.status_code, status.HTTP_200_OK)

                # Valid sequential transitions covering all 4 lifecycle actions:
                # PLANNED -> activate -> ACTIVE -> complete -> COMPLETED
                # -> archive -> ARCHIVED -> restore -> PLANNED.
                for action in ["activate", "complete", "archive", "restore"]:
                    response = self.client.post(
                        f"{self.production_url}{self.production1.id}/{action}/"
                    )

                    self.assertEqual(response.status_code, status.HTTP_200_OK)
                    self.assertIn("production", response.data)

                    poster_url = response.data["production"].get("poster")
                    self.assertTrue(bool(poster_url))
                    self.assertTrue(poster_url.startswith("http://testserver/"))

    # --------------------------------------------------------
    # ARCHIVE AND RESTORE
    # --------------------------------------------------------

    def test_owner_can_archive_production(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/archive/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.production1.refresh_from_db()
        self.assertEqual(
            self.production1.status,
            Production.Status.ARCHIVED,
        )

    def test_owner_cannot_archive_already_archived_production(self):
        self.production1.status = Production.Status.ARCHIVED
        self.production1.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/archive/"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data.get("detail"),
            "Production is already archived.",
        )

    def test_manager_cannot_archive_production(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/archive/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_accountant_cannot_archive_production(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/archive/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_owner_can_restore_archived_production(self):
        self.production1.status = Production.Status.ARCHIVED
        self.production1.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/restore/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.production1.refresh_from_db()
        self.assertEqual(
            self.production1.status,
            Production.Status.PLANNED,
        )

    def test_owner_cannot_restore_active_or_completed_production(self):
        self.client.force_authenticate(user=self.owner)

        for non_archived_status in [
            Production.Status.ACTIVE,
            Production.Status.COMPLETED,
        ]:
            self.production1.status = non_archived_status
            self.production1.save()

            response = self.client.post(
                f"{self.production_url}{self.production1.id}/restore/"
            )

            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_manager_cannot_restore_production(self):
        self.production1.status = Production.Status.ARCHIVED
        self.production1.save()

        self.client.force_authenticate(user=self.manager)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/restore/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_accountant_cannot_restore_production(self):
        self.production1.status = Production.Status.ARCHIVED
        self.production1.save()

        self.client.force_authenticate(user=self.accountant)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/restore/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------------
    # VALIDATION
    # --------------------------------------------------------

    def test_duplicate_production_code_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.production_url,
            {
                "name": "Duplicate Film",
                "code": "API-001",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_invalid_production_dates_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.production_url,
            {
                "name": "Invalid Date Film",
                "code": "API-006",
                "start_date": "2026-12-31",
                "end_date": "2026-01-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_status_cannot_be_changed_directly(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            f"{self.production_url}{self.production1.id}/",
            {"status": "ACTIVE"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_archived_production_cannot_be_edited(self):
        self.production1.status = Production.Status.ARCHIVED
        self.production1.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            f"{self.production_url}{self.production1.id}/",
            {"name": "Attempted Update"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    # --------------------------------------------------------
    # TENANT ISOLATION
    # --------------------------------------------------------

    def test_user_cannot_access_another_organization_production(self):
        another_organization = Organization.objects.create(
            name="Another Organization"
        )

        another_user = User.objects.create_user(
            username="anotherowner",
            email="anotherowner@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=another_user,
            organization=another_organization,
            role=OrganizationMembership.Role.OWNER,
        )

        another_production = Production.objects.create(
            organization=another_organization,
            name="Other Film",
            code="OTHER-001",
            start_date="2026-01-01",
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            f"{self.production_url}{another_production.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_cannot_patch_another_organization_production(self):
        another_organization = Organization.objects.create(
            name="Foreign Patch Organization"
        )

        another_owner = User.objects.create_user(
            username="foreignpatchowner",
            email="foreignpatchowner@test.com",
            password="TestPassword123!",
        )

        another_manager = User.objects.create_user(
            username="foreignpatchmanager",
            email="foreignpatchmanager@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=another_owner,
            organization=another_organization,
            role=OrganizationMembership.Role.OWNER,
        )

        OrganizationMembership.objects.create(
            user=another_manager,
            organization=another_organization,
            role=OrganizationMembership.Role.MANAGER,
        )

        for foreign_user in [another_owner, another_manager]:
            self.client.force_authenticate(user=foreign_user)

            response = self.client.patch(
                f"{self.production_url}{self.production1.id}/",
                {"name": "Cross Tenant Tamper"},
                format="json",
            )

            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.production1.refresh_from_db()
        self.assertEqual(self.production1.name, "API Test Film One")

    def test_user_cannot_trigger_lifecycle_actions_on_another_organization_production(self):
        another_organization = Organization.objects.create(
            name="Foreign Lifecycle Organization"
        )

        another_owner = User.objects.create_user(
            username="foreignlifecycleowner",
            email="foreignlifecycleowner@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=another_owner,
            organization=another_organization,
            role=OrganizationMembership.Role.OWNER,
        )

        self.client.force_authenticate(user=another_owner)

        for action, target_status in [
            ("activate", Production.Status.PLANNED),
            ("complete", Production.Status.ACTIVE),
            ("archive", Production.Status.ACTIVE),
            ("restore", Production.Status.ARCHIVED),
        ]:
            self.production1.status = target_status
            self.production1.save()

            response = self.client.post(
                f"{self.production_url}{self.production1.id}/{action}/"
            )

            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
            self.production1.refresh_from_db()
            self.assertEqual(self.production1.status, target_status)

    def test_production_list_only_contains_own_organization(self):
        another_organization = Organization.objects.create(
            name="Second Organization"
        )

        Production.objects.create(
            organization=another_organization,
            name="Other Organization Film",
            code="OTHER-002",
            start_date="2026-01-01",
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.production_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_unauthenticated_user_cannot_access_productions(self):
        response = self.client.get(self.production_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


# ============================================================
# 3. PRODUCTION PROFILE API TESTS
# ============================================================

class ProductionProfileAPITests(APITestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Production Profile Test Organization"
        )

        self.owner = User.objects.create_user(
            username="profileowner",
            email="profileowner@test.com",
            password="TestPassword123!",
        )

        self.manager = User.objects.create_user(
            username="profilemanager",
            email="profilemanager@test.com",
            password="TestPassword123!",
        )

        self.accountant = User.objects.create_user(
            username="profileaccountant",
            email="profileaccountant@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=self.owner,
            organization=self.organization,
            role=OrganizationMembership.Role.OWNER,
        )

        OrganizationMembership.objects.create(
            user=self.manager,
            organization=self.organization,
            role=OrganizationMembership.Role.MANAGER,
        )

        OrganizationMembership.objects.create(
            user=self.accountant,
            organization=self.organization,
            role=OrganizationMembership.Role.ACCOUNTANT,
        )

        self.production = Production.objects.create(
            organization=self.organization,
            name="Profile Test Film",
            code="PROFILE-001",
            start_date="2026-01-01",
        )

        self.detail_url = f"/api/productions/{self.production.id}/"

    def test_owner_can_update_production_profile_fields(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "director_name": "Lokesh Kanagaraj",
                "producer_name": "Vignesh",
                "cast": "Vijay, Trisha",
                "crew": "Sandy, GVM",
                "total_budget": "100000000.00",
                "description": "An action thriller film.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()

        self.assertEqual(
            self.production.director_name,
            "Lokesh Kanagaraj",
        )
        self.assertEqual(
            self.production.producer_name,
            "Vignesh",
        )
        self.assertEqual(
            self.production.cast,
            "Vijay, Trisha",
        )
        self.assertEqual(
            self.production.crew,
            "Sandy, GVM",
        )
        self.assertEqual(
            str(self.production.total_budget),
            "100000000.00",
        )
        self.assertEqual(
            self.production.description,
            "An action thriller film.",
        )

    def test_manager_can_update_production_profile_fields(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.patch(
            self.detail_url,
            {
                "director_name": "Updated Director",
                "cast": "Actor One, Actor Two",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_accountant_cannot_update_production_profile_fields(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.patch(
            self.detail_url,
            {"director_name": "Unauthorized Director"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_production_profile_fields_are_returned_in_detail_response(self):
        self.production.director_name = "Lokesh Kanagaraj"
        self.production.producer_name = "Vignesh"
        self.production.cast = "Vijay, Trisha"
        self.production.crew = "Sandy, GVM"
        self.production.total_budget = "100000000.00"
        self.production.description = "An action thriller film."
        self.production.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["director_name"],
            "Lokesh Kanagaraj",
        )
        self.assertEqual(
            response.data["producer_name"],
            "Vignesh",
        )
        self.assertEqual(
            response.data["cast"],
            "Vijay, Trisha",
        )
        self.assertEqual(
            response.data["crew"],
            "Sandy, GVM",
        )
        self.assertEqual(
            response.data["total_budget"],
            "100000000.00",
        )
        self.assertEqual(
            response.data["description"],
            "An action thriller film.",
        )
        self.assertIn("poster", response.data)

    def test_negative_production_budget_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {"total_budget": "-5000"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_zero_production_budget_is_allowed(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {"total_budget": "0"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_decimal_production_budget_is_allowed(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {"total_budget": "100000000.50"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_non_numeric_production_budget_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {"total_budget": "abc"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_optional_profile_text_fields_can_be_empty(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "director_name": "",
                "producer_name": "",
                "cast": "",
                "crew": "",
                "description": "",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_cast_and_crew_whitespace_is_trimmed(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "cast": "  Vijay, Trisha  ",
                "crew": "  Sandy, GVM  ",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.production.refresh_from_db()

        self.assertEqual(self.production.cast, "Vijay, Trisha")
        self.assertEqual(self.production.crew, "Sandy, GVM")

    def test_owner_can_upload_production_poster(self):
        self.client.force_authenticate(user=self.owner)

        image_buffer = BytesIO()
        image = Image.new("RGB", (100, 100), color="white")
        image.save(image_buffer, format="PNG")

        poster = SimpleUploadedFile(
            "poster.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

        with tempfile.TemporaryDirectory() as media_dir:
            with self.settings(MEDIA_ROOT=media_dir):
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
                self.assertTrue(bool(self.production.poster))


# ============================================================
# 4. PRODUCTION PROFILE AND POSTER EDGE CASES
# ============================================================

class ProductionProfileValidationTests(APITestCase):

    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.media_directory.name
        )
        self.settings_override.enable()

        self.organization = Organization.objects.create(
            name="Profile Validation Organization"
        )

        self.owner = User.objects.create_user(
            username="validationowner",
            email="validationowner@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=self.owner,
            organization=self.organization,
            role=OrganizationMembership.Role.OWNER,
        )

        self.production = Production.objects.create(
            organization=self.organization,
            name="Validation Film",
            code="VALIDATION-001",
            start_date="2026-01-01",
        )

        self.detail_url = f"/api/productions/{self.production.pk}/"

        self.client.force_authenticate(user=self.owner)

    def tearDown(self):
        self.settings_override.disable()
        self.media_directory.cleanup()

    def create_test_image(self, filename="poster.png", color="red"):
        buffer = BytesIO()

        image = Image.new(
            "RGB",
            (100, 100),
            color=color,
        )

        image.save(buffer, format="PNG")

        return SimpleUploadedFile(
            filename,
            buffer.getvalue(),
            content_type="image/png",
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
        self.assertFalse(bool(self.production.poster))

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

        self.assertIn("poster", response.data)

    def test_existing_poster_can_be_replaced(self):
        first_response = self.client.patch(
            self.detail_url,
            {"poster": self.create_test_image("first.png", "red")},
            format="multipart",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()
        old_path = self.production.poster.path

        self.assertTrue(os.path.exists(old_path))

        # Execute transaction.on_commit() callbacks inside APITestCase
        # to simulate database commit cleanup.
        with self.captureOnCommitCallbacks(execute=True):
            second_response = self.client.patch(
                self.detail_url,
                {"poster": self.create_test_image("second.png", "blue")},
                format="multipart",
            )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()
        new_path = self.production.poster.path

        self.assertNotEqual(old_path, new_path)
        self.assertTrue(os.path.exists(new_path))
        self.assertFalse(os.path.exists(old_path))

    def test_existing_poster_can_be_removed(self):
        upload_response = self.client.patch(
            self.detail_url,
            {"poster": self.create_test_image()},
            format="multipart",
        )

        self.assertEqual(
            upload_response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()
        old_path = self.production.poster.path

        self.assertTrue(os.path.exists(old_path))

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

        self.assertFalse(bool(self.production.poster))
        self.assertFalse(os.path.exists(old_path))