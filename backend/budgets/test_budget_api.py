from datetime import date
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Organization, OrganizationMembership, User
from productions.models import Production

from .models import DepartmentBudget, DepartmentTemplate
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


class BudgetPermissionAndTenantIsolationAPITests(BudgetModuleAPITestBase):
    def test_unauthenticated_and_no_org_access_blocked(self):
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"
        depts_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"

        self.assertEqual(
            self.client.get(overview_url).status_code,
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

        self.client.force_authenticate(user=self.no_org_user)
        self.assertEqual(
            self.client.get(overview_url).status_code,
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

        # MANAGER can view and manage ACTIVE & PLANNED productions.
        self.client.force_authenticate(user=self.manager)
        mgr_create = self.client.post(
            f"/api/productions/{self.movie_b.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(mgr_create.status_code, status.HTTP_201_CREATED)

        mgr_patch = self.client.patch(
            f"/api/productions/{self.movie_b.id}/budgets/",
            {
                "departments": [
                    {
                        "id": mgr_create.data["id"],
                        "allocated_amount": "250000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(mgr_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(mgr_patch.data["summary"]["total_allocated"], "250000.00")

    def test_removed_legacy_detail_restore_and_subcategory_urls_return_404(self):
        self.client.force_authenticate(user=self.owner)
        created = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        dept_id = created.data["id"]

        self.assertEqual(
            self.client.get(
                f"/api/productions/{self.movie_a.id}/budgets/departments/"
            ).status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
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

        initial = self.client.get(f"/api/productions/{self.movie_a.id}/budgets/")
        self.assertEqual(initial.status_code, status.HTTP_200_OK)
        self.assertEqual(initial.data["summary"]["total_budget"], "5000000.00")
        self.assertEqual(initial.data["summary"]["total_allocated"], "0.00")
        self.assertEqual(initial.data["summary"]["unallocated"], "5000000.00")
        self.assertEqual(initial.data["summary"]["department_count"], 0)
        self.assertEqual(
            initial.data["summary"]["allocation_status"], "NOT_ALLOCATED"
        )
        self.assertFalse(initial.data["summary"]["is_read_only"])
        self.assertGreaterEqual(len(initial.data["departments"]), 19)

        # Select Camera built-in (201), then re-select idempotently (200).
        select_1 = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(select_1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(select_1.data["allocated_amount"], "0.00")
        self.assertFalse(select_1.data["is_custom"])

        select_2 = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(select_2.status_code, status.HTTP_200_OK)
        self.assertEqual(select_2.data["id"], select_1.data["id"])

        # Create custom department strictly for Movie A.
        custom = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Drone Unit"},
            format="json",
        )
        self.assertEqual(custom.status_code, status.HTTP_201_CREATED)
        self.assertTrue(custom.data["is_custom"])
        self.assertEqual(custom.data["code"], "DRONE_UNIT")
        self.assertEqual(custom.data["allocated_amount"], "0.00")

        # Movie B must NOT see Movie A's custom department.
        movie_b_overview = self.client.get(
            f"/api/productions/{self.movie_b.id}/budgets/"
        )
        self.assertEqual(movie_b_overview.status_code, status.HTTP_200_OK)
        movie_b_names = {d["name"] for d in movie_b_overview.data["departments"]}
        self.assertNotIn("Drone Unit", movie_b_names)

        # Bulk PATCH saving existing Camera, custom Drone Unit, and untouched Food.
        save_resp = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {"id": select_1.data["id"], "allocated_amount": "500000.00"},
                    {"id": custom.data["id"], "allocated_amount": "100000.00"},
                    {
                        "department_template_id": self.food_tmpl.id,
                        "allocated_amount": "400000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(save_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(save_resp.data["summary"]["total_allocated"], "1000000.00")
        self.assertEqual(save_resp.data["summary"]["unallocated"], "4000000.00")
        self.assertEqual(save_resp.data["summary"]["department_count"], 3)
        self.assertEqual(
            save_resp.data["summary"]["allocation_status"], "UNDER_ALLOCATED"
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
        self.assertEqual(filtered_search.data["departments"][0]["name"], "Drone Unit")

        # Clearing an allocation via bulk PATCH by setting it to 0.00.
        clear_one = self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/",
            {
                "departments": [
                    {"id": custom.data["id"], "allocated_amount": "0.00"},
                ]
            },
            format="json",
        )
        self.assertEqual(clear_one.status_code, status.HTTP_200_OK)
        self.assertEqual(clear_one.data["summary"]["total_allocated"], "900000.00")

    def test_bulk_patch_validation_atomicity_and_cross_reference_duplicates(self):
        other_dept = DepartmentBudget.objects.create(
            production=self.other_movie,
            name="Rival Unit",
        )

        self.client.force_authenticate(user=self.owner)
        cam = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        cam_id = cam.data["id"]

        # Reject empty departments list, negative, > 2 decimals, foreign ID.
        for bad_payload in (
            {"departments": []},
            {"departments": [{"id": cam_id, "allocated_amount": "-10.00"}]},
            {"departments": [{"id": cam_id, "allocated_amount": "10.123"}]},
            {
                "departments": [
                    {"id": other_dept.id, "allocated_amount": "1000.00"}
                ]
            },
            # Cross-reference duplicate: id then department_template_id
            {
                "departments": [
                    {"id": cam_id, "allocated_amount": "100.00"},
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "200.00",
                    },
                ]
            },
            # Cross-reference duplicate: department_template_id then id
            {
                "departments": [
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "200.00",
                    },
                    {"id": cam_id, "allocated_amount": "100.00"},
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
                    {"id": cam_id, "allocated_amount": "2000000.00"},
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
            Decimal("0.00"),
        )
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
                department_template=self.food_tmpl,
            ).exists()
        )

    def test_unconfigured_null_total_budget_rules(self):
        self.client.force_authenticate(user=self.owner)
        unconf_overview = f"/api/productions/{self.movie_unconfigured.id}/budgets/"
        unconf_depts = (
            f"/api/productions/{self.movie_unconfigured.id}/budgets/departments/"
        )

        # Selecting/creating a 0.00 department is allowed before total_budget is set.
        created = self.client.post(
            unconf_depts,
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)

        # Saving 0.00 via PATCH succeeds; positive allocation is blocked.
        save_zero = self.client.patch(
            unconf_overview,
            {
                "departments": [
                    {"id": created.data["id"], "allocated_amount": "0.00"},
                ]
            },
            format="json",
        )
        self.assertEqual(save_zero.status_code, status.HTTP_200_OK)

        save_positive = self.client.patch(
            unconf_overview,
            {
                "departments": [
                    {"id": created.data["id"], "allocated_amount": "5000.00"},
                ]
            },
            format="json",
        )
        self.assertEqual(save_positive.status_code, status.HTTP_400_BAD_REQUEST)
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
                    blocked_create.status_code, status.HTTP_400_BAD_REQUEST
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
                    blocked_patch.status_code, status.HTTP_400_BAD_REQUEST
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

        # Reject lowering below 18,00,000 or clearing to null.
        reject_lower = self.client.patch(
            production_url,
            {"total_budget": "1700000.00"},
            format="json",
        )
        self.assertEqual(reject_lower.status_code, status.HTTP_400_BAD_REQUEST)

        reject_clear = self.client.patch(
            production_url,
            {"total_budget": None},
            format="json",
        )
        self.assertEqual(reject_clear.status_code, status.HTTP_400_BAD_REQUEST)

        self.movie_a.refresh_from_db()
        self.assertEqual(self.movie_a.total_budget, Decimal("5000000.00"))

        # Allow reducing exactly to 18,00,000 (unallocated = 0.00).
        allow_equal = self.client.patch(
            production_url,
            {"total_budget": "1800000.00"},
            format="json",
        )
        self.assertEqual(allow_equal.status_code, status.HTTP_200_OK)
        self.movie_a.refresh_from_db()
        self.assertEqual(self.movie_a.total_budget, Decimal("1800000.00"))

        overview_after = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/"
        )
        self.assertEqual(overview_after.data["summary"]["unallocated"], "0.00")
        self.assertEqual(
            overview_after.data["summary"]["allocation_status"],
            "FULLY_ALLOCATED",
        )


    def test_custom_department_description_persistence_and_permissions(self):
        # Legacy custom department with empty description keeps returning "".
        legacy_custom = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="Legacy Custom",
        )

        self.client.force_authenticate(user=self.owner)

        # Create custom department with description (leading/trailing spaces trimmed).
        misc_resp = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {
                "name": "Misc",
                "description": "  General production expenses not covered by predefined departments.  ",
            },
            format="json",
        )
        self.assertEqual(misc_resp.status_code, status.HTTP_201_CREATED)
        expected_desc = (
            "General production expenses not covered by predefined departments."
        )
        self.assertEqual(misc_resp.data["description"], expected_desc)
        self.assertEqual(
            DepartmentBudget.objects.get(pk=misc_resp.data["id"]).description,
            expected_desc,
        )

        # Custom department without description defaults cleanly to "".
        no_desc_resp = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Helicopter Unit"},
            format="json",
        )
        self.assertEqual(no_desc_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(no_desc_resp.data["description"], "")

        # Verify overview returns custom, legacy empty, and unchanged built-in descriptions.
        overview_resp = self.client.get(
            f"/api/productions/{self.movie_a.id}/budgets/"
        )
        self.assertEqual(overview_resp.status_code, status.HTTP_200_OK)
        by_name = {
            item["name"]: item for item in overview_resp.data["departments"]
        }
        self.assertEqual(by_name["Misc"]["description"], expected_desc)
        self.assertEqual(by_name["Helicopter Unit"]["description"], "")
        self.assertEqual(by_name[legacy_custom.name]["description"], "")
        self.assertEqual(
            by_name["Camera"]["description"], self.camera_tmpl.description
        )

        # Reject > 1000-character custom description.
        too_long = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Long Desc Unit", "description": "x" * 1001},
            format="json",
        )
        self.assertEqual(too_long.status_code, status.HTTP_400_BAD_REQUEST)

            # Reject non-empty description when selecting a built-in template.
        original_camera_description = self.camera_tmpl.description
        builtin_desc = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {
                "department_template_id": self.camera_tmpl.id,
                "description": "Custom override attempt",
            },
            format="json",
        )
        self.assertEqual(builtin_desc.status_code, status.HTTP_400_BAD_REQUEST)
        self.camera_tmpl.refresh_from_db()
        self.assertEqual(
            self.camera_tmpl.description,
            original_camera_description,
        )

        # ACCOUNTANT cannot create custom departments with description; outsider gets 404.
        self.client.force_authenticate(user=self.accountant)
        acct_resp = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Acct Dept", "description": "Denied"},
            format="json",
        )
        self.assertEqual(acct_resp.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.outsider)
        outsider_resp = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Outsider Dept", "description": "Isolated"},
            format="json",
        )
        self.assertEqual(outsider_resp.status_code, status.HTTP_404_NOT_FOUND)   