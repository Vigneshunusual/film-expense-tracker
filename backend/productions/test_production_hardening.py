
from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import (
    User,
    Organization,
    OrganizationMembership,
)

from .models import Production


class ProductionHardeningModelTests(TestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Hardening Test Organization"
        )

    def test_database_rejects_end_date_before_start_date(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Production.objects.create(
                    organization=self.organization,
                    name="Invalid Date Film",
                    code="INVALID-001",
                    start_date=date(2026, 12, 31),
                    end_date=date(2026, 1, 1),
                )

    def test_database_accepts_valid_date_range(self):
        production = Production.objects.create(
            organization=self.organization,
            name="Valid Date Film",
            code="VALID-001",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
        )

        self.assertEqual(
            production.end_date,
            date(2026, 12, 31),
        )

    def test_database_allows_null_end_date(self):
        production = Production.objects.create(
            organization=self.organization,
            name="Ongoing Film",
            code="ONGOING-001",
            start_date=date(2026, 1, 1),
            end_date=None,
        )

        self.assertIsNone(production.end_date)

    def test_database_stores_cast_and_crew(self):
        production = Production.objects.create(
            organization=self.organization,
            name="Cast Crew Film",
            code="CAST-CREW-001",
            start_date=date(2026, 1, 1),
            cast="Vijay, Trisha",
            crew="Sandy, GVM",
        )

        production.refresh_from_db()

        self.assertEqual(production.cast, "Vijay, Trisha")
        self.assertEqual(production.crew, "Sandy, GVM")


class ProductionHardeningAPITests(APITestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Hardening API Organization"
        )

        self.owner = User.objects.create_user(
            username="hardeningowner",
            email="hardeningowner@test.com",
            password="TestPassword123!",
        )

        self.manager = User.objects.create_user(
            username="hardeningmanager",
            email="hardeningmanager@test.com",
            password="TestPassword123!",
        )

        self.accountant = User.objects.create_user(
            username="hardeningaccountant",
            email="hardeningaccountant@test.com",
            password="TestPassword123!",
        )

        self.no_membership_user = User.objects.create_user(
            username="nomembership",
            email="nomembership@test.com",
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
            name="Hardening Test Film",
            code="HARD-001",
            start_date="2026-01-01",
        )

        self.list_url = "/api/productions/"
        self.detail_url = f"/api/productions/{self.production.pk}/"

    # --------------------------------------------------
    # PRODUCTION CREATION
    # --------------------------------------------------

    def test_new_production_always_starts_as_planned(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.list_url,
            {
                "name": "New Planned Film",
                "code": "HARD-002",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        production = Production.objects.get(
            code="HARD-002",
            organization=self.organization,
        )

        self.assertEqual(
            production.status,
            Production.Status.PLANNED,
        )

    def test_active_status_cannot_be_submitted_during_creation(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.list_url,
            {
                "name": "Active Film",
                "code": "HARD-003",
                "start_date": "2026-03-01",
                "status": "ACTIVE",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_completed_status_cannot_be_submitted_during_creation(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.list_url,
            {
                "name": "Completed Film",
                "code": "HARD-004",
                "start_date": "2026-03-01",
                "status": "COMPLETED",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    # --------------------------------------------------
    # NAME AND CODE VALIDATION
    # --------------------------------------------------

    def test_whitespace_only_name_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.list_url,
            {
                "name": "     ",
                "code": "HARD-005",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_whitespace_only_code_is_rejected(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.list_url,
            {
                "name": "Valid Name",
                "code": "     ",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_production_code_is_saved_in_uppercase(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            self.list_url,
            {
                "name": "Lowercase Code Film",
                "code": "hard-006",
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
                code="HARD-006",
            ).exists()
        )

    # --------------------------------------------------
    # MEMBERSHIP HANDLING
    # --------------------------------------------------

    def test_user_without_membership_gets_empty_production_list(self):
        self.client.force_authenticate(
            user=self.no_membership_user
        )

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(response.data, [])

    def test_user_without_membership_cannot_create_production(self):
        self.client.force_authenticate(
            user=self.no_membership_user
        )

        response = self.client.post(
            self.list_url,
            {
                "name": "No Membership Film",
                "code": "HARD-007",
                "start_date": "2026-03-01",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_user_without_membership_cannot_view_production_detail(self):
        self.client.force_authenticate(
            user=self.no_membership_user
        )

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # --------------------------------------------------
    # RESTORE VALIDATION
    # --------------------------------------------------

    def test_owner_cannot_restore_non_archived_production(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            f"{self.detail_url}restore/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # --------------------------------------------------
    # CAST AND CREW TEXT FIELD VALIDATION
    # --------------------------------------------------

    def test_owner_can_update_cast_and_crew(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "cast": "Vijay, Trisha",
                "crew": "Sandy, GVM",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()

        self.assertEqual(self.production.cast, "Vijay, Trisha")
        self.assertEqual(self.production.crew, "Sandy, GVM")

    def test_manager_can_update_cast_and_crew(self):
        self.client.force_authenticate(user=self.manager)

        response = self.client.patch(
            self.detail_url,
            {
                "cast": "Vijay",
                "crew": "Sandy",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_accountant_cannot_update_cast_and_crew(self):
        self.client.force_authenticate(user=self.accountant)

        response = self.client.patch(
            self.detail_url,
            {
                "cast": "Unauthorized Actor",
                "crew": "Unauthorized Crew",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_cast_and_crew_are_returned_in_production_detail(self):
        self.production.cast = "Vijay, Trisha"
        self.production.crew = "Sandy, GVM"
        self.production.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(response.data["cast"], "Vijay, Trisha")
        self.assertEqual(response.data["crew"], "Sandy, GVM")

    def test_cast_and_crew_can_be_cleared(self):
        self.production.cast = "Vijay, Trisha"
        self.production.crew = "Sandy, GVM"
        self.production.save()

        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            self.detail_url,
            {
                "cast": "",
                "crew": "",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.production.refresh_from_db()

        self.assertEqual(self.production.cast, "")
        self.assertEqual(self.production.crew, "")

    # --------------------------------------------------
    # AUTHENTICATION
    # --------------------------------------------------

    def test_unauthenticated_user_cannot_access_productions(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
