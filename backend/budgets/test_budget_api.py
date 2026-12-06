from datetime import date
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Organization, OrganizationMembership, User
from productions.models import Production

from .models import (
    DepartmentBudget,
    DepartmentSubcategoryTemplate,
    DepartmentTemplate,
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
            code="MVX-001",
            status=Production.Status.ARCHIVED,
            start_date=date(2025, 1, 1),
            total_budget=Decimal("1000000.00"),
        )

        self.camera_tmpl = DepartmentTemplate.objects.get(code="CAMERA")
        self.food_tmpl = DepartmentTemplate.objects.get(code="FOOD")
        self.camera_hire_tmpl = DepartmentSubcategoryTemplate.objects.get(
            department_template=self.camera_tmpl,
            code="CAMERA_CAMERA_HIRE",
        )
        self.camera_batta_tmpl = DepartmentSubcategoryTemplate.objects.get(
            department_template=self.camera_tmpl,
            code="CAMERA_CAMERA_BATTA",
        )
        self.food_lunch_tmpl = DepartmentSubcategoryTemplate.objects.get(
            department_template=self.food_tmpl,
            code="FOOD_LUNCH",
        )


class BudgetRESTWorkflowTests(BudgetModuleAPITestBase):
    def test_agreed_four_step_workflow_get_post_get_patch_and_filters(self):
        self.client.force_authenticate(user=self.owner)

        # 1. GET Budget Overview (Screen 1)
        overview_url = f"/api/productions/{self.movie_a.id}/budgets/"
        overview_resp = self.client.get(overview_url)
        self.assertEqual(overview_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            overview_resp.data["summary"]["total_budget"], "5000000.00"
        )
        self.assertEqual(
            overview_resp.data["summary"]["total_allocated"], "0.00"
        )
        self.assertEqual(
            overview_resp.data["summary"]["unallocated"], "5000000.00"
        )
        self.assertGreaterEqual(len(overview_resp.data["departments"]), 19)

        # 2. POST Select Camera (creates once, second click returns same ID)
        departments_url = (
            f"/api/productions/{self.movie_a.id}/budgets/departments/"
        )
        first_select = self.client.post(
            departments_url,
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(first_select.status_code, status.HTTP_201_CREATED)
        dept_id = first_select.data["id"]
        self.assertEqual(first_select.data["code"], "CAMERA")

        second_select = self.client.post(
            departments_url,
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(second_select.status_code, status.HTTP_200_OK)
        self.assertEqual(second_select.data["id"], dept_id)
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_a,
                department_template=self.camera_tmpl,
            ).count(),
            1,
        )

        # 3. GET Camera Details (Screen 2)
        detail_url = f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/"
        detail_resp = self.client.get(detail_url)
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_resp.data["department"]["id"], dept_id)
        self.assertEqual(detail_resp.data["subcategories"], [])
        self.assertGreaterEqual(
            len(detail_resp.data["available_subcategory_templates"]), 3
        )

        # 4. PATCH Save Changes (allocates built-in templates + custom item)
        patch_resp = self.client.patch(
            detail_url,
            {
                "items": [
                    {
                        "subcategory_template_id": self.camera_hire_tmpl.id,
                        "allocated_amount": "100000.00",
                    },
                    {
                        "subcategory_template_id": self.camera_batta_tmpl.id,
                        "allocated_amount": "20000.00",
                    },
                    {
                        "name": "Special Rig Maintenance",
                        "allocated_amount": "10000.00",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            patch_resp.data["department"]["allocated_amount"], "130000.00"
        )
        self.assertEqual(
            patch_resp.data["summary"]["total_allocated"], "130000.00"
        )
        self.assertEqual(
            patch_resp.data["summary"]["unallocated"], "4870000.00"
        )
        self.assertEqual(len(patch_resp.data["subcategories"]), 3)

        # Screen 1 Search & Filter checks
        allocated_resp = self.client.get(f"{overview_url}?filter=allocated")
        self.assertEqual(allocated_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(allocated_resp.data["departments"]), 1)
        self.assertEqual(
            allocated_resp.data["departments"][0]["allocated_amount"],
            "130000.00",
        )

        search_resp = self.client.get(f"{overview_url}?search=cam")
        self.assertEqual(len(search_resp.data["departments"]), 1)
        self.assertEqual(search_resp.data["departments"][0]["name"], "Camera")

        unallocated_resp = self.client.get(
            f"{overview_url}?filter=not_allocated"
        )
        unallocated_names = {
            item["name"] for item in unallocated_resp.data["departments"]
        }
        self.assertNotIn("Camera", unallocated_names)
        self.assertIn("Food", unallocated_names)

    def test_custom_department_workflow_and_isolation_across_productions(self):
        self.client.force_authenticate(user=self.manager)

        depts_a_url = f"/api/productions/{self.movie_a.id}/budgets/departments/"
        create_resp = self.client.post(
            depts_a_url,
            {"name": "Underwater Unit"},
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(create_resp.data["is_custom"])
        self.assertEqual(create_resp.data["code"], "UNDERWATER_UNIT")
        self.assertEqual(create_resp.data["allocated_amount"], "0.00")

        # Case-insensitive duplicate custom department blocked in Movie A.
        dup_resp = self.client.post(
            depts_a_url,
            {"name": "underwater unit"},
            format="json",
        )
        self.assertEqual(dup_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Same custom name is completely independent in Movie B.
        overview_b = self.client.get(
            f"/api/productions/{self.movie_b.id}/budgets/"
        )
        self.assertNotIn(
            "Underwater Unit",
            {d["name"] for d in overview_b.data["departments"]},
        )
        create_b = self.client.post(
            f"/api/productions/{self.movie_b.id}/budgets/departments/",
            {"name": "Underwater Unit"},
            format="json",
        )
        self.assertEqual(create_b.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(create_b.data["id"], create_resp.data["id"])

    def test_validation_guards_on_patch_and_subcategories(self):
        self.client.force_authenticate(user=self.owner)

        # Unconfigured total_budget blocks > 0.00 allocation via PATCH.
        unconf_depts_url = (
            f"/api/productions/{self.movie_unconfigured.id}/budgets/departments/"
        )
        unconf_cam = self.client.post(
            unconf_depts_url,
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        unconf_detail_url = (
            f"/api/productions/{self.movie_unconfigured.id}/budgets/"
            f"{unconf_cam.data['id']}/"
        )
        unconf_patch = self.client.patch(
            unconf_detail_url,
            {
                "items": [
                    {
                        "subcategory_template_id": self.camera_hire_tmpl.id,
                        "allocated_amount": "5000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(unconf_patch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn(NOT_CONFIGURED_MESSAGE, str(unconf_patch.data))

        # Movie A guards: built-in rename, mismatched template, over-budget, decimals
        cam = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        cam_id = cam.data["id"]
        cam_detail_url = f"/api/productions/{self.movie_a.id}/budgets/{cam_id}/"

        # Cannot rename built-in department.
        rename_resp = self.client.patch(
            cam_detail_url,
            {"name": "Camera Dept Renamed"},
            format="json",
        )
        self.assertEqual(rename_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Cannot attach Food template subcategory to Camera department.
        mismatch_resp = self.client.patch(
            cam_detail_url,
            {
                "items": [
                    {
                        "subcategory_template_id": self.food_lunch_tmpl.id,
                        "allocated_amount": "1000.00",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(mismatch_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Cannot attach built-in template subcategory to a custom department.
        custom = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Drone Unit"},
            format="json",
        )
        custom_sub_url = (
            f"/api/productions/{self.movie_a.id}/budgets/"
            f"{custom.data['id']}/subcategories/"
        )
        custom_builtin_sub = self.client.post(
            custom_sub_url,
            {
                "subcategory_template_id": self.camera_hire_tmpl.id,
                "allocated_amount": "1000.00",
            },
            format="json",
        )
        self.assertEqual(
            custom_builtin_sub.status_code, status.HTTP_400_BAD_REQUEST
        )

        # Over production limit / negative / max digits / >2 decimals rejected.
        for bad_amount in (
            "5000000.01",
            "-1.00",
            "10000000000000000.00",
            "10.123",
        ):
            bad_resp = self.client.patch(
                cam_detail_url,
                {
                    "items": [
                        {
                            "subcategory_template_id": self.camera_hire_tmpl.id,
                            "allocated_amount": bad_amount,
                        }
                    ]
                },
                format="json",
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_soft_delete_and_restore_api_endpoints(self):
        self.client.force_authenticate(user=self.owner)
        dept = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"name": "Stunt Unit"},
            format="json",
        )
        dept_id = dept.data["id"]

        sub = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/subcategories/",
            {"name": "Safety Gear", "allocated_amount": "50000.00"},
            format="json",
        )
        self.assertEqual(sub.status_code, status.HTTP_201_CREATED)
        sub_id = sub.data["id"]

        dept_url = f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/"
        sub_url = (
            f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/"
            f"subcategories/{sub_id}/"
        )

        # Cannot remove with active > 0 allocation.
        self.assertEqual(
            self.client.delete(sub_url).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.delete(dept_url).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Zero out -> soft delete subcategory & department -> restore both.
        zero_resp = self.client.patch(
            sub_url,
            {"allocated_amount": "0.00"},
            format="json",
        )
        self.assertEqual(zero_resp.status_code, status.HTTP_200_OK)

        self.assertEqual(
            self.client.delete(sub_url).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.delete(dept_url).status_code, status.HTTP_200_OK
        )

        restore_dept_resp = self.client.post(f"{dept_url}restore/")
        self.assertEqual(restore_dept_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            restore_dept_resp.data["department"]["code"], "STUNT_UNIT"
        )

        restore_sub_resp = self.client.post(f"{sub_url}restore/")
        self.assertEqual(restore_sub_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            restore_sub_resp.data["subcategory"]["code"], "SAFETY_GEAR"
        )


class BudgetPermissionsLifecycleAndSyncTests(BudgetModuleAPITestBase):
    def test_role_permissions_and_accountant_read_only(self):
        # Owner and Manager can manage budgets (including COMPLETED).
        self.client.force_authenticate(user=self.manager)
        create_resp = self.client.post(
            f"/api/productions/{self.movie_completed.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        dept_id = create_resp.data["id"]

        # Accountant can GET overview & details, but cannot write.
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.get(
                f"/api/productions/{self.movie_completed.id}/budgets/"
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get(
                f"/api/productions/{self.movie_completed.id}/budgets/{dept_id}/"
            ).status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            self.client.post(
                f"/api/productions/{self.movie_completed.id}/budgets/departments/",
                {"name": "Blocked Custom"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/productions/{self.movie_completed.id}/budgets/{dept_id}/",
                {
                    "items": [
                        {
                            "subcategory_template_id": self.camera_hire_tmpl.id,
                            "allocated_amount": "1000.00",
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/productions/{self.movie_completed.id}/budgets/{dept_id}/"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # User without organization membership is denied.
        self.client.force_authenticate(user=self.no_org_user)
        self.assertEqual(
            self.client.get(
                f"/api/productions/{self.movie_completed.id}/budgets/"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Unauthenticated requests are rejected.
        self.client.force_authenticate(user=None)
        unauth_resp = self.client.get(
            f"/api/productions/{self.movie_completed.id}/budgets/"
        )
        self.assertIn(
            unauth_resp.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_cross_organization_isolation(self):
        self.client.force_authenticate(user=self.owner)
        dept = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        dept_id = dept.data["id"]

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
                {"name": "Hack"},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/productions/{self.movie_a.id}/budgets/{dept_id}/",
                {"items": [{"name": "Hack", "allocated_amount": "100.00"}]},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_archived_production_budgets_are_read_only(self):
        self.client.force_authenticate(user=self.owner)
        overview = self.client.get(
            f"/api/productions/{self.movie_archived.id}/budgets/"
        )
        self.assertEqual(overview.status_code, status.HTTP_200_OK)
        self.assertTrue(overview.data["summary"]["is_read_only"])

        blocked_create = self.client.post(
            f"/api/productions/{self.movie_archived.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        self.assertEqual(blocked_create.status_code, status.HTTP_400_BAD_REQUEST)

    def test_production_budget_reduction_and_clearing_blocked_when_below_allocated(
        self,
    ):
        self.client.force_authenticate(user=self.owner)

        # Allocate 10,00,000 in Camera + 8,00,000 in Food = 18,00,000 total.
        cam = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.camera_tmpl.id},
            format="json",
        )
        food = self.client.post(
            f"/api/productions/{self.movie_a.id}/budgets/departments/",
            {"department_template_id": self.food_tmpl.id},
            format="json",
        )
        self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/{cam.data['id']}/",
            {
                "items": [
                    {
                        "subcategory_template_id": self.camera_hire_tmpl.id,
                        "allocated_amount": "1000000.00",
                    }
                ]
            },
            format="json",
        )
        self.client.patch(
            f"/api/productions/{self.movie_a.id}/budgets/{food.data['id']}/",
            {
                "items": [
                    {
                        "subcategory_template_id": self.food_lunch_tmpl.id,
                        "allocated_amount": "800000.00",
                    }
                ]
            },
            format="json",
        )

        production_url = f"/api/productions/{self.movie_a.id}/"

        # Scenario 2: Reject lowering below 18,00,000 or clearing to null.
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

        # Scenario 1: Allow reducing exactly to 18,00,000 (unallocated = 0.00).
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
        self.assertEqual(
            overview_after.data["summary"]["unallocated"], "0.00"
        )