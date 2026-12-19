from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Organization, OrganizationMembership, User
from productions.models import Production

from .models import (
    DepartmentBudget,
    DepartmentTemplate,
    ProductionCustomDepartment,
)
from .services import NOT_CONFIGURED_MESSAGE


class BudgetModuleAPITestBase(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="OGC Productions")
        self.other_org = Organization.objects.create(name="Rival Studios")

        self.owner = User.objects.create_user(
            username="budget_owner",
            email="budget_owner@test.com",
            password="TestPassword123!",
        )
        self.manager = User.objects.create_user(
            username="budget_manager",
            email="budget_manager@test.com",
            password="TestPassword123!",
        )
        self.accountant = User.objects.create_user(
            username="budget_accountant",
            email="budget_accountant@test.com",
            password="TestPassword123!",
        )
        self.outsider = User.objects.create_user(
            username="budget_outsider",
            email="budget_outsider@test.com",
            password="TestPassword123!",
        )
        self.no_org_user = User.objects.create_user(
            username="budget_noorg",
            email="budget_noorg@test.com",
            password="TestPassword123!",
        )

        OrganizationMembership.objects.create(
            user=self.owner,
            organization=self.org,
            role=OrganizationMembership.Role.OWNER,
        )
        OrganizationMembership.objects.create(
            user=self.manager,
            organization=self.org,
            role=OrganizationMembership.Role.MANAGER,
        )
        OrganizationMembership.objects.create(
            user=self.accountant,
            organization=self.org,
            role=OrganizationMembership.Role.ACCOUNTANT,
        )
        OrganizationMembership.objects.create(
            user=self.outsider,
            organization=self.other_org,
            role=OrganizationMembership.Role.OWNER,
        )

        self.movie_a = Production.objects.create(
            organization=self.org,
            name="Movie A",
            code="MVA-001",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("5000000.00"),
        )
        self.movie_b = Production.objects.create(
            organization=self.org,
            name="Movie B",
            code="MVB-001",
            status=Production.Status.PLANNED,
            start_date=date(2026, 6, 1),
            total_budget=Decimal("2000000.00"),
        )
        self.movie_unconfigured = Production.objects.create(
            organization=self.org,
            name="Movie Unconfigured",
            code="MVU-001",
            status=Production.Status.PLANNED,
            start_date=date(2026, 7, 1),
            total_budget=None,
        )
        self.movie_completed = Production.objects.create(
            organization=self.org,
            name="Movie Completed",
            code="MVC-001",
            status=Production.Status.COMPLETED,
            start_date=date(2026, 1, 1),
            total_budget=Decimal("1000000.00"),
        )
        self.movie_archived = Production.objects.create(
            organization=self.org,
            name="Movie Archived",
            code="MVA-ARC",
            status=Production.Status.ARCHIVED,
            start_date=date(2026, 1, 1),
            total_budget=Decimal("1000000.00"),
        )
        self.other_movie = Production.objects.create(
            organization=self.other_org,
            name="Rival Film",
            code="RIV-001",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("4000000.00"),
        )

        self.camera_tmpl = DepartmentTemplate.objects.get(code="CAMERA")
        self.food_tmpl = DepartmentTemplate.objects.get(code="FOOD")
        self.lighting_tmpl = DepartmentTemplate.objects.get(code="LIGHTING")

    def _create_builtin_budget(
        self,
        production,
        template,
        *,
        description="",
        allocated_amount=Decimal("0.00"),
        is_active=True,
        sort_order=None,
    ):
        identity, _ = ProductionCustomDepartment.objects.get_or_create(
            production=production,
            department_template=template,
            defaults={
                "name": "",
                "code": "",
                "description": description,
                "is_active": True,
                "sort_order": (
                    sort_order if sort_order is not None else template.sort_order
                ),
            },
        )
        if description and identity.description != description:
            identity.description = description
            identity.save(update_fields=["description", "updated_at"])
        return DepartmentBudget.objects.create(
            production=production,
            custom_department=identity,
            allocated_amount=allocated_amount,
            is_active=is_active,
            sort_order=(
                sort_order if sort_order is not None else template.sort_order
            ),
        )


