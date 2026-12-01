from datetime import date
import base64

from io import BytesIO
from PIL import Image

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction

from rest_framework.test import APITestCase
from rest_framework import status

from accounts.models import User, Organization, OrganizationMembership
from .models import Production, ProductionPerson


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


# ============================================================
# 2. PRODUCTION API TESTS
# ============================================================

class ProductionAPITests(APITestCase):

    def setUp(self):

        self.organization = Organization.objects.create(
            name="API Test Organization"
        )

        # Create users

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

        # Organization memberships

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

        # Productions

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

    def test_owner_cannot_complete_planned_production(self):

        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{self.production1.id}/complete/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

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

    def test_owner_cannot_update_another_organization_production(self):

        another_organization = Organization.objects.create(
            name="Third Organization"
        )

        production = Production.objects.create(
            organization=another_organization,
            name="Other Film",
            code="OTHER-003",
            start_date="2026-01-01",
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            f"{self.production_url}{production.id}/",
            {"name": "Unauthorized Update"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        production.refresh_from_db()

        self.assertEqual(production.name, "Other Film")

    def test_owner_cannot_archive_another_organization_production(self):

        another_organization = Organization.objects.create(
            name="Fourth Organization"
        )

        production = Production.objects.create(
            organization=another_organization,
            name="Other Film",
            code="OTHER-004",
            start_date="2026-01-01",
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.production_url}{production.id}/archive/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        production.refresh_from_db()

        self.assertEqual(
            production.status,
            Production.Status.PLANNED,
        )

    # --------------------------------------------------------
    # AUTHENTICATION
    # --------------------------------------------------------

    def test_unauthenticated_user_cannot_list_productions(self):

        response = self.client.get(self.production_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_unauthenticated_user_cannot_create_production(self):

        response = self.client.post(
            self.production_url,
            {
                "name": "Unauthorized Film",
                "code": "UNAUTH-001",
                "start_date": "2026-01-01",
            },
            format="json",
        )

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
            str(self.production.total_budget),
            "100000000.00",
        )
        self.assertEqual(
            self.production.description,
            "An action thriller film.",
        )

    def test_legacy_cast_members_write_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "cast_members": "New Actor",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.production.refresh_from_db()

        self.assertEqual(
            self.production.cast_members,
            "",
        )

    def test_manager_can_update_production_profile_fields(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.patch(
            self.detail_url,
            {"director_name": "Updated Director"},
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

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_production_profile_fields_are_returned_in_detail_response(self):
        self.production.director_name = "Lokesh Kanagaraj"
        self.production.producer_name = "Vignesh"
        self.production.total_budget = "100000000.00"
        self.production.description = "An action thriller film."
        self.production.cast_members = "Actor One\\nActor Two"
        self.production.save()

        self.client.force_authenticate(user=self.owner)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["director_name"], "Lokesh Kanagaraj")
        self.assertEqual(response.data["producer_name"], "Vignesh")
        self.assertEqual(response.data["total_budget"], "100000000.00")
        self.assertEqual(response.data["description"], "An action thriller film.")
        self.assertEqual(response.data["cast_members"], "Actor One\\nActor Two")
        self.assertIn("poster", response.data)

    def test_negative_production_budget_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {"total_budget": "-5000"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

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

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_optional_profile_text_fields_can_be_empty(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "director_name": "",
                "producer_name": "",
                "description": "",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_owner_can_upload_production_poster(self):
        self.client.force_authenticate(user=self.owner)

        # Generate a valid PNG image for testing.
        image_buffer = BytesIO()

        image = Image.new("RGB", (100, 100), color="white")
        image.save(image_buffer, format="PNG")

        poster = SimpleUploadedFile(
            "poster.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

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
# 4. PRODUCTION CAST AND CREW API TESTS
# ============================================================

class ProductionPeopleAPITests(APITestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Cast Crew Test Organization"
        )

        self.owner = User.objects.create_user(
            username="castowner",
            email="castowner@test.com",
            password="TestPassword123!",
        )
        self.manager = User.objects.create_user(
            username="castmanager",
            email="castmanager@test.com",
            password="TestPassword123!",
        )
        self.accountant = User.objects.create_user(
            username="castaccountant",
            email="castaccountant@test.com",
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
            name="Cast Crew Test Film",
            code="CAST-001",
            start_date="2026-01-01",
        )
        self.people_url = f"/api/productions/{self.production.id}/people/"

    # Add and list
    def test_owner_can_add_cast_member(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Hero", "name": "Vijay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(ProductionPerson.objects.filter(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        ).exists())


    def test_same_person_can_be_added_to_different_productions(self):
        second_production = Production.objects.create(
            organization=self.organization,
            name="Second Film",
            code="CAST-SECOND",
            start_date="2026-02-01",
        )

        self.client.force_authenticate(user=self.owner)

        first_response = self.client.post(
            self.people_url,
            {
                "category": "CAST",
                "role": "Hero",
                "name": "Vijay",
            },
            format="json",
        )

        second_response = self.client.post(
            f"/api/productions/{second_production.pk}/people/",
            {
                "category": "CAST",
                "role": "Hero",
                "name": "Vijay",
            },
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            second_response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            ProductionPerson.objects.filter(name="Vijay").count(),
            2,
        )

    def test_owner_can_add_crew_member(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "CREW", "role": "Music Director", "name": "Anirudh"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_custom_role_is_allowed(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Comedian", "name": "Yogi Babu"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["role"], "Comedian")

    def test_owner_can_list_cast_and_crew(self):
        ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        )
        self.client.force_authenticate(user=self.owner)
        response = self.client.get(self.people_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_manager_can_list_cast_and_crew(self):
        self.client.force_authenticate(user=self.manager)
        response = self.client.get(self.people_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_accountant_can_list_cast_and_crew(self):
        self.client.force_authenticate(user=self.accountant)
        response = self.client.get(self.people_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    # Edit and delete
    def test_owner_can_edit_person(self):
        person = ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Old Name"
        )
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(
            f"{self.people_url}{person.id}/", {"name": "Updated Name"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        person.refresh_from_db()
        self.assertEqual(person.name, "Updated Name")

    def test_owner_can_delete_person(self):
        person = ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        )
        self.client.force_authenticate(user=self.owner)
        response = self.client.delete(f"{self.people_url}{person.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(ProductionPerson.objects.filter(pk=person.pk).exists())

    # Manager permissions
    def test_manager_can_add_person(self):
        self.client.force_authenticate(user=self.manager)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Heroine", "name": "Trisha"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_manager_can_edit_person(self):
        person = ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        )
        self.client.force_authenticate(user=self.manager)
        response = self.client.patch(
            f"{self.people_url}{person.id}/", {"name": "Updated Vijay"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_manager_can_delete_person(self):
        person = ProductionPerson.objects.create(
            production=self.production, category="CREW", role="Editor", name="Editor One"
        )
        self.client.force_authenticate(user=self.manager)
        response = self.client.delete(f"{self.people_url}{person.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    # Accountant is read-only
    def test_accountant_cannot_add_person(self):
        self.client.force_authenticate(user=self.accountant)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Hero", "name": "Vijay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_accountant_cannot_edit_person(self):
        person = ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        )
        self.client.force_authenticate(user=self.accountant)
        response = self.client.patch(
            f"{self.people_url}{person.id}/", {"name": "Changed"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_accountant_cannot_delete_person(self):
        person = ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        )
        self.client.force_authenticate(user=self.accountant)
        response = self.client.delete(f"{self.people_url}{person.id}/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # Validation
    def test_invalid_category_is_rejected(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "OTHER", "role": "Hero", "name": "Vijay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_empty_role_is_rejected(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "", "name": "Vijay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_empty_name_is_rejected(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Hero", "name": ""},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # Tenant isolation
    def test_cannot_view_another_organizations_people(self):
        other_org = Organization.objects.create(name="Another Cast Organization")
        other_production = Production.objects.create(
            organization=other_org,
            name="Another Film",
            code="OTHER-CAST",
            start_date="2026-01-01",
        )
        ProductionPerson.objects.create(
            production=other_production, category="CAST", role="Hero", name="Other Actor"
        )
        self.client.force_authenticate(user=self.owner)
        response = self.client.get(
            f"/api/productions/{other_production.id}/people/"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_edit_person_through_another_production_url(self):
        other_production = Production.objects.create(
            organization=self.organization,
            name="Second Film",
            code="CAST-002",
            start_date="2026-02-01",
        )
        person = ProductionPerson.objects.create(
            production=self.production, category="CAST", role="Hero", name="Vijay"
        )
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(
            f"/api/productions/{other_production.id}/people/{person.id}/",
            {"name": "Unauthorized Change"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # Archived production and authentication
    def test_archived_production_cannot_add_person(self):
        self.production.status = Production.Status.ARCHIVED
        self.production.save()
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Hero", "name": "Vijay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unauthenticated_user_cannot_list_people(self):
        response = self.client.get(self.people_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unauthenticated_user_cannot_add_person(self):
        response = self.client.post(
            self.people_url,
            {"category": "CAST", "role": "Hero", "name": "Vijay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