class BudgetPermissionAndTenantIsolationAPITests(BudgetModuleAPITestBase):
    def test_unauthenticated_and_no_org_access_blocked(self):
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"
        depts_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"

        # Unauthenticated users cannot access the budget overview.
        self.assertEqual(
            self.client.get(overview_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Unauthenticated users cannot access the new department list endpoint.
        self.assertEqual(
            self.client.get(depts_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertEqual(
            self.client.patch(
                overview_url,
                {
                    "departments": [
                        {
                            "department_template_id": self.camera_tmpl.id,
                            "allocated_amount": "1000.00",
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertEqual(
            self.client.post(
                depts_url,
                {"department_template_id": self.camera_tmpl.id},
                format="json",
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Authenticated users without an organization are denied.
        self.client.force_authenticate(user=self.no_org_user)

        self.assertEqual(
            self.client.get(overview_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Users without an organization cannot access the department list.
        self.assertEqual(
            self.client.get(depts_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            self.client.post(
                depts_url,
                {"department_template_id": self.camera_tmpl.id},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_cross_organization_isolation(self):
        self.client.force_authenticate(user=self.outsider)

        self.assertEqual(
            self.client.get(
                f"/api/productions/{self.movie_a.id}/budgets/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            self.client.post(
                f"/api/productions/{self.movie_a.id}/budgets/departments/",
                {"department_template_id": self.camera_tmpl.id},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            self.client.patch(
                f"/api/productions/{self.movie_a.id}/budgets/",
                {
                    "departments": [
                        {
                            "department_template_id": self.camera_tmpl.id,
                            "allocated_amount": "1000.00",
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_accountant_is_strictly_read_only_and_manager_can_edit(self):
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"
        depts_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"

        self.client.force_authenticate(user=self.accountant)

        get_resp = self.client.get(overview_url)
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)

        post_resp = self.client.post(
            depts_url,
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(post_resp.status_code, status.HTTP_403_FORBIDDEN)

        patch_resp = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "100000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_403_FORBIDDEN)

        # MANAGER can select identity (no DepartmentBudget created) and allocate positively.
        self.client.force_authenticate(user=self.manager)

        mgr_select = self.client.post(
            f"/api/productions/{self.movie_b.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(mgr_select.status_code, status.HTTP_200_OK)
        self.assertIsNone(mgr_select.data["department_budget_id"])
        self.assertFalse(mgr_select.data["has_budget_allocation"])

        mgr_patch = self.client.patch(
            f"/api/productions/{self.movie_b.id}/budgets/",
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "250000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(mgr_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(
            mgr_patch.data["summary"]["total_allocated"],
            "250000.00",
        )

    def test_removed_legacy_detail_restore_and_subcategory_urls_return_404(self):
        self.client.force_authenticate(user=self.owner)

        self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "100000.00",
                    }
                ]
            },
            format="json",
        )
        dept_id = DepartmentBudget.objects.get(
            production=self.movie_a,
            custom_department__department_template=self.camera_tmpl,
        ).id

        # The department list endpoint returns ACTIVE records plus NOT_ADDED templates.
        list_resp = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in list_resp.data if item["id"] is not None],
            [dept_id],
        )
        self.assertTrue(
            any(
                item["status"] == "NOT_ADDED"
                and item["id"] is None
                and item["department_template_id"] is not None
                for item in list_resp.data
            )
        )

        # Legacy department detail and subcategory endpoints remain unavailable.
        self.assertEqual(
            self.client.get(
                f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            self.client.patch(
                f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/",
                {"allocated_amount": "100.00"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            self.client.delete(
                f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            self.client.post(
                f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/restore/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            self.client.post(
                f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/subcategories/",
                {"name": "Sub"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )


class BudgetDashboardAndBulkSaveAPITests(BudgetModuleAPITestBase):
    def test_overview_and_department_selection_and_custom_isolation(self):
        self.client.force_authenticate(user=self.owner)

        initial = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/"
        )
        self.assertEqual(initial.status_code, status.HTTP_200_OK)
        self.assertEqual(initial.data["summary"]["total_budget"], "5000000.00")
        self.assertEqual(initial.data["summary"]["total_allocated"], "0.00")
        self.assertEqual(initial.data["summary"]["unallocated"], "5000000.00")
        self.assertEqual(initial.data["summary"]["department_count"], 0)
        self.assertEqual(
            initial.data["summary"]["allocation_status"],
            "NOT_ALLOCATED",
        )
        self.assertFalse(initial.data["summary"]["is_read_only"])
        self.assertGreaterEqual(len(initial.data["departments"]), 19)

        # Select Camera built-in twice: never creates DepartmentBudget.
        select_1 = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(select_1.status_code, status.HTTP_200_OK)
        self.assertIsNone(select_1.data["department_budget_id"])
        self.assertFalse(select_1.data["has_budget_allocation"])
        self.assertIsNone(select_1.data["allocated_amount"])
        self.assertFalse(select_1.data["is_custom"])

        select_2 = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(select_2.status_code, status.HTTP_200_OK)
        self.assertIsNone(select_2.data["department_budget_id"])

        # Create custom department strictly for Movie A (zero DepartmentBudget created).
        custom = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/",
            {"name": "Drone Unit"},
            format="json",
        )
        self.assertEqual(custom.status_code, status.HTTP_201_CREATED)
        self.assertTrue(custom.data["is_custom"])
        self.assertEqual(custom.data["code"], "DRONE_UNIT")
        self.assertIsNone(custom.data["department_budget_id"])
        self.assertFalse(custom.data["has_budget_allocation"])
        self.assertIsNone(custom.data["allocated_amount"])
        drone_cd_id = custom.data["custom_department_id"]
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.movie_a).count(),
            0,
        )

        # Movie B must NOT see Movie A's custom department.
        movie_b_overview = self.client.get(
            f"/api/productions/{self.movie_b.id}/budgets/"
        )
        self.assertEqual(movie_b_overview.status_code, status.HTTP_200_OK)

        movie_b_names = {
            d["name"] for d in movie_b_overview.data["departments"]
        }
        self.assertNotIn("Drone Unit", movie_b_names)

        # Bulk PATCH explicitly allocates Camera, custom Drone Unit, and Food.
        save_resp = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "500000.00",
                    },
                    {
                        "custom_department_id": drone_cd_id,
                        "allocated_amount": "100000.00",
                    },
                    {
                        "department_template_id": self.food_tmpl.id,
                        "allocated_amount": "400000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(save_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            save_resp.data["summary"]["total_allocated"],
            "1000000.00",
        )
        self.assertEqual(
            save_resp.data["summary"]["unallocated"],
            "4000000.00",
        )
        self.assertEqual(save_resp.data["summary"]["department_count"], 3)
        self.assertEqual(
            save_resp.data["summary"]["allocation_status"],
            "UNDER_ALLOCATED",
        )

        # Filter allocated vs unallocated + search.
        filtered_alloc = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/?filter=allocated"
        )
        self.assertEqual(len(filtered_alloc.data["departments"]), 3)

        filtered_search = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/?search=drone"
        )
        self.assertEqual(len(filtered_search.data["departments"]), 1)
        self.assertEqual(
            filtered_search.data["departments"][0]["name"],
            "Drone Unit",
        )

        # Clearing an existing active allocation via bulk PATCH by setting it to 0.00.
        drone_budget_id = filtered_search.data["departments"][0][
            "department_budget_id"
        ]
        clear_one = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "id": drone_budget_id,
                        "allocated_amount": "0.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(clear_one.status_code, status.HTTP_200_OK)
        self.assertEqual(
            clear_one.data["summary"]["total_allocated"],
            "900000.00",
        )

    def test_bulk_patch_validation_atomicity_and_cross_reference_duplicates(self):
        other_cd = ProductionCustomDepartment.objects.create(
            production=self.other_movie,
            name="Rival Unit",
        )
        other_dept = DepartmentBudget.objects.create(
            production=self.other_movie,
            custom_department=other_cd,
        )

        self.client.force_authenticate(user=self.owner)

        self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "50000.00",
                    }
                ]
            },
            format="json",
        )
        cam_id = DepartmentBudget.objects.get(
            production=self.movie_a,
            custom_department__department_template=self.camera_tmpl,
        ).id

        # Reject empty departments list, negative, > 2 decimals, new zero, and foreign IDs.
        for bad_payload in (
            {"departments": []},
            {"departments": [{"id": cam_id, "allocated_amount": "-10.00"}]},
            {"departments": [{"id": cam_id, "allocated_amount": "10.123"}]},
            {
                "departments": [
                    {
                        "department_template_id": self.food_tmpl.id,
                        "allocated_amount": "0.00",
                    }
                ]
            },
            {
                "departments": [
                    {
                        "id": other_dept.id,
                        "allocated_amount": "1000.00",
                    }
                ]
            },
            {
                "departments": [
                    {
                        "custom_department_id": other_cd.id,
                        "allocated_amount": "1000.00",
                    }
                ]
            },
            # Cross-reference duplicate: id then department_template_id.
            {
                "departments": [
                    {
                        "id": cam_id,
                        "allocated_amount": "100.00",
                    },
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "200.00",
                    },
                ]
            },
            # Cross-reference duplicate: department_template_id then id.
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "200.00",
                    },
                    {
                        "id": cam_id,
                        "allocated_amount": "100.00",
                    },
                ]
            },
        ):
            resp = self.client.patch(
                f"/api/productions/{self.movie_a.id}/budgets/",
                bad_payload,
                format="json",
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Over-budget batch rolls back completely.
        over = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "id": cam_id,
                        "allocated_amount": "2000000.00",
                    },
                    {
                        "department_template_id": self.food_tmpl.id,
                        "allocated_amount": "3500000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(over.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            DepartmentBudget.objects.get(pk=cam_id).allocated_amount,
            Decimal("50000.00"),
        )
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
                custom_department__department_template=self.food_tmpl,
            ).exists()
        )

    def test_unconfigured_null_total_budget_rules(self):
        self.client.force_authenticate(user=self.owner)

        unconf_overview = (
            f"/api/productions/{self.movie_unconfigured.id}/budgets/"
        )
        unconf_depts = (
            f"/api/productions/{self.movie_unconfigured.id}/budgets/departments/"
        )

        # Selecting built-in or creating custom works without DepartmentBudget.
        selected = self.client.post(
            unconf_depts,
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(selected.status_code, status.HTTP_200_OK)
        self.assertIsNone(selected.data["department_budget_id"])

        # Saving a new 0.00 allocation is rejected (ZERO_ALLOCATION_NOT_ALLOWED),
        # while an existing zero record can still be saved at 0.00, and positive allocation is blocked.
        new_zero = self.client.patch(
            unconf_overview,
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "0.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(new_zero.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ZERO_ALLOCATION_NOT_ALLOWED", str(new_zero.data))

        existing_zero = self._create_builtin_budget(
            self.movie_unconfigured,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
        )
        save_zero = self.client.patch(
            unconf_overview,
            {
                "departments": [
                    {
                        "id": existing_zero.id,
                        "allocated_amount": "0.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(save_zero.status_code, status.HTTP_200_OK)

        save_positive = self.client.patch(
            unconf_overview,
            {
                "departments": [
                    {
                        "id": existing_zero.id,
                        "allocated_amount": "5000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(
            save_positive.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn(NOT_CONFIGURED_MESSAGE, str(save_positive.data))

    def test_completed_and_archived_productions_are_read_only_for_everyone(self):
        for prod in (self.movie_completed, self.movie_archived):
            overview_url = f"/api/productions/{prod.id}/budgets/"
            depts_url = f"/api/productions/{prod.id}/budgets/departments/"

            for user in (self.owner, self.manager, self.accountant):
                self.client.force_authenticate(user=user)

                get_resp = self.client.get(overview_url)
                self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
                self.assertTrue(get_resp.data["summary"]["is_read_only"])

            for writer in (self.owner, self.manager):
                self.client.force_authenticate(user=writer)

                blocked_create = self.client.post(
                    depts_url,
                    {"department_template_id": self.camera_tmpl.id},
                    format="json",
                )
                self.assertEqual(
                    blocked_create.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

                blocked_patch = self.client.patch(
                    overview_url,
                    {
                        "departments": [
                            {
                                "department_template_id": self.camera_tmpl.id,
                                "allocated_amount": "1000.00",
                            }
                        ]
                    },
                    format="json",
                )
                self.assertEqual(
                    blocked_patch.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_production_budget_reduction_and_clearing_blocked_when_below_allocated(
        self,
    ):
        self.client.force_authenticate(user=self.owner)

        # Allocate 10,00,000 in Camera + 8,00,000 in Food = 18,00,000 total.
        save_resp = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "1000000.00",
                    },
                    {
                        "department_template_id": self.food_tmpl.id,
                        "allocated_amount": "800000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(save_resp.status_code, status.HTTP_200_OK)

        production_url = f"/api/productions/{self.movie_a.id}/"

        reject_lower = self.client.patch(
            production_url,
            {"total_budget": "1700000.00"},
            format="json",
        )
        self.assertEqual(
            reject_lower.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        reject_clear = self.client.patch(
            production_url,
            {"total_budget": None},
            format="json",
        )
        self.assertEqual(
            reject_clear.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.movie_a.refresh_from_db()
        self.assertEqual(
            self.movie_a.total_budget,
            Decimal("5000000.00"),
        )

        # Allow reducing exactly to 18,00,000 (unallocated = 0.00).
        allow_equal = self.client.patch(
            production_url,
            {"total_budget": "1800000.00"},
            format="json",
        )
        self.assertEqual(allow_equal.status_code, status.HTTP_200_OK)

        self.movie_a.refresh_from_db()
        self.assertEqual(
            self.movie_a.total_budget,
            Decimal("1800000.00"),
        )

        overview_after = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/"
        )
        self.assertEqual(
            overview_after.data["summary"]["unallocated"],
            "0.00",
        )
        self.assertEqual(
            overview_after.data["summary"]["allocation_status"],
            "FULLY_ALLOCATED",
        )

    def test_custom_department_description_persistence_and_permissions(self):
        custom_url = (
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/"
        )
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"
        departments_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )

        self.client.force_authenticate(user=self.owner)

        # 1. Legacy custom department with an empty description.
        legacy_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Legacy Custom",
        )
        legacy_custom = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=legacy_cd,
        )
        self.assertEqual(legacy_cd.description, "")

        # 2. Description is accepted when creating a custom department.
        expected_desc = (
            "General production expenses not covered by "
            "predefined departments."
        )
        desc_on_create = self.client.post(
            custom_url,
            {
                "name": "Misc",
                "description": (
                    "  General production expenses not covered by "
                    "predefined departments.  "
                ),
            },
            format="json",
        )
        self.assertEqual(
            desc_on_create.status_code,
            status.HTTP_201_CREATED,
            desc_on_create.data,
        )
        self.assertEqual(desc_on_create.data["description"], expected_desc)
        self.assertIsNone(desc_on_create.data["department_budget_id"])
        self.assertFalse(desc_on_create.data["has_budget_allocation"])

        misc_cd_id = desc_on_create.data["custom_department_id"]
        misc_identity = ProductionCustomDepartment.objects.get(pk=misc_cd_id)
        self.assertEqual(misc_identity.description, expected_desc)
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
                custom_department=misc_identity,
            ).exists()
        )

        # 3. A zero initial amount creates identity only, not an allocation.
        zero_amount_resp = self.client.post(
            custom_url,
            {
                "name": "Zero Allocation Unit",
                "description": "Created without an initial allocation.",
                "initial_amount": "0.00",
            },
            format="json",
        )
        self.assertEqual(
            zero_amount_resp.status_code,
            status.HTTP_201_CREATED,
            zero_amount_resp.data,
        )
        self.assertEqual(
            zero_amount_resp.data["description"],
            "Created without an initial allocation.",
        )
        self.assertIsNone(zero_amount_resp.data["department_budget_id"])
        self.assertFalse(zero_amount_resp.data["has_budget_allocation"])

        zero_identity = ProductionCustomDepartment.objects.get(
            pk=zero_amount_resp.data["custom_department_id"]
        )
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
                custom_department=zero_identity,
            ).exists()
        )

        # 4. A positive initial amount creates both identity and allocation.
        positive_amount_resp = self.client.post(
            custom_url,
            {
                "name": "Drone Unit",
                "description": "Drone camera and aerial operations.",
                "initial_amount": "150000.00",
            },
            format="json",
        )
        self.assertEqual(
            positive_amount_resp.status_code,
            status.HTTP_201_CREATED,
            positive_amount_resp.data,
        )
        self.assertEqual(
            positive_amount_resp.data["description"],
            "Drone camera and aerial operations.",
        )
        self.assertTrue(positive_amount_resp.data["has_budget_allocation"])
        self.assertIsNotNone(
            positive_amount_resp.data["department_budget_id"]
        )

        drone_cd_id = positive_amount_resp.data["custom_department_id"]
        drone_budget_id = positive_amount_resp.data["department_budget_id"]
        drone_identity = ProductionCustomDepartment.objects.get(
            pk=drone_cd_id
        )
        drone_budget = DepartmentBudget.objects.get(pk=drone_budget_id)

        self.assertEqual(drone_budget.production, self.movie_a)
        self.assertEqual(drone_budget.custom_department, drone_identity)
        self.assertEqual(
            drone_budget.allocated_amount,
            Decimal("150000.00"),
        )

        # 5. Fill the remaining budget, then verify another initial allocation
        # is rejected and the failed request leaves no records behind.
        fill_budget_resp = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "custom_department_id": drone_cd_id,
                        "allocated_amount": "150000.00",
                    },
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "4850000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(
            fill_budget_resp.status_code,
            status.HTTP_200_OK,
            fill_budget_resp.data,
        )
        self.assertEqual(
            fill_budget_resp.data["summary"]["total_allocated"],
            "5000000.00",
        )

        before_custom_count = ProductionCustomDepartment.objects.filter(
            production=self.movie_a,
            department_template__isnull=True,
        ).count()
        before_budget_count = DepartmentBudget.objects.filter(
            production=self.movie_a,
        ).count()

        over_budget_resp = self.client.post(
            custom_url,
            {
                "name": "Over Budget Unit",
                "description": "This should not be saved.",
                "initial_amount": "1.00",
            },
            format="json",
        )
        self.assertEqual(
            over_budget_resp.status_code,
            status.HTTP_400_BAD_REQUEST,
            over_budget_resp.data,
        )
        self.assertFalse(
            ProductionCustomDepartment.objects.filter(
                production=self.movie_a,
                name="Over Budget Unit",
            ).exists()
        )
        self.assertEqual(
            ProductionCustomDepartment.objects.filter(
                production=self.movie_a,
                department_template__isnull=True,
            ).count(),
            before_custom_count,
        )
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
            ).count(),
            before_budget_count,
        )

        # 6. The legacy /departments/ endpoint must not accept custom
        # department creation with a description.
        legacy_desc_on_create = self.client.post(
            departments_url,
            {
                "name": "Legacy Misc",
                "description": "Should not be accepted here.",
            },
            format="json",
        )
        self.assertEqual(
            legacy_desc_on_create.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # 7. Name-only creation remains supported for Schedule callers.
        no_desc_resp = self.client.post(
            custom_url,
            {"name": "Helicopter Unit"},
            format="json",
        )
        self.assertEqual(
            no_desc_resp.status_code,
            status.HTTP_201_CREATED,
            no_desc_resp.data,
        )
        self.assertEqual(no_desc_resp.data["description"], "")
        self.assertIsNone(no_desc_resp.data["department_budget_id"])

        # 8. Manage Departments can still update a custom description.
        misc_edit = self.client.patch(
            f"{custom_url}{misc_cd_id}/",
            {
                "description": "  Updated general production expenses.  ",
            },
            format="json",
        )
        self.assertEqual(
            misc_edit.status_code,
            status.HTTP_200_OK,
            misc_edit.data,
        )
        updated_desc = "Updated general production expenses."
        self.assertEqual(misc_edit.data["description"], updated_desc)

        misc_identity.refresh_from_db()
        self.assertEqual(misc_identity.description, updated_desc)

        # 9. Verify descriptions and allocation state in the overview.
        overview_resp = self.client.get(overview_url)
        self.assertEqual(
            overview_resp.status_code,
            status.HTTP_200_OK,
        )
        by_name = {
            item["name"]: item
            for item in overview_resp.data["departments"]
        }

        self.assertEqual(by_name["Misc"]["description"], updated_desc)
        self.assertEqual(
            by_name["Zero Allocation Unit"]["description"],
            "Created without an initial allocation.",
        )
        self.assertEqual(
            by_name["Drone Unit"]["description"],
            "Drone camera and aerial operations.",
        )
        self.assertEqual(by_name["Helicopter Unit"]["description"], "")
        self.assertEqual(by_name[legacy_custom.name]["description"], "")
        self.assertEqual(
            by_name["Camera"]["description"],
            self.camera_tmpl.description,
        )
        self.assertTrue(by_name["Drone Unit"]["has_budget_allocation"])
        self.assertFalse(
            by_name["Zero Allocation Unit"]["has_budget_allocation"]
        )

        # 10. Reject descriptions longer than 1,000 characters.
        too_long = self.client.patch(
            f"{custom_url}{misc_cd_id}/",
            {"description": "x" * 1001},
            format="json",
        )
        self.assertEqual(
            too_long.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # 11. Built-in selection must reject a description override here.
        original_camera_description = self.camera_tmpl.description
        builtin_desc = self.client.post(
            departments_url,
            {
                "department_template_id": self.camera_tmpl.id,
                "description": "Custom override attempt",
            },
            format="json",
        )
        self.assertEqual(
            builtin_desc.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.camera_tmpl.refresh_from_db()
        self.assertEqual(
            self.camera_tmpl.description,
            original_camera_description,
        )

        # 12. ACCOUNTANT cannot create custom departments.
        self.client.force_authenticate(user=self.accountant)
        acct_resp = self.client.post(
            custom_url,
            {"name": "Acct Dept"},
            format="json",
        )
        self.assertEqual(
            acct_resp.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # 13. Another organization cannot access this production.
        self.client.force_authenticate(user=self.outsider)
        outsider_resp = self.client.post(
            custom_url,
            {"name": "Outsider Dept"},
            format="json",
        )
        self.assertEqual(
            outsider_resp.status_code,
            status.HTTP_404_NOT_FOUND,
        )


class ManageDepartmentsAPITests(BudgetModuleAPITestBase):
    def test_manage_departments_edit_description_isolation_for_builtin_and_custom(
        self,
    ):
        self.client.force_authenticate(user=self.owner)

        depts_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        depts_b_url = (
            f"/api/productions/{self.movie_b.id}/budgets/departments/"
        )

        cam_a = self._create_builtin_budget(
            self.movie_a,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            sort_order=self.camera_tmpl.sort_order,
        )
        cam_b = self._create_builtin_budget(
            self.movie_b,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            sort_order=self.camera_tmpl.sort_order,
        )
        drone_a = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/",
            {"name": "Drone Unit"},
            format="json",
        )
        self.assertEqual(drone_a.status_code, status.HTTP_201_CREATED)

        original_tmpl_desc = self.camera_tmpl.description
        cam_a_id = cam_a.id
        drone_cd_id = drone_a.data["custom_department_id"]

        # Update built-in Camera description only for Movie A.
        edit_builtin = self.client.patch(
            f"{depts_a_url}{cam_a_id}/",
            {
                "description": (
                    "  Main unit Sony Venice cinema cameras.  "
                ),
                "name": "Should Ignore Name",
                "allocated_amount": "999.00",
            },
            format="json",
        )

        self.assertEqual(
            edit_builtin.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            edit_builtin.data["description"],
            "Main unit Sony Venice cinema cameras.",
        )
        self.assertEqual(
            edit_builtin.data["name"],
            self.camera_tmpl.name,
        )
        self.assertEqual(
            edit_builtin.data["allocated_amount"],
            "0.00",
        )

        # Global template and Movie B remain unchanged.
        self.camera_tmpl.refresh_from_db()
        self.assertEqual(
            self.camera_tmpl.description,
            original_tmpl_desc,
        )

        overview_b = self.client.get(
            f"/api/productions/{self.movie_b.id}/budgets/"
        )
        b_cam = next(
            item
            for item in overview_b.data["departments"]
            if item["department_template_id"] == self.camera_tmpl.id
        )
        self.assertEqual(
            b_cam["description"],
            original_tmpl_desc,
        )

        # Movie A overview reflects the production-specific override.
        overview_a = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/"
        )
        a_cam = next(
            item
            for item in overview_a.data["departments"]
            if item["department_template_id"] == self.camera_tmpl.id
        )
        self.assertEqual(
            a_cam["description"],
            "Main unit Sony Venice cinema cameras.",
        )

        # Edit unallocated custom department description via custom-departments detail endpoint.
        edit_custom = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/{drone_cd_id}/",
            {"description": "Aerial gimbal and FPV operators."},
            format="json",
        )
        self.assertEqual(
            edit_custom.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            edit_custom.data["description"],
            "Aerial gimbal and FPV operators.",
        )
        self.assertIsNone(edit_custom.data["department_budget_id"])

        # Descriptions over 1,000 characters are rejected.
        too_long = self.client.patch(
            f"{depts_a_url}{cam_a_id}/",
            {"description": "a" * 1001},
            format="json",
        )
        self.assertEqual(
            too_long.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_manage_departments_soft_delete_financial_safety_and_restore(self):
        self.client.force_authenticate(user=self.owner)

        overview_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/"
        )
        depts_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        depts_b_url = (
            f"/api/productions/{self.movie_b.id}/budgets/departments/"
        )

        cam_a = self._create_builtin_budget(
            self.movie_a,
            self.camera_tmpl,
            description="Movie A Camera override",
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=self.camera_tmpl.sort_order,
        )
        cam_b = self._create_builtin_budget(
            self.movie_b,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=self.camera_tmpl.sort_order,
        )
        food_a = self._create_builtin_budget(
            self.movie_a,
            self.food_tmpl,
            allocated_amount=Decimal("250000.00"),
            is_active=True,
            sort_order=self.food_tmpl.sort_order,
        )
        drone_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit",
            description="Aerial crew",
            sort_order=500,
        )
        drone_a = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=drone_cd,
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=500,
        )

        # Non-zero saved allocation blocks soft delete.
        blocked_delete = self.client.delete(
            f"{depts_a_url}{food_a.id}/"
        )
        self.assertEqual(
            blocked_delete.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        food_a.refresh_from_db()
        self.assertTrue(food_a.is_active)
        self.assertEqual(
            food_a.allocated_amount,
            Decimal("250000.00"),
        )

        # Soft-deleting built-in Camera does not affect Movie B or template.
        del_cam = self.client.delete(
            f"{depts_a_url}{cam_a.id}/"
        )
        self.assertEqual(del_cam.status_code, status.HTTP_200_OK)
        self.assertFalse(del_cam.data["is_active"])

        cam_a.refresh_from_db()
        cam_b.refresh_from_db()
        self.camera_tmpl.refresh_from_db()

        self.assertFalse(cam_a.is_active)
        self.assertTrue(cam_b.is_active)
        self.assertTrue(self.camera_tmpl.is_active)

        # Soft-deleting custom allocation Drone Unit sets DepartmentBudget.is_active=False,
        # while the active ProductionCustomDepartment identity remains visible once in
        # overview as unallocated without auto-reactivating DB.
        del_drone = self.client.delete(
            f"{depts_a_url}{drone_a.id}/"
        )
        self.assertEqual(del_drone.status_code, status.HTTP_200_OK)
        self.assertFalse(del_drone.data["is_active"])

        overview_after_delete = self.client.get(overview_a_url)
        drone_overview_entries = [
            d
            for d in overview_after_delete.data["departments"]
            if d["custom_department_id"] == drone_cd.id
        ]
        self.assertEqual(len(drone_overview_entries), 1)
        self.assertIsNone(drone_overview_entries[0]["department_budget_id"])
        self.assertFalse(drone_overview_entries[0]["has_budget_allocation"])
        self.assertIsNone(drone_overview_entries[0]["allocated_amount"])
        drone_a.refresh_from_db()
        self.assertFalse(drone_a.is_active)

        # GET /departments/ returns ACTIVE, NOT_ADDED, and INACTIVE records without duplicates.
        listed = self.client.get(depts_a_url)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)

        listed_by_id = {
            item["id"]: item
            for item in listed.data
            if item["id"] is not None
        }
        self.assertEqual(listed_by_id[cam_a.id]["status"], "INACTIVE")
        self.assertFalse(listed_by_id[cam_a.id]["is_active"])
        self.assertEqual(listed_by_id[drone_a.id]["status"], "INACTIVE")
        self.assertFalse(listed_by_id[drone_a.id]["is_active"])
        self.assertEqual(listed_by_id[food_a.id]["status"], "ACTIVE")
        self.assertTrue(listed_by_id[food_a.id]["is_active"])

        # Inactive built-in Camera must appear once as INACTIVE, never also as NOT_ADDED.
        cam_entries = [
            item
            for item in listed.data
            if item["department_template_id"] == self.camera_tmpl.id
        ]
        self.assertEqual(len(cam_entries), 1)
        self.assertEqual(cam_entries[0]["status"], "INACTIVE")

        # Unselected built-in Lighting appears once as a virtual NOT_ADDED item.
        lighting_entries = [
            item
            for item in listed.data
            if item["department_template_id"] == self.lighting_tmpl.id
        ]
        self.assertEqual(len(lighting_entries), 1)
        self.assertIsNone(lighting_entries[0]["id"])
        self.assertEqual(lighting_entries[0]["status"], "NOT_ADDED")

        # Editing description on an inactive department is allowed.
        edit_inactive = self.client.patch(
            f"{depts_a_url}{drone_a.id}/",
            {"description": "Updated while inactive."},
            format="json",
        )
        self.assertEqual(
            edit_inactive.status_code,
            status.HTTP_200_OK,
        )
        self.assertFalse(edit_inactive.data["is_active"])
        self.assertEqual(
            edit_inactive.data["description"],
            "Updated while inactive.",
        )

        # Restore built-in and custom departments using their existing rows.
        restore_cam = self.client.post(
            f"{depts_a_url}{cam_a.id}/restore/"
        )
        self.assertEqual(
            restore_cam.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(restore_cam.data["id"], cam_a.id)
        self.assertTrue(restore_cam.data["is_active"])
        self.assertEqual(
            restore_cam.data["allocated_amount"],
            "0.00",
        )
        self.assertEqual(
            restore_cam.data["description"],
            "Movie A Camera override",
        )

        restore_drone = self.client.post(
            f"{depts_a_url}{drone_a.id}/restore/"
        )
        self.assertEqual(
            restore_drone.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(restore_drone.data["id"], drone_a.id)
        self.assertTrue(restore_drone.data["is_active"])
        self.assertEqual(
            restore_drone.data["allocated_amount"],
            "0.00",
        )
        self.assertEqual(
            restore_drone.data["description"],
            "Updated while inactive.",
        )

        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_a
            ).count(),
            3,
        )

        # Restoring an already-active department is rejected.
        already_active = self.client.post(
            f"{depts_a_url}{cam_a.id}/restore/"
        )
        self.assertEqual(
            already_active.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Legacy inactive record with non-zero allocation cannot be restored.
        legacy_nonzero = self._create_builtin_budget(
            self.movie_a,
            self.lighting_tmpl,
            allocated_amount=Decimal("50000.00"),
            is_active=False,
        )

        blocked_restore = self.client.post(
            f"{depts_a_url}{legacy_nonzero.id}/restore/"
        )
        self.assertEqual(
            blocked_restore.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn(
            "RESTORE_REQUIRES_ZERO_ALLOCATION",
            str(blocked_restore.data),
        )

        legacy_nonzero.refresh_from_db()
        self.assertFalse(legacy_nonzero.is_active)

        # Existing bulk PATCH continues working on restored and active departments.
        bulk_resp = self.client.patch(
            overview_a_url,
            {
                "departments": [
                    {
                        "id": cam_a.id,
                        "allocated_amount": "100000.00",
                    },
                    {
                        "id": drone_a.id,
                        "allocated_amount": "50000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(
            bulk_resp.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            bulk_resp.data["summary"]["total_allocated"],
            "400000.00",
        )

        # Movie B remains accessible and isolated.
        self.assertEqual(
            self.client.get(depts_b_url).status_code,
            status.HTTP_200_OK,
        )

    def test_manage_departments_permissions_cross_production_and_readonly_status(
        self,
    ):
        dept_a = self._create_builtin_budget(
            self.movie_a,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=True,
        )
        dept_b = self._create_builtin_budget(
            self.movie_b,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=True,
        )
        completed_dept = self._create_builtin_budget(
            self.movie_completed,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=True,
        )
        archived_dept = self._create_builtin_budget(
            self.movie_archived,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=False,
        )

        a_depts_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )

        # Cross-production access is rejected with 404.
        self.client.force_authenticate(user=self.owner)

        self.assertEqual(
            self.client.patch(
                f"{a_depts_url}{dept_b.id}/",
                {"description": "Wrong production"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.delete(
                f"{a_depts_url}{dept_b.id}/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(
                f"{a_depts_url}{dept_b.id}/restore/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Outsider organization gets 404 on list and manage actions.
        self.client.force_authenticate(user=self.outsider)

        self.assertEqual(
            self.client.get(a_depts_url).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.patch(
                f"{a_depts_url}{dept_a.id}/",
                {"description": "Outsider"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # ACCOUNTANT can read the list but cannot edit, delete, or restore.
        self.client.force_authenticate(user=self.accountant)

        self.assertEqual(
            self.client.get(a_depts_url).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                f"{a_depts_url}{dept_a.id}/",
                {"description": "Denied"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(
                f"{a_depts_url}{dept_a.id}/"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                f"{a_depts_url}{dept_a.id}/restore/"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Non-privileged MEMBER role has no budget access.
        member_user = User.objects.create_user(
            username="budget_member",
            email="budget_member@test.com",
            password="TestPassword123!",
        )
        OrganizationMembership.objects.create(
            user=member_user,
            organization=self.org,
            role="MEMBER",
        )

        self.client.force_authenticate(user=member_user)

        self.assertEqual(
            self.client.get(a_depts_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                f"{a_depts_url}{dept_a.id}/",
                {"description": "Denied"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # COMPLETED and ARCHIVED productions remain read-only for OWNER.
        self.client.force_authenticate(user=self.owner)

        completed_url = (
            f"/api/productions/{self.movie_completed.id}/budgets/departments/"
            f"{completed_dept.id}/"
        )
        archived_url = (
            f"/api/productions/{self.movie_archived.id}/budgets/departments/"
            f"{archived_dept.id}/"
        )

        self.assertEqual(
            self.client.patch(
                completed_url,
                {"description": "Denied"},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.delete(completed_url).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                f"{archived_url}restore/"
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # MANAGER can edit, delete, and restore on an active production.
        self.client.force_authenticate(user=self.manager)

        self.assertEqual(
            self.client.patch(
                f"{a_depts_url}{dept_a.id}/",
                {"description": "Manager update"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(
                f"{a_depts_url}{dept_a.id}/"
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(
                f"{a_depts_url}{dept_a.id}/restore/"
            ).status_code,
            status.HTTP_200_OK,
        )

    def test_manage_departments_combined_listing_order_virtual_not_added_and_inactive_overview(
        self,
    ):
        self.client.force_authenticate(user=self.owner)
        depts_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        overview_a_url = f"/api/productions/{self.movie_a.id}/budgets/"

        active_template_count = DepartmentTemplate.objects.filter(
            is_active=True
        ).count()

        # Brand-new production returns all active built-in templates as virtual
        # NOT_ADDED entries without creating any DepartmentBudget database rows.
        empty_list = self.client.get(depts_a_url)
        self.assertEqual(empty_list.status_code, status.HTTP_200_OK)
        self.assertEqual(len(empty_list.data), active_template_count)
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.movie_a).count(),
            0,
        )

        first_virtual = empty_list.data[0]
        self.assertIsNone(first_virtual["id"])
        self.assertEqual(first_virtual["production_id"], self.movie_a.id)
        self.assertIsNotNone(first_virtual["department_template_id"])
        self.assertFalse(first_virtual["is_custom"])
        self.assertFalse(first_virtual["has_budget_allocation"])
        self.assertIsNone(first_virtual["allocated_amount"])
        self.assertFalse(first_virtual["is_active"])
        self.assertEqual(first_virtual["status"], "NOT_ADDED")
        self.assertIsNone(first_virtual["created_at"])
        self.assertIsNone(first_virtual["updated_at"])

        # Add mixed ACTIVE and INACTIVE built-in + custom records.
        self._create_builtin_budget(
            self.movie_a,
            self.camera_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=self.camera_tmpl.sort_order,
        )
        aerial_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Aerial Rig",
            description="Custom rig",
            sort_order=500,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=aerial_cd,
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=500,
        )
        inactive_lighting = self._create_builtin_budget(
            self.movie_a,
            self.lighting_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=False,
            sort_order=self.lighting_tmpl.sort_order,
        )
        stunt_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Stunt Rig",
            is_active=False,
            sort_order=510,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=stunt_cd,
            allocated_amount=Decimal("0.00"),
            is_active=False,
            sort_order=510,
        )

        combined = self.client.get(depts_a_url)
        self.assertEqual(combined.status_code, status.HTTP_200_OK)
        self.assertEqual(len(combined.data), active_template_count + 2)

        statuses = [item["status"] for item in combined.data]
        active_indices = [
            i for i, st in enumerate(statuses) if st == "ACTIVE"
        ]
        not_added_indices = [
            i for i, st in enumerate(statuses) if st == "NOT_ADDED"
        ]
        inactive_indices = [
            i for i, st in enumerate(statuses) if st == "INACTIVE"
        ]

        self.assertEqual(len(active_indices), 2)
        self.assertEqual(len(not_added_indices), active_template_count - 2)
        self.assertEqual(len(inactive_indices), 2)
        self.assertLess(max(active_indices), min(not_added_indices))
        self.assertLess(max(not_added_indices), min(inactive_indices))

        for group in (active_indices, not_added_indices, inactive_indices):
            group_keys = [
                (combined.data[i]["sort_order"], combined.data[i]["name"].lower())
                for i in group
            ]
            self.assertEqual(group_keys, sorted(group_keys))

        # Inactive built-in Lighting appears once as INACTIVE in Manage Departments,
        # never as NOT_ADDED. Its active DepartmentTemplate identity remains visible
        # once in dashboard Overview as unallocated without auto-reactivating DB.
        lighting_rows = [
            item
            for item in combined.data
            if item["department_template_id"] == self.lighting_tmpl.id
        ]
        self.assertEqual(len(lighting_rows), 1)
        self.assertEqual(lighting_rows[0]["status"], "INACTIVE")

        overview_before = self.client.get(overview_a_url)
        self.assertEqual(overview_before.status_code, status.HTTP_200_OK)
        overview_lighting_before = [
            d
            for d in overview_before.data["departments"]
            if d["department_template_id"] == self.lighting_tmpl.id
        ]
        self.assertEqual(len(overview_lighting_before), 1)
        self.assertIsNone(overview_lighting_before[0]["department_budget_id"])
        self.assertFalse(overview_lighting_before[0]["has_budget_allocation"])
        self.assertIsNone(overview_lighting_before[0]["allocated_amount"])
        self.assertTrue(overview_lighting_before[0]["is_active"])
        self.assertTrue(overview_lighting_before[0]["is_department_active"])
        inactive_lighting.refresh_from_db()
        self.assertFalse(inactive_lighting.is_active)

        # Restoring Lighting re-enables its allocation row in both overview and dropdown without duplication.
        restore_resp = self.client.post(
            f"{depts_a_url}{inactive_lighting.id}/restore/"
        )
        self.assertEqual(restore_resp.status_code, status.HTTP_200_OK)

        overview_after = self.client.get(overview_a_url)
        overview_lighting_after = [
            d
            for d in overview_after.data["departments"]
            if d["department_template_id"] == self.lighting_tmpl.id
        ]
        self.assertEqual(len(overview_lighting_after), 1)
        self.assertEqual(
            overview_lighting_after[0]["department_budget_id"],
            inactive_lighting.id,
        )

        combined_after = self.client.get(depts_a_url)
        self.assertEqual(len(combined_after.data), active_template_count + 2)

    def test_manage_departments_add_not_added_builtin_and_edit_description(self):
        self.client.force_authenticate(user=self.owner)
        depts_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        depts_b_url = (
            f"/api/productions/{self.movie_b.id}/budgets/departments/"
        )
        original_tmpl_desc = self.lighting_tmpl.description

        # Selecting a NOT_ADDED built-in returns identity with zero DB writes;
        # allocation happens later only when explicitly saved via PATCH.
        selected = self.client.post(
            depts_a_url,
            {"department_template_id": self.lighting_tmpl.id},
            format="json",
        )
        self.assertEqual(selected.status_code, status.HTTP_200_OK)
        self.assertIsNone(selected.data["department_budget_id"])
        self.assertFalse(selected.data["has_budget_allocation"])
        self.assertIsNone(selected.data["allocated_amount"])
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
                custom_department__department_template=self.lighting_tmpl,
            ).count(),
            0,
        )

        # Positive explicit allocation creates the DepartmentBudget row, then description override applies to Movie A only.
        self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {
                        "department_template_id": self.lighting_tmpl.id,
                        "allocated_amount": "150000.00",
                    }
                ]
            },
            format="json",
        )
        lighting_budget = DepartmentBudget.objects.get(
            production=self.movie_a,
            custom_department__department_template=self.lighting_tmpl,
        )

        patched = self.client.patch(
            f"{depts_a_url}{lighting_budget.id}/",
            {"description": "Movie A Arri SkyPanel setup"},
            format="json",
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)
        self.assertEqual(
            patched.data["description"],
            "Movie A Arri SkyPanel setup",
        )

        # Global template and Movie B's NOT_ADDED virtual item remain unchanged.
        self.lighting_tmpl.refresh_from_db()
        self.assertEqual(self.lighting_tmpl.description, original_tmpl_desc)

        list_a = self.client.get(depts_a_url)
        a_light = next(
            item
            for item in list_a.data
            if item["department_template_id"] == self.lighting_tmpl.id
        )
        self.assertEqual(a_light["status"], "ACTIVE")
        self.assertEqual(a_light["description"], "Movie A Arri SkyPanel setup")

        list_b = self.client.get(depts_b_url)
        b_light = next(
            item
            for item in list_b.data
            if item["department_template_id"] == self.lighting_tmpl.id
        )
        self.assertEqual(b_light["status"], "NOT_ADDED")
        self.assertEqual(b_light["description"], original_tmpl_desc)

    def test_custom_department_duplicate_prevention_all_paths_and_db_constraint(
        self,
    ):
        self.client.force_authenticate(user=self.owner)
        depts_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        depts_b_url = (
            f"/api/productions/{self.movie_b.id}/budgets/departments/"
        )
        overview_a_url = f"/api/productions/{self.movie_a.id}/budgets/"

        # Existing active custom, inactive custom, and inactive built-in records.
        drone_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit",
            is_active=True,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=drone_cd,
            allocated_amount=Decimal("0.00"),
            is_active=True,
        )
        stunt_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Stunt Crew",
            is_active=False,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=stunt_cd,
            allocated_amount=Decimal("0.00"),
            is_active=False,
        )
        inactive_food = self._create_builtin_budget(
            self.movie_a,
            self.food_tmpl,
            allocated_amount=Decimal("0.00"),
            is_active=False,
            sort_order=self.food_tmpl.sort_order,
        )
        # Legacy inactive built-in with non-zero allocation.
        legacy_lighting = self._create_builtin_budget(
            self.movie_a,
            self.lighting_tmpl,
            allocated_amount=Decimal("50000.00"),
            is_active=False,
            sort_order=self.lighting_tmpl.sort_order,
        )

        # Reject custom duplicates against built-ins, active custom, and inactive records.
        for duplicate_name in (
            "camera",
            "  CAMERA  ",
            "lighting",
            "  drone unit  ",
            "  STUNT CREW  ",
            "  food  ",
        ):
            resp = self.client.post(
                f"/api/productions/{self.movie_a.id}/budgets/custom-departments/",
                {"name": duplicate_name},
                format="json",
            )
            self.assertEqual(
                resp.status_code,
                status.HTTP_400_BAD_REQUEST,
                f"Expected rejection for {duplicate_name!r}",
            )
            self.assertIn("DUPLICATE_DEPARTMENT_NAME", str(resp.data))

        # Different production may create the same custom department name independently.
        other_prod_resp = self.client.post(
            f"/api/productions/{self.movie_b.id}/budgets/custom-departments/",
            {"name": "Drone Unit"},
            format="json",
        )
        self.assertEqual(other_prod_resp.status_code, status.HTTP_201_CREATED)

        # Database UniqueConstraint enforces unconditional LOWER(TRIM(name)) uniqueness on custom depts & budgets.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.create(
                    production=self.movie_a,
                    name="  drone unit  ",
                    code="DRONE_UNIT_DUPE_CODE",
                )

        # Concurrent DB violation inside _save_with_code_retry returns clean 400 error.
        with patch(
            "budgets.services._department_exists_in_production",
            return_value=False,
        ):
            concurrent_resp = self.client.post(
                f"/api/productions/{self.movie_a.id}/budgets/custom-departments/",
                {"name": "  drone unit  "},
                format="json",
            )
        self.assertEqual(
            concurrent_resp.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("DUPLICATE_DEPARTMENT_NAME", str(concurrent_resp.data))

        # Restoring an inactive custom record whose name conflicts with a global
        # template is rejected, while restoring an inactive built-in allocation succeeds.
        conflicting_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Sound",
            code="CUSTOM_SOUND_CONFLICT",
            is_active=False,
        )
        conflicting_custom = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=conflicting_cd,
            allocated_amount=Decimal("0.00"),
            is_active=False,
        )
        sound_restore = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/{conflicting_cd.id}/restore/"
        )
        self.assertEqual(sound_restore.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("DUPLICATE_DEPARTMENT_NAME", str(sound_restore.data))

        # POST selection never silently reactivates; legacy non-zero inactive built-in
        # is rejected by PATCH and explicit restore.
        patch_legacy = self.client.patch(
            overview_a_url,
            {
                "departments": [
                    {
                        "department_template_id": self.lighting_tmpl.id,
                        "allocated_amount": "1000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(patch_legacy.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("RESTORE_REQUIRES_ZERO_ALLOCATION", str(patch_legacy.data))

        # Restore endpoint must also reject the non-zero inactive record.
        restore_legacy = self.client.post(
            f"{depts_a_url}{legacy_lighting.id}/restore/"
        )
        self.assertEqual(
            restore_legacy.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn(
            "RESTORE_REQUIRES_ZERO_ALLOCATION",
            str(restore_legacy.data),
        )

        legacy_lighting.refresh_from_db()
        self.assertFalse(legacy_lighting.is_active)
        self.assertEqual(legacy_lighting.allocated_amount, Decimal("50000.00"))

        # Inactive built-in with ₹0.00 saved allocation CAN be reactivated via explicit /restore/.
        food_restore = self.client.post(
            f"{depts_a_url}{inactive_food.id}/restore/"
        )
        self.assertEqual(food_restore.status_code, status.HTTP_200_OK)
        self.assertEqual(food_restore.data["id"], inactive_food.id)
        self.assertTrue(food_restore.data["is_active"])


class CustomDepartmentStage1APITests(BudgetModuleAPITestBase):
    def test_custom_department_create_select_allocate_deactivate_restore_and_permissions(
        self,
    ):
        member_user = User.objects.create_user(
            username="budget_member",
            email="budget_member@test.com",
            password="TestPassword123!",
        )
        OrganizationMembership.objects.create(
            user=member_user,
            organization=self.org,
            role="MEMBER",
        )

        custom_url = (
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/"
        )
        depts_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"

        # ACCOUNTANT (read-only) and MEMBER (no access) cannot create/modify custom depts.
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.post(
                custom_url, {"name": "Software"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(custom_url).status_code,
            status.HTTP_200_OK,
        )

        self.client.force_authenticate(user=member_user)
        self.assertEqual(
            self.client.get(custom_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                custom_url, {"name": "Software"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # OWNER creates "Software" custom department (name-only) -> NO DepartmentBudget row created.
        self.client.force_authenticate(user=self.owner)
        created = self.client.post(
            custom_url,
            {"name": "Software"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["description"], "")
        cd_id = created.data["custom_department_id"]
        self.assertEqual(created.data["department_key"], f"CD:{cd_id}")
        self.assertEqual(created.data["source_type"], "CUSTOM")
        self.assertIsNone(created.data["department_template_id"])
        self.assertIsNone(created.data["department_budget_id"])
        self.assertFalse(created.data["has_budget_allocation"])
        self.assertIsNone(created.data["allocated_amount"])
        self.assertTrue(created.data["is_active"])
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.movie_a).count(),
            0,
        )

        # Available in GET /budgets/departments/ & /budgets/, and selectable without DepartmentBudget creation.
        listed = self.client.get(depts_url)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        sw_item = next(
            d for d in listed.data if d["custom_department_id"] == cd_id
        )
        self.assertEqual(sw_item["status"], "ACTIVE")
        self.assertIsNone(sw_item["department_budget_id"])
        self.assertFalse(sw_item["has_budget_allocation"])

        selected = self.client.post(
            depts_url,
            {"custom_department_id": cd_id},
            format="json",
        )
        self.assertEqual(selected.status_code, status.HTTP_200_OK)
        self.assertIsNone(selected.data["department_budget_id"])
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.movie_a).count(),
            0,
        )

        # Explicit positive allocation creates ONE DepartmentBudget row.
        alloc = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "custom_department_id": cd_id,
                        "allocated_amount": "50000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(alloc.status_code, status.HTTP_200_OK)
        self.assertEqual(alloc.data["summary"]["total_allocated"], "50000.00")
        db_row = DepartmentBudget.objects.get(
            production=self.movie_a, custom_department_id=cd_id
        )
        self.assertEqual(
            ProductionCustomDepartment.objects.filter(
                production=self.movie_a
            ).count(),
            1,
        )

        # Updating custom dept metadata via PATCH keeps allocated_amount intact.
        meta_upd = self.client.patch(
            f"{custom_url}{cd_id}/",
            {"description": "Updated software licenses"},
            format="json",
        )
        self.assertEqual(meta_upd.status_code, status.HTTP_200_OK)
        self.assertEqual(meta_upd.data["allocated_amount"], "50000.00")
        db_row.refresh_from_db()
        self.assertEqual(db_row.allocated_amount, Decimal("50000.00"))

        # Non-zero saved allocation blocks deactivating custom identity (safeguard).
        blocked_deact = self.client.delete(f"{custom_url}{cd_id}/")
        self.assertEqual(blocked_deact.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("NON_ZERO_ALLOCATION", str(blocked_deact.data))
        db_row.refresh_from_db()
        self.assertEqual(db_row.allocated_amount, Decimal("50000.00"))
        self.assertTrue(
            ProductionCustomDepartment.objects.get(pk=cd_id).is_active
        )

        # Unallocated custom department can always be deactivated directly.
        temp_cd_resp = self.client.post(
            custom_url,
            {"name": "Temp Rig"},
            format="json",
        )
        self.assertEqual(temp_cd_resp.status_code, status.HTTP_201_CREATED)
        temp_cd_id = temp_cd_resp.data["custom_department_id"]
        temp_deact = self.client.delete(f"{custom_url}{temp_cd_id}/")
        self.assertEqual(temp_deact.status_code, status.HTTP_200_OK)
        self.assertFalse(temp_deact.data["is_active"])

        # Saving allocation to ₹0 allows deactivation while preserving DepartmentBudget record.
        zero_alloc = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "custom_department_id": cd_id,
                        "allocated_amount": "0.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(zero_alloc.status_code, status.HTTP_200_OK)

        # Deactivating custom dept at ₹0 succeeds, rejects selection/allocation edits, preserves DB row.
        deact = self.client.delete(f"{custom_url}{cd_id}/")
        self.assertEqual(deact.status_code, status.HTTP_200_OK)
        self.assertFalse(deact.data["is_active"])

        self.assertEqual(
            self.client.post(
                depts_url,
                {"custom_department_id": cd_id},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.patch(
                overview_url,
                {
                    "departments": [
                        {
                            "custom_department_id": cd_id,
                            "allocated_amount": "60000.00",
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Cross-production restore & ACCOUNTANT restore denied.
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.post(f"{custom_url}{cd_id}/restore/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=self.owner)
        self.assertEqual(
            self.client.post(
                f"/api/productions/{self.movie_b.id}/budgets/custom-departments/{cd_id}/restore/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # MANAGER explicitly restores Software -> ₹0.00 preserved and edits work again.
        self.client.force_authenticate(user=self.manager)
        restored = self.client.post(f"{custom_url}{cd_id}/restore/")
        self.assertEqual(restored.status_code, status.HTTP_200_OK)
        self.assertTrue(restored.data["is_active"])
        self.assertEqual(restored.data["allocated_amount"], "0.00")

        updated_alloc = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "custom_department_id": cd_id,
                        "allocated_amount": "75000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(updated_alloc.status_code, status.HTTP_200_OK)
        self.assertEqual(
            updated_alloc.data["summary"]["total_allocated"], "75000.00"
        )

    def test_overview_keeps_active_identities_when_budget_allocation_is_inactive(
        self,
    ):
        self.client.force_authenticate(user=self.owner)
        overview_url = (
            f"/api/productions/{self.movie_a.id}/budgets/"
        )

        # 1. Active custom identity with inactive historical allocation (₹50,000)
        software_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Software",
            code="SOFTWARE",
            is_active=True,
            sort_order=600,
        )
        software_inactive_budget = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=software_cd,
            allocated_amount=Decimal("50000.00"),
            is_active=False,
            sort_order=600,
        )

        # 2. Active built-in identity with inactive historical allocation (₹20,000)
        lighting_inactive_budget = self._create_builtin_budget(
            self.movie_a,
            self.lighting_tmpl,
            allocated_amount=Decimal("20000.00"),
            is_active=False,
            sort_order=self.lighting_tmpl.sort_order,
        )

        # 3. Active custom identity with no DepartmentBudget row
        drone_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Team",
            code="DRONE_TEAM",
            is_active=True,
            sort_order=610,
        )

        # 4. Active custom identity with active DepartmentBudget row (₹30,000)
        vfx_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="VFX Unit",
            code="VFX_UNIT",
            is_active=True,
            sort_order=620,
        )
        vfx_active_budget = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=vfx_cd,
            allocated_amount=Decimal("30000.00"),
            is_active=True,
            sort_order=620,
        )

        # 5. Inactive custom identity with inactive DepartmentBudget row (must stay excluded)
        retired_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Retired Rig",
            code="RETIRED_RIG",
            is_active=False,
            sort_order=630,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=retired_cd,
            allocated_amount=Decimal("10000.00"),
            is_active=False,
            sort_order=630,
        )

        resp = self.client.get(overview_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # Only the active DepartmentBudget row contributes to total_allocated and department_count.
        self.assertEqual(resp.data["summary"]["total_allocated"], "30000.00")
        self.assertEqual(resp.data["summary"]["department_count"], 1)

        by_key = {}
        for item in resp.data["departments"]:
            by_key.setdefault(item["department_key"], []).append(item)

        # Software appears exactly once as an active, currently unallocated custom identity.
        self.assertEqual(len(by_key[f"CD:{software_cd.id}"]), 1)
        sw = by_key[f"CD:{software_cd.id}"][0]
        self.assertIsNone(sw["department_budget_id"])
        self.assertFalse(sw["has_budget_allocation"])
        self.assertIsNone(sw["allocated_amount"])
        self.assertTrue(sw["is_active"])
        self.assertTrue(sw["is_department_active"])

        # Built-in Lighting appears exactly once as an active, currently unallocated built-in identity.
        self.assertEqual(len(by_key[f"DT:{self.lighting_tmpl.id}"]), 1)
        lt = by_key[f"DT:{self.lighting_tmpl.id}"][0]
        self.assertIsNone(lt["department_budget_id"])
        self.assertFalse(lt["has_budget_allocation"])
        self.assertIsNone(lt["allocated_amount"])
        self.assertTrue(lt["is_active"])
        self.assertTrue(lt["is_department_active"])

        # Active unallocated custom identity Drone Team appears once.
        self.assertEqual(len(by_key[f"CD:{drone_cd.id}"]), 1)
        self.assertIsNone(by_key[f"CD:{drone_cd.id}"][0]["department_budget_id"])

        # Active allocated custom identity VFX Unit appears once with its active allocation.
        self.assertEqual(len(by_key[f"CD:{vfx_cd.id}"]), 1)
        vfx = by_key[f"CD:{vfx_cd.id}"][0]
        self.assertEqual(vfx["department_budget_id"], vfx_active_budget.id)
        self.assertTrue(vfx["has_budget_allocation"])
        self.assertEqual(vfx["allocated_amount"], "30000.00")

        # Inactive custom identity Retired Rig is excluded from Overview.
        self.assertNotIn(f"CD:{retired_cd.id}", by_key)

        # Historical inactive DepartmentBudget rows remain untouched in DB.
        software_inactive_budget.refresh_from_db()
        lighting_inactive_budget.refresh_from_db()
        self.assertFalse(software_inactive_budget.is_active)
        self.assertEqual(
            software_inactive_budget.allocated_amount, Decimal("50000.00")
        )
        self.assertFalse(lighting_inactive_budget.is_active)
        self.assertEqual(
            lighting_inactive_budget.allocated_amount, Decimal("20000.00")
        )

        # Search and allocation filters stay consistent.
        sw_search = self.client.get(f"{overview_url}?search=Software")
        self.assertEqual(sw_search.status_code, status.HTTP_200_OK)
        self.assertEqual(len(sw_search.data["departments"]), 1)
        self.assertEqual(
            sw_search.data["departments"][0]["custom_department_id"],
            software_cd.id,
        )

        only_allocated = self.client.get(
            f"{overview_url}?allocation_filter=allocated"
        )
        self.assertEqual(only_allocated.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [d["department_key"] for d in only_allocated.data["departments"]],
            [f"CD:{vfx_cd.id}"],
        )

        only_unallocated = self.client.get(
            f"{overview_url}?allocation_filter=not_allocated"
        )
        self.assertEqual(only_unallocated.status_code, status.HTTP_200_OK)
        unalloc_keys = {
            d["department_key"] for d in only_unallocated.data["departments"]
        }
        self.assertIn(f"CD:{software_cd.id}", unalloc_keys)
        self.assertIn(f"DT:{self.lighting_tmpl.id}", unalloc_keys)
        self.assertIn(f"CD:{drone_cd.id}", unalloc_keys)
        self.assertNotIn(f"CD:{vfx_cd.id}", unalloc_keys)
        self.assertNotIn(f"CD:{retired_cd.id}", unalloc_keys)

        # Deactivating a custom department that has an active ₹0.00 DepartmentBudget
        # excludes it from summary.department_count while preserving historical
        # allocation totals for any remaining active DepartmentBudget records.
        zero_custom_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Zero Active Custom",
            is_active=True,
            sort_order=640,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=zero_custom_cd,
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=640,
        )
        before_deact = self.client.get(overview_url)
        self.assertEqual(before_deact.status_code, status.HTTP_200_OK)
        self.assertEqual(before_deact.data["summary"]["department_count"], 2)
        self.assertEqual(
            before_deact.data["summary"]["total_allocated"], "30000.00"
        )

        deact_resp = self.client.delete(
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/{zero_custom_cd.id}/"
        )
        self.assertEqual(deact_resp.status_code, status.HTTP_200_OK)

        after_deact = self.client.get(overview_url)
        self.assertEqual(after_deact.status_code, status.HTTP_200_OK)
        self.assertEqual(after_deact.data["summary"]["department_count"], 1)
        self.assertEqual(
            after_deact.data["summary"]["total_allocated"], "30000.00"
        )

        # Even if an inactive custom identity carries a legacy active non-zero
        # allocation, total_allocated preserves that amount while department_count
        # counts only active department identities.
        ProductionCustomDepartment.objects.filter(pk=vfx_cd.id).update(
            is_active=False
        )
        hist_check = self.client.get(overview_url)
        self.assertEqual(hist_check.status_code, status.HTTP_200_OK)
        self.assertEqual(hist_check.data["summary"]["department_count"], 0)
        self.assertEqual(
            hist_check.data["summary"]["total_allocated"], "30000.00"
        )

        # Production-level built-in identity is_active=False also matches consistently across Budget overview & serializer.
        camera_builtin_pcd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            department_template=self.camera_tmpl,
            is_active=True,
            sort_order=self.camera_tmpl.sort_order,
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=camera_builtin_pcd,
            allocated_amount=Decimal("25000.00"),
            is_active=True,
            sort_order=self.camera_tmpl.sort_order,
        )
        builtin_active_check = self.client.get(overview_url)
        self.assertEqual(
            builtin_active_check.data["summary"]["department_count"], 1
        )
        ProductionCustomDepartment.objects.filter(
            pk=camera_builtin_pcd.id
        ).update(is_active=False)
        builtin_inactive_check = self.client.get(overview_url)
        self.assertEqual(
            builtin_inactive_check.data["summary"]["department_count"], 0
        )
        self.assertEqual(
            builtin_inactive_check.data["summary"]["total_allocated"],
            "55000.00",
        )
        cam_entry = next(
            d
            for d in builtin_inactive_check.data["departments"]
            if d["department_key"] == f"DT:{self.camera_tmpl.id}"
        )
        self.assertFalse(cam_entry["is_department_active"])

    def test_builtin_description_independent_of_allocation_and_schedule_compat(
        self,
    ):
        from schedules.services import list_available_schedule_departments

        self.client.force_authenticate(user=self.owner)
        overview_a_url = f"/api/productions/{self.movie_a.id}/budgets/"
        depts_a_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"
        custom_a_url = (
            f"/api/productions/{self.movie_a.id}/budgets/custom-departments/"
        )
        builtin_desc_url = (
            f"/api/productions/{self.movie_a.id}/budgets/"
            f"builtin-departments/{self.lighting_tmpl.id}/"
        )
        original_tmpl_desc = self.lighting_tmpl.description

        # 1. Built-in without allocation -> update description creates override ONLY, zero DepartmentBudget rows.
        unalloc_resp = self.client.patch(
            builtin_desc_url,
            {"description": "  Pre-allocation custom lighting notes.  "},
            format="json",
        )
        self.assertEqual(unalloc_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            unalloc_resp.data["description"],
            "Pre-allocation custom lighting notes.",
        )
        self.assertIsNone(unalloc_resp.data["department_budget_id"])
        self.assertFalse(unalloc_resp.data["has_budget_allocation"])
        self.assertIsNone(unalloc_resp.data["allocated_amount"])
        self.assertFalse(unalloc_resp.data["is_allocation_active"])
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.movie_a).count(),
            0,
        )
        self.lighting_tmpl.refresh_from_db()
        self.assertEqual(self.lighting_tmpl.description, original_tmpl_desc)

        # Visible in Overview & Manage Departments for Movie A, isolated from Movie B.
        overview_a = self.client.get(overview_a_url)
        lighting_a = next(
            d
            for d in overview_a.data["departments"]
            if d["department_template_id"] == self.lighting_tmpl.id
        )
        self.assertEqual(
            lighting_a["description"],
            "Pre-allocation custom lighting notes.",
        )
        self.assertIsNone(lighting_a["department_budget_id"])

        overview_b = self.client.get(
            f"/api/productions/{self.movie_b.id}/budgets/"
        )
        lighting_b = next(
            d
            for d in overview_b.data["departments"]
            if d["department_template_id"] == self.lighting_tmpl.id
        )
        self.assertEqual(lighting_b["description"], original_tmpl_desc)

        # 2. Clear built-in description (unallocated) -> keeps identity with description=""
        #    and falls back to global default without creating DepartmentBudget.
        unalloc_identity = ProductionCustomDepartment.objects.get(
            production=self.movie_a,
            department_template=self.lighting_tmpl,
        )
        cleared_resp = self.client.patch(
            builtin_desc_url,
            {"description": "   "},
            format="json",
        )
        self.assertEqual(cleared_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(cleared_resp.data["description"], original_tmpl_desc)
        self.assertIsNone(cleared_resp.data["department_budget_id"])
        self.assertFalse(cleared_resp.data["has_budget_allocation"])
        self.assertTrue(cleared_resp.data["is_department_active"])
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.movie_a).count(),
            0,
        )
        unalloc_identity.refresh_from_db()
        self.assertEqual(unalloc_identity.description, "")
        self.assertTrue(unalloc_identity.is_active)

        # 3. Built-in description works when allocated, selected in Schedule, and when cleared afterward.
        self.client.patch(
            builtin_desc_url,
            {"description": "Persisted across allocation"},
            format="json",
        )
        alloc_resp = self.client.patch(
            overview_a_url,
            {
                "departments": [
                    {
                        "department_template_id": self.lighting_tmpl.id,
                        "allocated_amount": "120000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(alloc_resp.status_code, status.HTTP_200_OK)
        lighting_db = DepartmentBudget.objects.get(
            production=self.movie_a,
            custom_department__department_template=self.lighting_tmpl,
        )
        self.assertEqual(lighting_db.custom_department_id, unalloc_identity.id)

        # Link the built-in department inside Schedule (Day 1) before clearing description.
        from schedules.models import Schedule, ScheduleDayDepartment, ShootingDay

        sched = Schedule.objects.create(
            production=self.movie_a,
            schedule_number=1,
            name="Description Fallback Schedule",
        )
        day1 = ShootingDay.objects.create(schedule=sched, day_number=1)
        sched_day_dept = ScheduleDayDepartment.objects.create(
            shooting_day=day1,
            production_department=lighting_db.custom_department,
            name=self.lighting_tmpl.name,
            code=self.lighting_tmpl.code,
            sort_order=self.lighting_tmpl.sort_order,
        )

        # Clear allocated built-in description while referenced in Schedule -> identity, allocation,
        # status, and Schedule reference remain valid, while effective description falls back to global default.
        cleared_alloc_resp = self.client.patch(
            builtin_desc_url,
            {"description": ""},
            format="json",
        )
        self.assertEqual(cleared_alloc_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(cleared_alloc_resp.data["description"], original_tmpl_desc)
        self.assertEqual(cleared_alloc_resp.data["department_budget_id"], lighting_db.id)
        self.assertEqual(cleared_alloc_resp.data["allocated_amount"], "120000.00")
        self.assertTrue(cleared_alloc_resp.data["is_department_active"])
        self.assertTrue(cleared_alloc_resp.data["is_allocation_active"])

        unalloc_identity.refresh_from_db()
        lighting_db.refresh_from_db()
        sched_day_dept.refresh_from_db()
        self.assertEqual(unalloc_identity.description, "")
        self.assertTrue(unalloc_identity.is_active)
        self.assertEqual(lighting_db.allocated_amount, Decimal("120000.00"))
        self.assertTrue(lighting_db.is_active)
        self.assertEqual(
            sched_day_dept.production_department_id,
            lighting_db.custom_department_id,
        )

        sched_after_clear = list_available_schedule_departments(
            self.movie_a.id, self.org
        )
        self.assertEqual(
            next(
                d["description"]
                for d in sched_after_clear
                if d["department_template_id"] == self.lighting_tmpl.id
            ),
            original_tmpl_desc,
        )

        # Re-set override before continuing allocated + Schedule override checks.
        self.client.patch(
            builtin_desc_url,
            {"description": "Persisted across allocation"},
            format="json",
        )

        # Schedule service resolves the production-specific built-in override without N+1 queries.
        extra_tmpl = DepartmentTemplate.objects.get(code="FOOD")
        self._create_builtin_budget(
            self.movie_a,
            extra_tmpl,
            description="Food truck catering override",
            allocated_amount=Decimal("25000.00"),
            sort_order=extra_tmpl.sort_order,
        )
        with self.assertNumQueries(2):
            sched_depts = list_available_schedule_departments(
                self.movie_a.id, self.org
            )
        sched_lighting = next(
            d
            for d in sched_depts
            if d["department_template_id"] == self.lighting_tmpl.id
        )
        self.assertEqual(
            sched_lighting["description"],
            "Persisted across allocation",
        )
        sched_food = next(
            d
            for d in sched_depts
            if d["department_template_id"] == extra_tmpl.id
        )
        self.assertEqual(
            sched_food["description"],
            "Food truck catering override",
        )

        # Update description after allocation -> allocation & status stay unchanged.
        alloc_desc_resp = self.client.patch(
            builtin_desc_url,
            {"description": "Allocated SkyPanel override"},
            format="json",
        )
        self.assertEqual(alloc_desc_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            alloc_desc_resp.data["allocated_amount"],
            "120000.00",
        )
        self.assertTrue(alloc_desc_resp.data["is_allocation_active"])

        # Inactive allocation still allows description editing without changing status/amount.
        DepartmentBudget.objects.filter(pk=lighting_db.pk).update(
            is_active=False
        )
        inact_alloc_desc = self.client.patch(
            builtin_desc_url,
            {"description": "Updated while allocation inactive"},
            format="json",
        )
        self.assertEqual(inact_alloc_desc.status_code, status.HTTP_200_OK)
        self.assertFalse(inact_alloc_desc.data["is_allocation_active"])
        self.assertEqual(inact_alloc_desc.data["allocated_amount"], "120000.00")

        # Globally inactive built-in template with an existing override remains listed and editable in Manage Departments.
        sound_tmpl = DepartmentTemplate.objects.get(code="SOUND")
        ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            department_template=sound_tmpl,
            description="Initial sound override",
        )
        DepartmentTemplate.objects.filter(pk=sound_tmpl.pk).update(
            is_active=False
        )
        try:
            manage_list = self.client.get(depts_a_url)
            self.assertEqual(manage_list.status_code, status.HTTP_200_OK)
            sound_item = next(
                (
                    d
                    for d in manage_list.data
                    if d["department_template_id"] == sound_tmpl.id
                ),
                None,
            )
            self.assertIsNotNone(sound_item)
            self.assertEqual(sound_item["status"], "INACTIVE")
            self.assertIsNone(sound_item["department_budget_id"])

            sound_edit = self.client.patch(
                f"/api/productions/{self.movie_a.id}/budgets/"
                f"builtin-departments/{sound_tmpl.id}/",
                {"description": "Updated inactive global built-in"},
                format="json",
            )
            self.assertEqual(sound_edit.status_code, status.HTTP_200_OK)
            self.assertEqual(
                sound_edit.data["description"],
                "Updated inactive global built-in",
            )
            self.assertIsNone(sound_edit.data["department_budget_id"])
        finally:
            DepartmentTemplate.objects.filter(pk=sound_tmpl.pk).update(
                is_active=True
            )

        # 4. Custom department created with name only -> empty description, editable regardless of allocation/status.
        custom_created = self.client.post(
            custom_a_url,
            {"name": "Motion Control"},
            format="json",
        )
        self.assertEqual(custom_created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(custom_created.data["description"], "")
        self.assertIsNone(custom_created.data["department_budget_id"])
        mc_id = custom_created.data["custom_department_id"]

        # Edit unallocated custom, then allocate, then edit allocated, then deactivate & edit inactive.
        mc_unalloc_edit = self.client.patch(
            f"{custom_a_url}{mc_id}/",
            {"description": "Milo rig unallocated"},
            format="json",
        )
        self.assertEqual(mc_unalloc_edit.status_code, status.HTTP_200_OK)
        self.assertIsNone(mc_unalloc_edit.data["department_budget_id"])

        self.client.patch(
            overview_a_url,
            {
                "departments": [
                    {
                        "custom_department_id": mc_id,
                        "allocated_amount": "0.00",
                    }
                ]
            },
            format="json",
        )
        # Positive alloc creates row -> update to positive then edit description -> zero & deactivate -> edit inactive.
        self.client.patch(
            overview_a_url,
            {
                "departments": [
                    {
                        "custom_department_id": mc_id,
                        "allocated_amount": "45000.00",
                    }
                ]
            },
            format="json",
        )
        mc_alloc_edit = self.client.patch(
            f"{custom_a_url}{mc_id}/",
            {"description": "Milo rig allocated"},
            format="json",
        )
        self.assertEqual(mc_alloc_edit.status_code, status.HTTP_200_OK)
        self.assertEqual(mc_alloc_edit.data["allocated_amount"], "45000.00")
        self.assertEqual(mc_alloc_edit.data["description"], "Milo rig allocated")

        # Schedule resolves custom department description from ProductionCustomDepartment.
        sched_depts_2 = list_available_schedule_departments(
            self.movie_a.id, self.org
        )
        sched_mc = next(
            d for d in sched_depts_2 if d["name"] == "Motion Control"
        )
        self.assertEqual(sched_mc["description"], "Milo rig allocated")

        self.client.patch(
            overview_a_url,
            {
                "departments": [
                    {
                        "custom_department_id": mc_id,
                        "allocated_amount": "0.00",
                    }
                ]
            },
            format="json",
        )
        self.client.delete(f"{custom_a_url}{mc_id}/")
        mc_inact_edit = self.client.patch(
            f"{custom_a_url}{mc_id}/",
            {"description": "Edited while inactive"},
            format="json",
        )
        self.assertEqual(mc_inact_edit.status_code, status.HTTP_200_OK)
        self.assertFalse(mc_inact_edit.data["is_department_active"])
        self.assertEqual(
            mc_inact_edit.data["description"],
            "Edited while inactive",
        )

        # 5. Permissions & read-only protections on builtin-departments/<id>/.
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.patch(
                builtin_desc_url,
                {"description": "Denied"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(
            self.client.patch(
                builtin_desc_url,
                {"description": "Denied"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(
            self.client.patch(
                f"/api/productions/{self.movie_completed.id}/budgets/"
                f"builtin-departments/{self.lighting_tmpl.id}/",
                {"description": "Readonly production"},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # 6. Built-in ProductionCustomDepartment links are excluded from /custom-departments/ endpoints.
        lighting_builtin_pcd = ProductionCustomDepartment.objects.get(
            production=self.movie_a,
            department_template=self.lighting_tmpl,
        )
        self.client.force_authenticate(user=self.owner)
        custom_list = self.client.get(f"{custom_a_url}?include_inactive=true")
        self.assertEqual(custom_list.status_code, status.HTTP_200_OK)
        self.assertNotIn(
            lighting_builtin_pcd.id,
            [item["custom_department_id"] for item in custom_list.data],
        )
        self.assertEqual(
            self.client.patch(
                f"{custom_a_url}{lighting_builtin_pcd.id}/",
                {"description": "Hijack"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.delete(
                f"{custom_a_url}{lighting_builtin_pcd.id}/"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_builtin_department_deactivate_restore_budget_and_schedule(self):
        from schedules.services import list_available_schedule_departments

        sound_tmpl = DepartmentTemplate.objects.create(
            name="Sound FX",
            description="Global sound description",
            sort_order=85,
        )
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"
        manage_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"
        deactivate_url = (
            f"/api/productions/{self.movie_a.id}/budgets/"
            f"builtin-departments/{sound_tmpl.id}/"
        )
        restore_url = (
            f"/api/productions/{self.movie_a.id}/budgets/"
            f"builtin-departments/{sound_tmpl.id}/restore/"
        )

        # Accountant cannot deactivate or restore built-in departments.
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.delete(deactivate_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(restore_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Removed duplicate /description/ route returns 404.
        self.client.force_authenticate(user=self.owner)
        self.assertEqual(
            self.client.patch(
                f"/api/productions/{self.movie_a.id}/budgets/"
                f"builtin-departments/{sound_tmpl.id}/description/",
                {"description": "Legacy path"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # 1. Owner deactivates an unallocated built-in department -> hidden from overview & INACTIVE in Manage Departments.
        deact_resp = self.client.delete(deactivate_url)
        self.assertEqual(deact_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(deact_resp.data["is_department_active"])
        self.assertFalse(deact_resp.data["is_active"])

        sound_tmpl.refresh_from_db()
        self.assertTrue(sound_tmpl.is_active)

        # Other productions in the same organization keep the built-in template active.
        overview_b = self.client.get(
            f"/api/productions/{self.movie_b.id}/budgets/"
        )
        self.assertEqual(overview_b.status_code, status.HTTP_200_OK)
        self.assertIn(
            f"DT:{sound_tmpl.id}",
            [d["department_key"] for d in overview_b.data["departments"]],
        )

        overview_after = self.client.get(overview_url)
        self.assertEqual(overview_after.status_code, status.HTTP_200_OK)
        self.assertNotIn(
            f"DT:{sound_tmpl.id}",
            [d["department_key"] for d in overview_after.data["departments"]],
        )

        manage_after = self.client.get(manage_url)
        self.assertEqual(manage_after.status_code, status.HTTP_200_OK)
        sound_entry = next(
            d
            for d in manage_after.data
            if d["department_key"] == f"DT:{sound_tmpl.id}"
        )
        self.assertEqual(sound_entry["status"], "INACTIVE")
        self.assertFalse(sound_entry["is_department_active"])

        # Cannot allocate to an inactive built-in department without restoring first.
        blocked_patch = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "department_template_id": sound_tmpl.id,
                        "allocated_amount": "5000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(blocked_patch.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Restore built-in department -> becomes visible again without creating DepartmentBudget.
        restored_resp = self.client.post(restore_url)
        self.assertEqual(restored_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(restored_resp.data["is_department_active"])
        self.assertIsNone(restored_resp.data["department_budget_id"])

        overview_restored = self.client.get(overview_url)
        self.assertIn(
            f"DT:{sound_tmpl.id}",
            [d["department_key"] for d in overview_restored.data["departments"]],
        )

        # 3. Allocate ₹25,000 -> delete blocked until ₹0 -> set ₹0 -> deactivate -> hidden from Budget & Schedule -> restore.
        alloc_resp = self.client.patch(
            overview_url,
            {
                "departments": [
                    {
                        "department_template_id": sound_tmpl.id,
                        "allocated_amount": "25000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(alloc_resp.status_code, status.HTTP_200_OK)
        sound_row = next(
            d
            for d in alloc_resp.data["departments"]
            if d["department_key"] == f"DT:{sound_tmpl.id}"
        )
        sound_budget_id = sound_row["department_budget_id"]
        self.assertIsNotNone(sound_budget_id)

        blocked_delete = self.client.delete(deactivate_url)
        self.assertEqual(blocked_delete.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            blocked_delete.data["allocated_amount"][0].code,
            "NON_ZERO_ALLOCATION",
        )

        zero_resp = self.client.patch(
            overview_url,
            {
                "departments": [
                    {"id": sound_budget_id, "allocated_amount": "0.00"}
                ]
            },
            format="json",
        )
        self.assertEqual(zero_resp.status_code, status.HTTP_200_OK)

        zero_delete = self.client.delete(deactivate_url)
        self.assertEqual(zero_delete.status_code, status.HTTP_200_OK)
        self.assertFalse(zero_delete.data["is_department_active"])

        overview_hidden = self.client.get(overview_url)
        self.assertNotIn(
            f"DT:{sound_tmpl.id}",
            [d["department_key"] for d in overview_hidden.data["departments"]],
        )

        sched_depts = list_available_schedule_departments(
            self.movie_a.id, self.movie_a.organization
        )
        self.assertNotIn(
            sound_budget_id,
            [d["department_budget_id"] for d in sched_depts],
        )

        restored_again = self.client.post(restore_url)
        self.assertEqual(restored_again.status_code, status.HTTP_200_OK)
        self.assertTrue(restored_again.data["is_department_active"])