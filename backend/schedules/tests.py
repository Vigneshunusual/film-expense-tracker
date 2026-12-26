from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Organization, OrganizationMembership, User
from budgets.models import (
    DepartmentBudget,
    DepartmentTemplate,
    ProductionCustomDepartment,
)
from productions.models import Production

from .models import (
    Schedule,
    ScheduleCustomSubcategory,
    ScheduleDayDepartment,
    ScheduleEstimateItem,
    ScheduleEstimateRevision,
    ScheduleSharedCost,
    ScheduleSharedCostAllocation,
    ScheduleSubcategory,
    ScheduleSubcategoryTemplate,
    ShootingDay,
    ShootingDayArtist,
    ShootingDayEquipmentRequirement,
)


class ScheduleModuleAPITestBase(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="LEO Studios")
        self.other_org = Organization.objects.create(name="Rival Pictures")

        self.owner = User.objects.create_user(
            username="sched_owner",
            email="sched_owner@test.com",
            password="TestPassword123!",
        )
        self.manager = User.objects.create_user(
            username="sched_manager",
            email="sched_manager@test.com",
            password="TestPassword123!",
        )
        self.accountant = User.objects.create_user(
            username="sched_accountant",
            email="sched_accountant@test.com",
            password="TestPassword123!",
        )
        self.member = User.objects.create_user(
            username="sched_member",
            email="sched_member@test.com",
            password="TestPassword123!",
        )
        self.outsider = User.objects.create_user(
            username="sched_outsider",
            email="sched_outsider@test.com",
            password="TestPassword123!",
        )
        self.no_org_user = User.objects.create_user(
            username="sched_noorg",
            email="sched_noorg@test.com",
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
            user=self.member,
            organization=self.org,
            role="MEMBER",
        )
        OrganizationMembership.objects.create(
            user=self.outsider,
            organization=self.other_org,
            role=OrganizationMembership.Role.OWNER,
        )

        self.leo = Production.objects.create(
            organization=self.org,
            name="LEO",
            code="LEO-001",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("10000000.00"),
        )
        self.vikram = Production.objects.create(
            organization=self.org,
            name="VIKRAM",
            code="VIK-001",
            status=Production.Status.PLANNED,
            start_date=date(2026, 8, 1),
            total_budget=Decimal("5000000.00"),
        )
        self.completed_prod = Production.objects.create(
            organization=self.org,
            name="Completed Film",
            code="CMP-001",
            status=Production.Status.COMPLETED,
            start_date=date(2026, 9, 1),
            total_budget=Decimal("1000000.00"),
        )
        self.archived_prod = Production.objects.create(
            organization=self.org,
            name="Archived Film",
            code="ARC-001",
            status=Production.Status.ARCHIVED,
            start_date=date(2026, 10, 1),
            total_budget=Decimal("1000000.00"),
        )
        self.other_org_prod = Production.objects.create(
            organization=self.other_org,
            name="Other Org Film",
            code="OTH-001",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 11, 1),
            total_budget=Decimal("2000000.00"),
        )

        self.camera_tmpl, _ = DepartmentTemplate.objects.get_or_create(
            code="CAMERA",
            defaults={"name": "Camera", "sort_order": 10, "is_active": True},
        )
        self.lighting_tmpl, _ = DepartmentTemplate.objects.get_or_create(
            code="LIGHTING",
            defaults={"name": "Lighting", "sort_order": 20, "is_active": True},
        )
        self.food_tmpl, _ = DepartmentTemplate.objects.get_or_create(
            code="FOOD",
            defaults={"name": "Food", "sort_order": 30, "is_active": True},
        )
        # Guaranteed unmaterialized built-in template on self.leo
        self.unmat_tmpl, _ = DepartmentTemplate.objects.get_or_create(
            code="SPECIAL_RIGGING_LIB",
            defaults={
                "name": "Special Rigging",
                "description": "Built-in special rigging units",
                "sort_order": 35,
                "is_active": True,
            },
        )

        self.cam_hire_tmpl, _ = ScheduleSubcategoryTemplate.objects.get_or_create(
            department_template=self.camera_tmpl,
            code="CAMERA_HIRE",
            defaults={
                "name": "Camera Hire",
                "default_unit": "Day",
                "sort_order": 10,
                "is_active": True,
            },
        )
        self.cam_batta_tmpl, _ = ScheduleSubcategoryTemplate.objects.get_or_create(
            department_template=self.camera_tmpl,
            code="CAMERA_BATTA",
            defaults={
                "name": "Camera Batta",
                "default_unit": "Call Sheet",
                "sort_order": 20,
                "is_active": True,
            },
        )
        self.light_hire_tmpl, _ = ScheduleSubcategoryTemplate.objects.get_or_create(
            department_template=self.lighting_tmpl,
            code="LIGHT_HIRE",
            defaults={
                "name": "Light Hire",
                "default_unit": "Day",
                "sort_order": 10,
                "is_active": True,
            },
        )
        self.unmat_sub_tmpl, _ = ScheduleSubcategoryTemplate.objects.get_or_create(
            department_template=self.unmat_tmpl,
            code="RIGGING_CRANE",
            defaults={
                "name": "Crane Package",
                "default_unit": "Day",
                "sort_order": 10,
                "is_active": True,
            },
        )

        # Option A ProductionCustomDepartment identities (no DepartmentBudget required)
        self.leo_camera_dept = self._create_prod_dept(
            production=self.leo,
            department_template=self.camera_tmpl,
            is_active=True,
            sort_order=10,
        )
        self.leo_lighting_dept = self._create_prod_dept(
            production=self.leo,
            department_template=self.lighting_tmpl,
            is_active=True,
            sort_order=20,
        )
        self.leo_drone_dept = self._create_prod_dept(
            production=self.leo,
            name="Drone Unit",
            code="DRONE_UNIT",
            is_active=True,
            sort_order=200,
        )
        self.leo_inactive_dept = self._create_prod_dept(
            production=self.leo,
            department_template=self.food_tmpl,
            is_active=False,
            sort_order=30,
        )

        # Optional Budget allocation on Camera to verify Schedule never mutates Budget
        self.leo_camera_budget = DepartmentBudget.objects.create(
            production=self.leo,
            custom_department=self.leo_camera_dept,
            allocated_amount=Decimal("1000000.00"),
            is_active=True,
            sort_order=10,
        )

        self.vikram_camera_dept = self._create_prod_dept(
            production=self.vikram,
            department_template=self.camera_tmpl,
            is_active=True,
            sort_order=10,
        )
        self.completed_camera_dept = self._create_prod_dept(
            production=self.completed_prod,
            department_template=self.camera_tmpl,
            is_active=True,
            sort_order=10,
        )
        self.other_org_camera_dept = self._create_prod_dept(
            production=self.other_org_prod,
            department_template=self.camera_tmpl,
            is_active=True,
            sort_order=10,
        )

    def _create_prod_dept(
        self,
        *,
        production,
        department_template=None,
        name="",
        code="",
        description="",
        is_active=True,
        sort_order=0,
    ):
        if department_template is not None:
            identity, created = ProductionCustomDepartment.objects.get_or_create(
                production=production,
                department_template=department_template,
                defaults={
                    "name": "",
                    "code": "",
                    "description": description,
                    "is_active": is_active,
                    "sort_order": sort_order,
                },
            )
            if not created and (
                identity.is_active != is_active or identity.sort_order != sort_order
            ):
                identity.is_active = is_active
                identity.sort_order = sort_order
                identity.save(update_fields=["is_active", "sort_order", "updated_at"])
            return identity

        return ProductionCustomDepartment.objects.create(
            production=production,
            department_template=None,
            name=name,
            code=code,
            description=description,
            is_active=is_active,
            sort_order=sort_order,
        )

    def _schedules_url(self, prod_id, suffix=""):
        return f"/api/productions/{prod_id}/schedules/{suffix}"


class ScheduleLibraryAndDepartmentsTest(ScheduleModuleAPITestBase):
    def test_library_returns_builtin_templates_and_filters_by_department(self):
        self.client.force_authenticate(self.accountant)
        res = self.client.get("/api/schedules/library/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        cam_entry = next(d for d in res.data if d["id"] == self.camera_tmpl.id)
        sub_names = {s["name"] for s in cam_entry["subcategories"]}
        self.assertIn("Camera Hire", sub_names)
        self.assertIn("Camera Batta", sub_names)

        filtered = self.client.get(
            f"/api/schedules/library/?department_template_id={self.camera_tmpl.id}"
        )
        self.assertEqual(filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(len(filtered.data), 1)
        self.assertEqual(filtered.data[0]["id"], self.camera_tmpl.id)

    def test_available_departments_option_a_without_budget_dependency(self):
        self.client.force_authenticate(self.manager)
        res = self.client.get(self._schedules_url(self.leo.id, "departments/"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        keys = {d["department_key"] for d in res.data}
        self.assertIn(f"DT:{self.camera_tmpl.id}", keys)
        self.assertIn(f"DT:{self.lighting_tmpl.id}", keys)
        self.assertIn(f"DT:{self.unmat_tmpl.id}", keys)
        self.assertIn(f"CD:{self.leo_drone_dept.id}", keys)

        # Inactive production-scoped built-in override is excluded
        self.assertNotIn(f"DT:{self.food_tmpl.id}", keys)

        # Unmaterialized built-in template returns nullable production_department_id
        unmat_entry = next(
            d for d in res.data if d["department_key"] == f"DT:{self.unmat_tmpl.id}"
        )
        self.assertIsNone(unmat_entry["id"])
        self.assertIsNone(unmat_entry["production_department_id"])
        self.assertEqual(unmat_entry["source_type"], "BUILTIN")
        self.assertEqual(unmat_entry["department_template_id"], self.unmat_tmpl.id)
        self.assertFalse(unmat_entry["is_custom"])

        # Custom department returns its Option A identity metadata
        drone_entry = next(
            d for d in res.data if d["department_key"] == f"CD:{self.leo_drone_dept.id}"
        )
        self.assertEqual(drone_entry["production_department_id"], self.leo_drone_dept.id)
        self.assertEqual(drone_entry["source_type"], "CUSTOM")
        self.assertTrue(drone_entry["is_custom"])
        self.assertIsNone(drone_entry["department_template_id"])

        # Reading available departments never materializes a ProductionCustomDepartment row
        self.assertFalse(
            ProductionCustomDepartment.objects.filter(
                production=self.leo,
                department_template=self.unmat_tmpl,
            ).exists()
        )

    def test_create_custom_department_from_schedule_creates_no_budget_allocation(self):
        self.client.force_authenticate(self.manager)
        budget_count_before = DepartmentBudget.objects.filter(production=self.leo).count()

        res = self.client.post(
            self._schedules_url(self.leo.id, "departments/"),
            {
                "name": "Underwater Unit",
                "description": "Underwater camera housing and divers",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["name"], "Underwater Unit")
        self.assertEqual(res.data["source_type"], "CUSTOM")
        self.assertTrue(res.data["is_custom"])
        new_pd_id = res.data["production_department_id"]
        self.assertIsNotNone(new_pd_id)

        # Created ProductionCustomDepartment without creating any DepartmentBudget row
        self.assertTrue(
            ProductionCustomDepartment.objects.filter(
                pk=new_pd_id,
                production=self.leo,
                name="Underwater Unit",
            ).exists()
        )
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.leo).count(),
            budget_count_before,
        )
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.leo,
                custom_department_id=new_pd_id,
            ).exists()
        )

        # Visible in Budget overview without an allocation
        budget_overview = self.client.get(
            f"/api/productions/{self.leo.id}/budgets/"
        )
        self.assertEqual(budget_overview.status_code, status.HTTP_200_OK)
        uw_row = next(
            d
            for d in budget_overview.data["departments"]
            if d["custom_department_id"] == new_pd_id
        )
        self.assertFalse(uw_row["has_budget_allocation"])
        self.assertIsNone(uw_row["department_budget_id"])

    def test_unmaterialized_builtin_template_selection_materializes_identity_only(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Template Materialize Sked", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        d1 = sched["days"][0]["id"]

        budget_count_before = DepartmentBudget.objects.filter(production=self.leo).count()

        # Reject ambiguous payload specifying both production_department_id & department_template_id
        both_err = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {
                "production_department_id": self.leo_camera_dept.id,
                "department_template_id": self.unmat_tmpl.id,
            },
            format="json",
        )
        self.assertEqual(both_err.status_code, status.HTTP_400_BAD_REQUEST)

        # Reject payload specifying neither
        neither_err = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {},
            format="json",
        )
        self.assertEqual(neither_err.status_code, status.HTTP_400_BAD_REQUEST)

        # Select unmaterialized built-in template directly by department_template_id
        res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"department_template_id": self.unmat_tmpl.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertFalse(res.data["is_custom"])
        self.assertEqual(res.data["department_template_id"], self.unmat_tmpl.id)
        prod_dept_id = res.data["production_department_id"]
        self.assertIsNotNone(prod_dept_id)

        # Materialized ProductionCustomDepartment without creating DepartmentBudget
        self.assertTrue(
            ProductionCustomDepartment.objects.filter(
                pk=prod_dept_id,
                production=self.leo,
                department_template=self.unmat_tmpl,
            ).exists()
        )
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.leo).count(),
            budget_count_before,
        )


class ScheduleLifecycleTest(ScheduleModuleAPITestBase):
    def test_create_schedule_generates_exact_days_with_null_dates(self):
        self.client.force_authenticate(self.owner)
        res1 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 7},
            format="json",
        )
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res1.data["schedule_number"], 1)
        self.assertEqual(res1.data["shooting_days_count"], 7)
        self.assertEqual(len(res1.data["days"]), 7)
        self.assertEqual([d["day_number"] for d in res1.data["days"]], list(range(1, 8)))
        for day in res1.data["days"]:
            self.assertIsNone(day["shoot_date"])
            self.assertFalse(day["is_extension"])

        # User-defined count > 7 (e.g., 10 days) and independent Schedule 2
        res2 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 2", "planned_days_count": 10, "notes": "Second sked"},
            format="json",
        )
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res2.data["schedule_number"], 2)
        self.assertEqual(res2.data["shooting_days_count"], 10)
        self.assertEqual([d["day_number"] for d in res2.data["days"]], list(range(1, 11)))

        # Duplicate CI name rejected in same production, allowed in different production
        dup = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "  schedule 1  ", "planned_days_count": 5},
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        other_prod_same_name = self.client.post(
            self._schedules_url(self.vikram.id),
            {"name": "Schedule 1", "planned_days_count": 5},
            format="json",
        )
        self.assertEqual(other_prod_same_name.status_code, status.HTTP_201_CREATED)

    def test_extension_days_optional_dates_cancelled_day_archive_and_delete(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 7},
            format="json",
        ).data
        sid = sched["id"]
        day1_id = sched["days"][0]["id"]
        day2_id = sched["days"][1]["id"]
        day4_id = sched["days"][3]["id"]

        # Assign non-consecutive shooting dates and leave Day 3 null
        self.assertEqual(
            self.client.patch(
                self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/"),
                {"shoot_date": "2026-12-01"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/"),
                {"shoot_date": "2026-12-02"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                self._schedules_url(self.leo.id, f"{sid}/days/{day4_id}/"),
                {"shoot_date": "2026-12-10"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )

        # Add Camera with an item on Day 1
        dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{day1_id}/departments/{dd['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        )
        sub_id = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{day1_id}/departments/{dd['id']}/estimate/"
            )
        ).data["subcategories"][0]["id"]
        self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{dd['id']}/subcategories/{sub_id}/items/",
            ),
            {
                "item_name": "Alexa Mini",
                "calculation_mode": "FIXED",
                "fixed_amount": "25000.00",
            },
            format="json",
        )

        # Add 2 extension days (Day 8, Day 9) copying structure without amounts
        ext = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {
                "count": 2,
                "copy_structure_from_day_id": day1_id,
                "include_amounts": False,
            },
            format="json",
        )
        self.assertEqual(ext.status_code, status.HTTP_201_CREATED)
        self.assertEqual([d["day_number"] for d in ext.data], [8, 9])
        self.assertTrue(all(d["is_extension"] for d in ext.data))
        self.assertEqual(Decimal(ext.data[0]["daily_estimated_total"]), Decimal("0.00"))
        self.assertEqual(len(ext.data[0]["departments"]), 1)

        # Cancel Day 1 -> excluded from active estimated_total, preserved in cancelled_historical_total
        cancel_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/"),
            {"status": "CANCELLED", "reason": "Rain"},
            format="json",
        )
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)

        detail = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(detail["date_range_start"], "2026-12-01")
        self.assertEqual(detail["date_range_end"], "2026-12-10")
        self.assertEqual(detail["scheduled_dates_count"], 3)
        self.assertEqual(detail["extension_days_count"], 2)
        self.assertEqual(Decimal(detail["estimated_total"]), Decimal("0.00"))
        self.assertEqual(Decimal(detail["cancelled_historical_total"]), Decimal("25000.00"))

        # Clear Day 4 date explicitly back to null
        clear_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{day4_id}/"),
            {"shoot_date": None},
            format="json",
        )
        self.assertIsNone(clear_res.data["shoot_date"])
        detail_after_clear = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(detail_after_clear["date_range_end"], "2026-12-02")

        # Non-empty schedule cannot be deleted; archive & restore instead
        del_fail = self.client.delete(self._schedules_url(self.leo.id, f"{sid}/"))
        self.assertEqual(del_fail.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/archive/")
            ).status_code,
            status.HTTP_200_OK,
        )
        listed_default = self.client.get(self._schedules_url(self.leo.id)).data
        self.assertEqual(len(listed_default["schedules"]), 0)
        listed_with_arch = self.client.get(
            self._schedules_url(self.leo.id, "?include_archived=true")
        ).data
        self.assertEqual(len(listed_with_arch["schedules"]), 1)
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/restore/")
            ).status_code,
            status.HTTP_200_OK,
        )

        # Empty schedule CAN be deleted cleanly
        empty_sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Temp Schedule", "planned_days_count": 3},
            format="json",
        ).data
        self.assertEqual(
            self.client.delete(
                self._schedules_url(self.leo.id, f"{empty_sched['id']}/")
            ).status_code,
            status.HTTP_204_NO_CONTENT,
        )

    def test_schedule_start_date_create_update_clear_and_day_date_independence(self):
        """
        Schedule.start_date is optional, supported on create/update/clear,
        and remains completely independent of ShootingDay.shoot_date values.
        """
        self.client.force_authenticate(self.owner)

        # 1. Create with explicit start_date -> day shoot_date remains None
        created = self.client.post(
            self._schedules_url(self.leo.id),
            {
                "name": "Start Date Schedule",
                "planned_days_count": 3,
                "start_date": "2026-12-25",
            },
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["start_date"], "2026-12-25")
        for day in created.data["days"]:
            self.assertIsNone(day["shoot_date"])

        sid = created.data["id"]
        day1_id = created.data["days"][0]["id"]
        day2_id = created.data["days"][1]["id"]

        # 2. Create without start_date -> defaults to None
        no_date = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "No Start Date Schedule", "planned_days_count": 2},
            format="json",
        )
        self.assertEqual(no_date.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(no_date.data["start_date"])

        # 3. Assign individual shooting day date; leave Day 2 null
        day1_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/"),
            {"shoot_date": "2026-12-26"},
            format="json",
        )
        self.assertEqual(day1_res.status_code, status.HTTP_200_OK)

        # 4. Update schedule start_date -> must NOT overwrite any day shoot_date
        upd_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"start_date": "2027-01-05"},
            format="json",
        )
        self.assertEqual(upd_res.status_code, status.HTTP_200_OK)
        self.assertEqual(upd_res.data["start_date"], "2027-01-05")
        days_by_id = {d["id"]: d for d in upd_res.data["days"]}
        self.assertEqual(days_by_id[day1_id]["shoot_date"], "2026-12-26")
        self.assertIsNone(days_by_id[day2_id]["shoot_date"])

        # 5. Update another field (notes) without start_date -> start_date stays intact
        notes_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"notes": "Updated notes only"},
            format="json",
        )
        self.assertEqual(notes_res.status_code, status.HTTP_200_OK)
        self.assertEqual(notes_res.data["start_date"], "2027-01-05")

        # 6. Clear start_date explicitly back to None -> day shoot_date stays intact
        clear_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"start_date": None},
            format="json",
        )
        self.assertEqual(clear_res.status_code, status.HTTP_200_OK)
        self.assertIsNone(clear_res.data["start_date"])
        days_after_clear = {d["id"]: d for d in clear_res.data["days"]}
        self.assertEqual(days_after_clear[day1_id]["shoot_date"], "2026-12-26")
        self.assertIsNone(days_after_clear[day2_id]["shoot_date"])

        # 7. Listed summary includes start_date
        listed = self.client.get(self._schedules_url(self.leo.id)).data
        summary_map = {item["id"]: item for item in listed["schedules"]}
        self.assertIn("start_date", summary_map[sid])
        self.assertIsNone(summary_map[sid]["start_date"])

        # 8. Invalid date rejected; Accountant blocked from updating start_date
        bad_date = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"start_date": "25-12-2026"},
            format="json",
        )
        self.assertEqual(bad_date.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.force_authenticate(self.accountant)
        acct_patch = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"start_date": "2027-01-10"},
            format="json",
        )
        self.assertEqual(acct_patch.status_code, status.HTTP_403_FORBIDDEN)

    def test_copied_zero_value_and_valued_items_create_revisions_update_and_recover(self):
        """
        Regression test for _copy_day_structure():
        1. Copying an item with amounts (include_amounts=True) records ITEM_CREATED revision.
        2. Copying a zero-value item (include_amounts=False) also records ITEM_CREATED revision
           with new_amount=0.00 and full component snapshots.
        3. Updating a copied zero-value item records ITEM_UPDATED from 0.00 -> new amount.
        4. Deleting copied items recovers original_estimate from revision history cleanly.
        """
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Copy Revisions Sked", "planned_days_count": 1},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]

        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        self.client.put(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/estimate/"
            ),
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Copied Kit",
                                "calculation_mode": "MULTI_COMPONENT",
                                "base_mode": "FIXED",
                                "fixed_amount": "15000.00",
                                "components": [
                                    {
                                        "component_type": "CONVEYANCE",
                                        "label": "Van",
                                        "amount": "1200.00",
                                    }
                                ],
                            }
                        ],
                    }
                ]
            },
            format="json",
        )

        # 1. Copy with include_amounts=True -> Day 2
        ext_with_amt = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {
                "count": 1,
                "copy_structure_from_day_id": d1_id,
                "include_amounts": True,
            },
            format="json",
        )
        self.assertEqual(ext_with_amt.status_code, status.HTTP_201_CREATED)
        d2_id = ext_with_amt.data[0]["id"]
        d2_dd_id = ext_with_amt.data[0]["departments"][0]["id"]
        d2_est = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d2_id}/departments/{d2_dd_id}/estimate/"
            )
        ).data
        d2_item_id = d2_est["subcategories"][0]["items"][0]["id"]
        d2_create_rev = ScheduleEstimateRevision.objects.get(
            estimate_item_id=d2_item_id,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
        )
        self.assertEqual(d2_create_rev.new_amount, Decimal("16200.00"))
        self.assertEqual(len(d2_create_rev.new_state["components"]), 1)

        # 2. Copy with include_amounts=False -> Day 3 (zero-value copied item)
        ext_zero = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {
                "count": 1,
                "copy_structure_from_day_id": d1_id,
                "include_amounts": False,
            },
            format="json",
        )
        self.assertEqual(ext_zero.status_code, status.HTTP_201_CREATED)
        d3_id = ext_zero.data[0]["id"]
        d3_dd_id = ext_zero.data[0]["departments"][0]["id"]
        d3_est = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d3_id}/departments/{d3_dd_id}/estimate/"
            )
        ).data
        d3_item_id = d3_est["subcategories"][0]["items"][0]["id"]

        d3_create_rev = ScheduleEstimateRevision.objects.get(
            estimate_item_id=d3_item_id,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
        )
        self.assertEqual(d3_create_rev.revision_number, 1)
        self.assertEqual(d3_create_rev.new_amount, Decimal("0.00"))
        self.assertEqual(d3_create_rev.new_state["estimated_amount"], "0.00")
        self.assertEqual(d3_create_rev.new_state["components"][0]["amount"], "0.00")

        # 3. Update copied zero-value item on Day 3
        upd = self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d3_id}/departments/{d3_dd_id}/items/{d3_item_id}/"
            ),
            {
                "fixed_amount": "5000.00",
                "components": [
                    {
                        "component_type": "CONVEYANCE",
                        "label": "Van",
                        "amount": "500.00",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(upd.status_code, status.HTTP_200_OK)
        d3_upd_rev = ScheduleEstimateRevision.objects.get(
            estimate_item_id=d3_item_id,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
        )
        self.assertEqual(d3_upd_rev.revision_number, 2)
        self.assertEqual(d3_upd_rev.previous_amount, Decimal("0.00"))
        self.assertEqual(d3_upd_rev.new_amount, Decimal("5500.00"))

        # 4. Delete both copied items (Day 2 = 16200 original, Day 3 = 0.00 original)
        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d2_id}/departments/{d2_dd_id}/items/{d2_item_id}/"
                )
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d3_id}/departments/{d3_dd_id}/items/{d3_item_id}/"
                )
            ).status_code,
            status.HTTP_200_OK,
        )

        summary = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertFalse(summary["summary"]["has_ambiguous_history"])
        # Original: Day 1 active (16,200) + Day 2 deleted copy (16,200) + Day 3 deleted zero-copy (0) = 32,400
        self.assertEqual(
            Decimal(str(summary["summary"]["original_estimate"])),
            Decimal("32400.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["revised_estimate"])),
            Decimal("16200.00"),
        )


class ShootingInfoTest(ScheduleModuleAPITestBase):
    def test_optional_shooting_info_has_zero_financial_effect(self):
        self.client.force_authenticate(self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        day1_id = sched["days"][0]["id"]

        res = self.client.put(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/shooting-info/"),
            {
                "call_sheet": {"call_time_label": "06:00 AM - 06:00 PM", "remarks": "Early call"},
                "locations": [{"location_name": "AVM Studio Floor 2"}],
                "scenes": [
                    {
                        "scene_number": "12A",
                        "location_name": "AVM Studio Floor 2",
                        "time_of_day": "DAY",
                        "scene_description": "Hero entry",
                    }
                ],
                "artists": [{"artist_name": "Vijay", "character_name": "Leo"}],
                "equipment_requirements": [
                    {"equipment_type": "CAMERA", "equipment_name": "Arri Alexa Mini", "quantity": 2}
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(res.data["daily_estimated_total"]), Decimal("0.00"))
        self.assertEqual(res.data["shooting_info"]["call_sheet"]["call_time_label"], "06:00 AM - 06:00 PM")
        self.assertEqual(len(res.data["shooting_info"]["scenes"]), 1)
        self.assertEqual(len(res.data["shooting_info"]["artists"]), 1)
        self.assertEqual(len(res.data["shooting_info"]["equipment_requirements"]), 1)


class DepartmentAndCustomSubcategoryTest(ScheduleModuleAPITestBase):
    def test_option_a_department_rules_and_budget_untouched(self):
        self.client.force_authenticate(self.manager)
        sched1 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 3},
            format="json",
        ).data
        sid = sched1["id"]
        day1_id = sched1["days"][0]["id"]
        day2_id = sched1["days"][1]["id"]

        # Built-in ProductionCustomDepartment works
        r_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        )
        self.assertEqual(r_cam.status_code, status.HTTP_201_CREATED)

        # Custom ProductionCustomDepartment (Drone Unit) works, returns no built-in templates
        r_drone = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": self.leo_drone_dept.id},
            format="json",
        )
        self.assertEqual(r_drone.status_code, status.HTTP_201_CREATED)
        self.assertTrue(r_drone.data["is_custom"])
        self.assertEqual(r_drone.data["available_subcategory_templates"], [])

        # Built-in subcategory template rejected on custom dept
        r_bad_sub = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{day1_id}/departments/{r_drone.data['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        )
        self.assertEqual(r_bad_sub.status_code, status.HTTP_400_BAD_REQUEST)

        # Wrong department template rejected on Camera
        r_wrong_tmpl = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{day1_id}/departments/{r_cam.data['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.light_hire_tmpl.id},
            format="json",
        )
        self.assertEqual(r_wrong_tmpl.status_code, status.HTTP_400_BAD_REQUEST)

        # Duplicate dept on same day rejected
        r_dup_dept = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        )
        self.assertEqual(r_dup_dept.status_code, status.HTTP_400_BAD_REQUEST)

        # Same dept allowed on Day 2
        r_day2_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        )
        self.assertEqual(r_day2_cam.status_code, status.HTTP_201_CREATED)

        # Inactive or cross-production ProductionCustomDepartment rejected
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
                {"production_department_id": self.leo_inactive_dept.id},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
                {"production_department_id": self.vikram_camera_dept.id},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_reusable_production_custom_subcategory_workflow(self):
        self.client.force_authenticate(self.manager)
        sched1 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 3},
            format="json",
        ).data
        sched2 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 2", "planned_days_count": 2},
            format="json",
        ).data
        vik_sched = self.client.post(
            self._schedules_url(self.vikram.id),
            {"name": "Schedule 1", "planned_days_count": 2},
            format="json",
        ).data

        s1_d1 = sched1["days"][0]["id"]
        s1_d2 = sched1["days"][1]["id"]
        s2_d1 = sched2["days"][0]["id"]
        v_d1 = vik_sched["days"][0]["id"]

        dd_s1_d1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sched1['id']}/days/{s1_d1}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        dd_s1_d2 = self.client.post(
            self._schedules_url(self.leo.id, f"{sched1['id']}/days/{s1_d2}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        dd_s2_d1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sched2['id']}/days/{s2_d1}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        dd_vik = self.client.post(
            self._schedules_url(self.vikram.id, f"{vik_sched['id']}/days/{v_d1}/departments/"),
            {"production_department_id": self.vikram_camera_dept.id},
            format="json",
        ).data

        # 1. Create custom subcategory "Special Camera Rig" via Screen 4 Day 1
        save_d1 = self.client.put(
            self._schedules_url(
                self.leo.id, f"{sched1['id']}/days/{s1_d1}/departments/{dd_s1_d1['id']}/estimate/"
            ),
            {
                "subcategories": [
                    {
                        "name": "Special Camera Rig",
                        "items": [
                            {
                                "item_name": "Special Rig Rental",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "8000.00",
                            }
                        ],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(save_d1.status_code, status.HTTP_200_OK)
        custom_sub_id = save_d1.data["subcategories"][0]["custom_subcategory_id"]
        self.assertIsNotNone(custom_sub_id)
        self.assertEqual(Decimal(save_d1.data["department_total"]), Decimal("8000.00"))

        # Saved once in LEO's production custom subcategory library under Option A identity
        self.assertEqual(
            ScheduleCustomSubcategory.objects.filter(
                production=self.leo, production_department=self.leo_camera_dept
            ).count(),
            1,
        )

        # 2. Visible as available choice in Schedule 1 Day 2 and Schedule 2 Day 1, NOT auto-added!
        est_s1_d2 = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sched1['id']}/days/{s1_d2}/departments/{dd_s1_d2['id']}/estimate/"
            )
        ).data
        self.assertEqual(est_s1_d2["subcategories"], [])
        self.assertEqual(
            [c["name"] for c in est_s1_d2["available_custom_subcategories"]],
            ["Special Camera Rig"],
        )

        est_s2_d1 = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sched2['id']}/days/{s2_d1}/departments/{dd_s2_d1['id']}/estimate/"
            )
        ).data
        self.assertEqual(est_s2_d1["subcategories"], [])
        self.assertEqual(
            [c["id"] for c in est_s2_d1["available_custom_subcategories"]],
            [custom_sub_id],
        )

        # 3. Invisible in another production (VIKRAM)
        est_vik = self.client.get(
            self._schedules_url(
                self.vikram.id, f"{vik_sched['id']}/days/{v_d1}/departments/{dd_vik['id']}/estimate/"
            )
        ).data
        self.assertEqual(est_vik["available_custom_subcategories"], [])

        # 4. Select the reusable custom subcategory on Schedule 2 Day 1 with independent amount
        add_s2_d1 = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sched2['id']}/days/{s2_d1}/departments/{dd_s2_d1['id']}/subcategories/",
            ),
            {"custom_subcategory_id": custom_sub_id},
            format="json",
        )
        self.assertEqual(add_s2_d1.status_code, status.HTTP_201_CREATED)
        s2_sub_id = add_s2_d1.data["id"]

        self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sched2['id']}/days/{s2_d1}/departments/{dd_s2_d1['id']}/subcategories/{s2_sub_id}/items/",
            ),
            {
                "item_name": "Special Rig Day 2",
                "calculation_mode": "FIXED",
                "fixed_amount": "15000.00",
            },
            format="json",
        )
        d1_after = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sched1['id']}/days/{s1_d1}/departments/{dd_s1_d1['id']}/estimate/"
            )
        ).data
        s2_after = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sched2['id']}/days/{s2_d1}/departments/{dd_s2_d1['id']}/estimate/"
            )
        ).data
        self.assertEqual(Decimal(d1_after["department_total"]), Decimal("8000.00"))
        self.assertEqual(Decimal(s2_after["department_total"]), Decimal("15000.00"))

        # 5. Reject duplicate CI custom subcategory & built-in collision; verify Budget untouched
        dup_custom = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "production_department_id": self.leo_camera_dept.id,
                "name": "special camera rig",
            },
            format="json",
        )
        self.assertEqual(dup_custom.status_code, status.HTTP_400_BAD_REQUEST)

        collide_builtin = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "production_department_id": self.leo_camera_dept.id,
                "name": "Camera Hire",
            },
            format="json",
        )
        self.assertEqual(collide_builtin.status_code, status.HTTP_400_BAD_REQUEST)

        # Cannot delete custom subcategory while used
        in_use_del = self.client.delete(
            self._schedules_url(self.leo.id, f"custom-subcategories/{custom_sub_id}/")
        )
        self.assertEqual(in_use_del.status_code, status.HTTP_400_BAD_REQUEST)

        # Budget allocation remains completely unchanged
        self.leo_camera_budget.refresh_from_db()
        self.assertEqual(self.leo_camera_budget.allocated_amount, Decimal("1000000.00"))

    def test_inactive_custom_department_blocked_for_new_schedule_ops_but_history_readable(
        self,
    ):
        self.client.force_authenticate(self.owner)

        # 1. Create custom department directly via Schedule API (no DepartmentBudget row created)
        custom_resp = self.client.post(
            self._schedules_url(self.leo.id, "departments/"),
            {"name": "Aerial Rig"},
            format="json",
        )
        self.assertEqual(custom_resp.status_code, status.HTTP_201_CREATED)
        aerial_cd_id = custom_resp.data["production_department_id"]

        # 2. Record historical Schedule usage (Day 1 department + item, custom subcategory, shared cost)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Inactive Custom Guard Schedule", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        day1_id = sched["days"][0]["id"]
        day2_id = sched["days"][1]["id"]

        hist_dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": aerial_cd_id},
            format="json",
        )
        self.assertEqual(hist_dd.status_code, status.HTTP_201_CREATED)
        hist_dd_id = hist_dd.data["id"]

        hist_sub = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/subcategories/",
            ),
            {"name": "Historical Cable Cam"},
            format="json",
        )
        self.assertEqual(hist_sub.status_code, status.HTTP_201_CREATED)
        hist_sub_id = hist_sub.data["id"]

        hist_item = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/subcategories/{hist_sub_id}/items/",
            ),
            {
                "item_name": "Historical Rig Package",
                "calculation_mode": "FIXED",
                "fixed_amount": "12000.00",
            },
            format="json",
        )
        self.assertEqual(hist_item.status_code, status.HTTP_201_CREATED)

        hist_shared = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "production_department_id": aerial_cd_id,
                "custom_subcategory_name": "Historical Generator",
                "title": "Historical Shared Rig",
                "total_amount": "4000.00",
                "allocations": [
                    {"shooting_day_id": day1_id, "allocated_amount": "4000.00"}
                ],
            },
            format="json",
        )
        self.assertEqual(hist_shared.status_code, status.HTTP_201_CREATED)

        cam_dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        )
        self.assertEqual(cam_dd.status_code, status.HTTP_201_CREATED)
        inactive_csub = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "production_department_id": aerial_cd_id,
                "name": "Retired Aerial Subcat",
            },
            format="json",
        )
        self.assertEqual(inactive_csub.status_code, status.HTTP_201_CREATED)
        inactive_csub_id = inactive_csub.data["id"]
        self.assertEqual(
            self.client.patch(
                self._schedules_url(
                    self.leo.id, f"custom-subcategories/{inactive_csub_id}/"
                ),
                {"is_active": False},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )

        # 3. Deactivate custom department via Budget custom-departments endpoint
        deact = self.client.delete(
            f"/api/productions/{self.leo.id}/budgets/custom-departments/{aerial_cd_id}/"
        )
        self.assertEqual(deact.status_code, status.HTTP_200_OK)
        self.assertFalse(deact.data["is_department_active"])

        # 4. Excluded from available Schedule departments
        avail_after_deact = self.client.get(
            self._schedules_url(self.leo.id, "departments/")
        )
        self.assertEqual(avail_after_deact.status_code, status.HTTP_200_OK)
        self.assertNotIn(
            aerial_cd_id,
            [d["production_department_id"] for d in avail_after_deact.data],
        )

        # 5. Rejected for all Schedule write operations
        add_day2 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/departments/"),
            {"production_department_id": aerial_cd_id},
            format="json",
        )
        self.assertEqual(add_day2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(add_day2.data))

        est_put = self.client.put(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/estimate/",
            ),
            {
                "subcategories": [
                    {
                        "name": "Blocked Replacement Subcat",
                        "items": [
                            {
                                "item_name": "Blocked Item",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "5000.00",
                            }
                        ],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(est_put.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(est_put.data))

        add_sub_existing = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/subcategories/",
            ),
            {"name": "Blocked Extra Subcat"},
            format="json",
        )
        self.assertEqual(add_sub_existing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(add_sub_existing.data))

        add_item_existing = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/subcategories/{hist_sub_id}/items/",
            ),
            {
                "item_name": "Blocked Extra Item",
                "calculation_mode": "FIXED",
                "fixed_amount": "3000.00",
            },
            format="json",
        )
        self.assertEqual(add_item_existing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(add_item_existing.data))

        react_csub = self.client.patch(
            self._schedules_url(
                self.leo.id, f"custom-subcategories/{inactive_csub_id}/"
            ),
            {"is_active": True},
            format="json",
        )
        self.assertEqual(react_csub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(react_csub.data))

        ext_resp = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {
                "count": 1,
                "copy_structure_from_day_id": day1_id,
                "include_amounts": False,
            },
            format="json",
        )
        self.assertEqual(ext_resp.status_code, status.HTTP_201_CREATED)
        copied_prod_dept_ids = [
            d["production_department_id"] for d in ext_resp.data[0]["departments"]
        ]
        self.assertIn(self.leo_camera_dept.id, copied_prod_dept_ids)
        self.assertNotIn(aerial_cd_id, copied_prod_dept_ids)

        new_csub = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "production_department_id": aerial_cd_id,
                "name": "Blocked New Subcat",
            },
            format="json",
        )
        self.assertEqual(new_csub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(new_csub.data))

        new_shared = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "production_department_id": aerial_cd_id,
                "custom_subcategory_name": "Blocked Shared Sub",
                "title": "Blocked Shared Cost",
                "total_amount": "5000.00",
                "allocations": [
                    {"shooting_day_id": day2_id, "allocated_amount": "5000.00"}
                ],
            },
            format="json",
        )
        self.assertEqual(new_shared.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(new_shared.data))

        # 6. Historical Schedule records remain completely readable & intact
        sched_read = self.client.get(self._schedules_url(self.leo.id, f"{sid}/"))
        self.assertEqual(sched_read.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Decimal(sched_read.data["estimated_total"]), Decimal("16000.00")
        )
        day_dept_read = self.client.get(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/estimate/",
            )
        )
        self.assertEqual(day_dept_read.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Decimal(day_dept_read.data["department_total"]), Decimal("16000.00")
        )
        summary_read = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        )
        self.assertEqual(summary_read.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Decimal(summary_read.data["summary"]["original_estimate"]),
            Decimal("16000.00"),
        )

        # 7. Restoring the custom department restores Schedule availability and write operations
        restored = self.client.post(
            f"/api/productions/{self.leo.id}/budgets/custom-departments/{aerial_cd_id}/restore/"
        )
        self.assertEqual(restored.status_code, status.HTTP_200_OK)
        self.assertTrue(restored.data["is_department_active"])

        avail_after_restore = self.client.get(
            self._schedules_url(self.leo.id, "departments/")
        )
        self.assertEqual(avail_after_restore.status_code, status.HTTP_200_OK)
        self.assertIn(
            aerial_cd_id,
            [d["production_department_id"] for d in avail_after_restore.data],
        )

        add_day2_ok = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/departments/"),
            {"production_department_id": aerial_cd_id},
            format="json",
        )
        self.assertEqual(add_day2_ok.status_code, status.HTTP_201_CREATED)


class EstimateCalculationAndTotalsTest(ScheduleModuleAPITestBase):
    def test_all_six_calculation_modes_and_validations(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        d1 = sched["days"][0]["id"]

        dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data

        res = self.client.put(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1}/departments/{dd['id']}/estimate/"
            ),
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Fixed Deal",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "5000.00",
                            },
                            {
                                "item_name": "Cooke S7/i",
                                "calculation_mode": "QUANTITY_RATE",
                                "quantity": "2",
                                "unit": "Nos",
                                "rate": "8000.00",
                            },
                            {
                                "item_name": "Alexa Mini",
                                "calculation_mode": "DAYS_RATE",
                                "quantity": "1.5",
                                "unit": "Day",
                                "rate": "20000.00",
                            },
                        ],
                    },
                    {
                        "subcategory_template_id": self.cam_batta_tmpl.id,
                        "items": [
                            {
                                "item_name": "OT Hours",
                                "calculation_mode": "HOURS_RATE",
                                "quantity": "4",
                                "unit": "Hour",
                                "rate": "500.00",
                            },
                            {
                                "item_name": "Focus Puller",
                                "calculation_mode": "CALL_SHEET_RATE",
                                "quantity": "2",
                                "unit": "Call Sheet",
                                "rate": "3000.00",
                            },
                            {
                                "item_name": "DOP Full Package",
                                "calculation_mode": "MULTI_COMPONENT",
                                "base_mode": "CALL_SHEET_RATE",
                                "quantity": "1",
                                "rate": "10000.00",
                                "components": [
                                    {
                                        "component_type": "CONVEYANCE",
                                        "label": "Conveyance",
                                        "amount": "500.00",
                                    },
                                    {
                                        "component_type": "BREAKFAST",
                                        "label": "Breakfast",
                                        "amount": "200.00",
                                    },
                                    {
                                        "component_type": "LUNCH",
                                        "label": "Lunch",
                                        "amount": "350.00",
                                    },
                                ],
                            },
                        ],
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(res.data["subcategories"][0]["subtotal"]), Decimal("51000.00"))
        self.assertEqual(Decimal(res.data["subcategories"][1]["subtotal"]), Decimal("19050.00"))
        self.assertEqual(Decimal(res.data["department_total"]), Decimal("70050.00"))
        self.assertEqual(Decimal(res.data["day_total"]), Decimal("70050.00"))

        # Partial PATCH merges missing fields cleanly
        item_id = res.data["subcategories"][0]["items"][0]["id"]
        patch_res = self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1}/departments/{dd['id']}/items/{item_id}/"
            ),
            {"fixed_amount": "6500.00", "reason": "Negotiated adjustment"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(patch_res.data["department_total"]), Decimal("71550.00"))

        # Reject invalid inputs: negative fixed_amount, negative component amount, non-multi components
        sub0_id = res.data["subcategories"][0]["id"]
        items_url = self._schedules_url(
            self.leo.id,
            f"{sid}/days/{d1}/departments/{dd['id']}/subcategories/{sub0_id}/items/",
        )
        bad_neg = self.client.post(
            items_url,
            {
                "item_name": "Bad Neg",
                "calculation_mode": "FIXED",
                "fixed_amount": "-10.00",
            },
            format="json",
        )
        self.assertEqual(bad_neg.status_code, status.HTTP_400_BAD_REQUEST)

        bad_comp_neg = self.client.post(
            items_url,
            {
                "item_name": "Bad Comp Neg",
                "calculation_mode": "MULTI_COMPONENT",
                "base_mode": "FIXED",
                "fixed_amount": "1000.00",
                "components": [
                    {
                        "component_type": "OTHER",
                        "label": "Fee",
                        "amount": "-50.00",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(bad_comp_neg.status_code, status.HTTP_400_BAD_REQUEST)

    def test_db_uniqueness_constraints_protect_concurrency(self):
        s1 = Schedule.objects.create(production=self.leo, schedule_number=1, name="Sked 1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Schedule.objects.bulk_create(
                [Schedule(production=self.leo, schedule_number=1, name="Sked Dup")]
            )

        ShootingDay.objects.create(schedule=s1, day_number=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ShootingDay.objects.bulk_create(
                [ShootingDay(schedule=s1, day_number=1)]
            )


class SharedCostTest(ScheduleModuleAPITestBase):
    def test_equal_and_custom_shared_costs_prevent_double_counting(self):
        self.client.force_authenticate(self.owner)
        sched1 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 4},
            format="json",
        ).data
        sched2 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 2", "planned_days_count": 2},
            format="json",
        ).data

        sid = sched1["id"]
        d1, d2, d3, d4 = [d["id"] for d in sched1["days"]]

        # Create EQUAL_SPLIT across 3 days with remainder: 100.00 -> 33.33, 33.33, 33.34
        sc_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Camera Generator Rental",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "total_amount": "100.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [d1, d2, d3],
            },
            format="json",
        )
        self.assertEqual(sc_res.status_code, status.HTTP_201_CREATED)
        allocs = [Decimal(a["allocated_amount"]) for a in sc_res.data["allocations"]]
        self.assertEqual(allocs, [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")])
        self.assertEqual(sum(allocs), Decimal("100.00"))

        detail = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(Decimal(detail["estimated_total"]), Decimal("100.00"))

        # Linked estimate item cannot be mutated directly
        day1_detail = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/")
        ).data
        day1_cam_dd_id = day1_detail["departments"][0]["id"]
        linked_item_id = sc_res.data["allocations"][0]["estimate_item_id"]
        locked_patch = self.client.patch(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1}/departments/{day1_cam_dd_id}/items/{linked_item_id}/",
            ),
            {"fixed_amount": "999.00"},
            format="json",
        )
        self.assertEqual(locked_patch.status_code, status.HTTP_400_BAD_REQUEST)

        # CUSTOM split with missing or negative allocated_amount rejected at serializer validation
        sc_id = sc_res.data["id"]
        missing_amt = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "30000.00",
                "allocation_method": "CUSTOM",
                "allocations": [{"shooting_day_id": d1}],
            },
            format="json",
        )
        self.assertEqual(missing_amt.status_code, status.HTTP_400_BAD_REQUEST)

        neg_amt = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "30000.00",
                "allocation_method": "CUSTOM",
                "allocations": [{"shooting_day_id": d1, "allocated_amount": "-10.00"}],
            },
            format="json",
        )
        self.assertEqual(neg_amt.status_code, status.HTTP_400_BAD_REQUEST)

        # Cross-schedule shooting day rejected
        s2_d1 = sched2["days"][0]["id"]
        cross_sched = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Cross Schedule Attempt",
                "production_department_id": self.leo_lighting_dept.id,
                "subcategory_template_id": self.light_hire_tmpl.id,
                "total_amount": "5000.00",
                "shooting_day_ids": [d4, s2_d1],
            },
            format="json",
        )
        self.assertEqual(cross_sched.status_code, status.HTTP_400_BAD_REQUEST)

        # Delete shared cost restores total back to 0
        self.assertEqual(
            self.client.delete(
                self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/")
            ).status_code,
            status.HTTP_204_NO_CONTENT,
        )
        self.assertEqual(
            Decimal(self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data["estimated_total"]),
            Decimal("0.00"),
        )

    def test_shared_cost_reduction_rebalancing_department_change_and_revisions(self):
        """
        Regression test for update_shared_cost():
        - Reducing total while retaining all shooting days.
        - Reducing total while removing a shooting day.
        - Rebalancing CUSTOM allocations & rejecting sums exceeding total.
        - Changing department while supplying a new allocation structure.
        - Estimate totals and revision history remain consistent throughout.
        """
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Shared Cost Reduction Sked", "planned_days_count": 3},
            format="json",
        ).data
        sid = sched["id"]
        d1, d2, d3 = [d["id"] for d in sched["days"]]

        created = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Grip Truck",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "allocation_method": "CUSTOM",
                "total_amount": "30000.00",
                "allocations": [
                    {"shooting_day_id": d1, "allocated_amount": "10000.00"},
                    {"shooting_day_id": d2, "allocated_amount": "10000.00"},
                    {"shooting_day_id": d3, "allocated_amount": "10000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        sc_id = created.data["id"]

        # Attempt allocation sum exceeding new reduced total -> rejected cleanly without corrupting state
        exceed = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "15000.00",
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": d1, "allocated_amount": "10000.00"},
                    {"shooting_day_id": d2, "allocated_amount": "8000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(exceed.status_code, status.HTTP_400_BAD_REQUEST)

        # 1. Reduce total while retaining all 3 days (EQUAL_SPLIT -> 6000 each)
        red_keep = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "18000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [d1, d2, d3],
            },
            format="json",
        )
        self.assertEqual(red_keep.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [Decimal(a["allocated_amount"]) for a in red_keep.data["allocations"]],
            [Decimal("6000.00"), Decimal("6000.00"), Decimal("6000.00")],
        )
        self.assertEqual(
            Decimal(self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data["estimated_total"]),
            Decimal("18000.00"),
        )

        # 2. Reduce total while removing Day 3 and rebalancing CUSTOM allocations across Day 1 & Day 2
        red_drop = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "12000.00",
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": d1, "allocated_amount": "9000.00"},
                    {"shooting_day_id": d2, "allocated_amount": "3000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(red_drop.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [a["shooting_day_id"] for a in red_drop.data["allocations"]],
            [d1, d2],
        )
        self.assertEqual(
            Decimal(self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data["estimated_total"]),
            Decimal("12000.00"),
        )

        # 3. Change department to Lighting (by department_template_id) with new allocation structure
        dept_swap = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "department_template_id": self.lighting_tmpl.id,
                "subcategory_template_id": self.light_hire_tmpl.id,
                "total_amount": "10000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [d2, d3],
            },
            format="json",
        )
        self.assertEqual(dept_swap.status_code, status.HTTP_200_OK)
        self.assertEqual(
            dept_swap.data["production_department_id"],
            self.leo_lighting_dept.id,
        )
        self.assertEqual(
            [a["shooting_day_id"] for a in dept_swap.data["allocations"]],
            [d2, d3],
        )
        self.assertEqual(
            Decimal(self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data["estimated_total"]),
            Decimal("10000.00"),
        )
        self.assertTrue(
            ScheduleEstimateRevision.objects.filter(
                schedule_id=sid,
                action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_REMOVED,
            ).exists()
        )
        self.assertTrue(
            ScheduleEstimateRevision.objects.filter(
                schedule_id=sid,
                action_type=ScheduleEstimateRevision.ActionType.SHARED_COST_ALLOCATED,
            ).exists()
        )

    def test_day_cancellation_blocked_while_shared_cost_allocated_then_allowed(self):
        """
        Regression test for DAY_HAS_SHARED_COST_ALLOCATIONS guard:
        - Reject cancelling a shooting day while active shared-cost allocations reference it.
        - Do not silently modify existing shared-cost allocations.
        - Allow cancellation after allocations are removed/redistributed.
        """
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Cancel Guard Sked", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        d1, d2 = [d["id"] for d in sched["days"]]

        sc = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Steadycam Package",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "total_amount": "10000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [d1, d2],
            },
            format="json",
        ).data
        sc_id = sc["id"]

        # Cancel Day 1 -> blocked cleanly
        blocked = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/"),
            {"status": "CANCELLED", "reason": "Rain"},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("DAY_HAS_SHARED_COST_ALLOCATIONS", str(blocked.data))

        # Verify shared-cost allocations remain untouched
        allocs_after = list(
            ScheduleSharedCostAllocation.objects.filter(shared_cost_id=sc_id).order_by(
                "shooting_day__day_number"
            )
        )
        self.assertEqual([a.shooting_day_id for a in allocs_after], [d1, d2])
        self.assertEqual(
            [a.allocated_amount for a in allocs_after],
            [Decimal("5000.00"), Decimal("5000.00")],
        )

        # Redistribute shared cost to Day 2 only
        redist = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [d2],
            },
            format="json",
        )
        self.assertEqual(redist.status_code, status.HTTP_200_OK)

        # Now cancelling Day 1 succeeds
        allowed = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/"),
            {"status": "CANCELLED", "reason": "Location rained out"},
            format="json",
        )
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)
        self.assertEqual(allowed.data["status"], "CANCELLED")


class RevisionAndEstimateSummaryTest(ScheduleModuleAPITestBase):
    def test_revision_immutability_snapshot_id_preserved_and_estimate_summary_only(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        d1 = sched["days"][0]["id"]
        dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data

        saved = self.client.put(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1}/departments/{dd['id']}/estimate/"
            ),
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Main Camera",
                                "calculation_mode": "DAYS_RATE",
                                "quantity": "1",
                                "rate": "60000.00",
                            }
                        ],
                    }
                ]
            },
            format="json",
        ).data
        item_id = saved["subcategories"][0]["items"][0]["id"]

        # Revise estimate from 60,000 -> 70,000
        self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1}/departments/{dd['id']}/items/{item_id}/"
            ),
            {"rate": "70000.00", "reason": "Additional monitor package"},
            format="json",
        )

        revs_res = self.client.get(self._schedules_url(self.leo.id, f"{sid}/revisions/"))
        self.assertEqual(revs_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(revs_res.data), 2)
        latest_rev = revs_res.data[0]
        self.assertEqual(latest_rev["action_type"], "ITEM_UPDATED")
        self.assertEqual(latest_rev["estimate_item_id"], item_id)
        self.assertEqual(latest_rev["estimate_item_id_snapshot"], item_id)
        self.assertEqual(Decimal(latest_rev["previous_amount"]), Decimal("60000.00"))
        self.assertEqual(Decimal(latest_rev["new_amount"]), Decimal("70000.00"))
        self.assertEqual(latest_rev["previous_state"]["rate"], "60000.00")

        # ORM revision immutability
        rev_obj = ScheduleEstimateRevision.objects.get(pk=latest_rev["id"])
        with self.assertRaises(DjangoValidationError):
            rev_obj.new_amount = Decimal("1.00")
            rev_obj.save()
        with self.assertRaises(DjangoValidationError):
            rev_obj.delete()

        # Estimate-only summary preserves original (60k) & revised (70k), zero actual-expense fields
        summary_res = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        )
        self.assertEqual(summary_res.status_code, status.HTTP_200_OK)
        self.assertNotIn("has_expense_module", summary_res.data)
        self.assertEqual(
            Decimal(summary_res.data["summary"]["original_estimate"]),
            Decimal("60000.00"),
        )
        self.assertEqual(
            Decimal(summary_res.data["summary"]["revised_estimate"]),
            Decimal("70000.00"),
        )
        for forbidden_key in (
            "actual_amount",
            "variance",
            "recording_status",
            "unplanned_expenses",
        ):
            self.assertNotIn(forbidden_key, summary_res.data["summary"])

        # Legacy comparison endpoint has been removed cleanly
        self.assertEqual(
            self.client.get(
                self._schedules_url(self.leo.id, f"{sid}/comparison/")
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Deleting the item sets estimate_item_id=None on revisions, but preserves
        # estimate_item_id_snapshot in both list and filtered /revisions/ API responses
        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1}/departments/{dd['id']}/items/{item_id}/"
                ),
                {"reason": "No longer needed"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        revs_after_del = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/revisions/?estimate_item_id={item_id}")
        )
        self.assertEqual(revs_after_del.status_code, status.HTTP_200_OK)
        self.assertEqual(len(revs_after_del.data), 3)
        for rev_entry in revs_after_del.data:
            self.assertIsNone(rev_entry["estimate_item_id"])
            self.assertEqual(rev_entry["estimate_item_id_snapshot"], item_id)


class PermissionsAndIsolationTest(ScheduleModuleAPITestBase):
    def test_role_permissions_cross_org_and_production_status_guards(self):
        # Unauthenticated
        self.assertEqual(
            self.client.get(self._schedules_url(self.leo.id)).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        # No org membership
        self.client.force_authenticate(self.no_org_user)
        self.assertEqual(
            self.client.get(self._schedules_url(self.leo.id)).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        # MEMBER denied Schedule module access
        self.client.force_authenticate(self.member)
        self.assertEqual(
            self.client.get(self._schedules_url(self.leo.id)).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Create schedule as Manager
        self.client.force_authenticate(self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Manager Schedule", "planned_days_count": 3},
            format="json",
        )
        self.assertEqual(sched.status_code, status.HTTP_201_CREATED)
        sid = sched.data["id"]

        # Accountant has read-only access
        self.client.force_authenticate(self.accountant)
        self.assertEqual(
            self.client.get(self._schedules_url(self.leo.id)).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id),
                {"name": "Accountant Try", "planned_days_count": 3},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Cross-org returns 404
        self.client.force_authenticate(self.outsider)
        self.assertEqual(
            self.client.get(self._schedules_url(self.leo.id)).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id),
                {"name": "Cross Org Try", "planned_days_count": 3},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Completed and Archived productions are read-only
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.client.get(self._schedules_url(self.completed_prod.id)).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.completed_prod.id),
                {"name": "Blocked Completed", "planned_days_count": 3},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.archived_prod.id),
                {"name": "Blocked Archived", "planned_days_count": 3},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )


class EstimateSubcategorySourceAndPUTReplacementTests(ScheduleModuleAPITestBase):
    def test_subcategory_source_validation_and_put_replacement_atomicity(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 3},
            format="json",
        ).data
        sid = sched["id"]
        d1 = sched["days"][0]["id"]

        dd_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        vik_cam_custom = self.client.post(
            self._schedules_url(self.vikram.id, "custom-subcategories/"),
            {"production_department_id": self.vikram_camera_dept.id, "name": "Vikram Rig"},
            format="json",
        ).data

        leo_custom_sub_1 = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {"production_department_id": self.leo_camera_dept.id, "name": "Special Rig A"},
            format="json",
        ).data
        leo_custom_sub_2 = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {"production_department_id": self.leo_camera_dept.id, "name": "Special Rig B"},
            format="json",
        ).data
        leo_light_custom = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {"production_department_id": self.leo_lighting_dept.id, "name": "Light Rig"},
            format="json",
        ).data

        url = self._schedules_url(
            self.leo.id, f"{sid}/days/{d1}/departments/{dd_cam['id']}/estimate/"
        )

        # Initial PUT with one built-in subcategory + one custom subcategory
        saved = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Alexa Mini LF",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "25000.00",
                            },
                            {
                                "item_name": "Cooke S7/i",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "15000.00",
                            },
                        ],
                    },
                    {
                        "custom_subcategory_id": leo_custom_sub_1["id"],
                        "items": [
                            {
                                "item_name": "Rig Base",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "8000.00",
                            }
                        ],
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(saved.status_code, status.HTTP_200_OK)
        builtin_sub_id = saved.data["subcategories"][0]["id"]
        custom_sub_row_id = saved.data["subcategories"][1]["id"]
        item1_id = saved.data["subcategories"][0]["items"][0]["id"]

        # 1. Valid update with matching source IDs
        valid_upd = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "id": item1_id,
                                "item_name": "Alexa Mini LF",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "26000.00",
                            },
                            {
                                "item_name": "Cooke S7/i",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "15000.00",
                            },
                        ],
                    },
                    {
                        "id": custom_sub_row_id,
                        "custom_subcategory_id": leo_custom_sub_1["id"],
                        "items": [
                            {
                                "item_name": "Rig Base",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "8000.00",
                            }
                        ],
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(valid_upd.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(valid_upd.data["department_total"]), Decimal("49000.00"))

        # 2. Reject source swaps, cross-department & cross-production sources
        for payload in (
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "subcategory_template_id": self.cam_batta_tmpl.id,
                        "items": [],
                    }
                ]
            },
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "custom_subcategory_id": leo_custom_sub_1["id"],
                        "items": [],
                    }
                ]
            },
            {
                "subcategories": [
                    {
                        "id": custom_sub_row_id,
                        "custom_subcategory_id": leo_custom_sub_2["id"],
                        "items": [],
                    }
                ]
            },
            {
                "subcategories": [
                    {
                        "id": custom_sub_row_id,
                        "subcategory_template_id": self.cam_batta_tmpl.id,
                        "items": [],
                    }
                ]
            },
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "subcategory_template_id": self.light_hire_tmpl.id,
                        "items": [],
                    }
                ]
            },
            {
                "subcategories": [
                    {
                        "id": custom_sub_row_id,
                        "custom_subcategory_id": leo_light_custom["id"],
                        "items": [],
                    }
                ]
            },
            {
                "subcategories": [
                    {
                        "id": custom_sub_row_id,
                        "custom_subcategory_id": vik_cam_custom["id"],
                        "items": [],
                    }
                ]
            },
        ):
            self.assertEqual(
                self.client.put(url, payload, format="json").status_code,
                status.HTTP_400_BAD_REQUEST,
            )

        # Failed validations did not delete any existing subcategories or items
        after_failures = self.client.get(url).data
        self.assertEqual(len(after_failures["subcategories"]), 2)
        self.assertEqual(Decimal(after_failures["department_total"]), Decimal("49000.00"))

        # Validation failure mid-payload rolls back atomically
        atomic_fail = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "items": [
                            {
                                "id": item1_id,
                                "item_name": "Alexa Mini LF",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "1000.00",
                            },
                            {
                                "item_name": "Bad Negative Item",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "-50.00",
                            },
                        ],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(atomic_fail.status_code, status.HTTP_400_BAD_REQUEST)
        after_atomic = self.client.get(url).data
        self.assertEqual(len(after_atomic["subcategories"]), 2)
        self.assertEqual(Decimal(after_atomic["department_total"]), Decimal("49000.00"))

        # Intentional PUT full-replacement removes omitted subcategory & item
        replaced = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "items": [
                            {
                                "id": item1_id,
                                "item_name": "Alexa Mini LF",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "26000.00",
                            }
                        ],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(replaced.status_code, status.HTTP_200_OK)
        self.assertEqual(len(replaced.data["subcategories"]), 1)
        self.assertEqual(len(replaced.data["subcategories"][0]["items"]), 1)
        self.assertEqual(Decimal(replaced.data["department_total"]), Decimal("26000.00"))
        self.assertTrue(
            ScheduleEstimateRevision.objects.filter(
                schedule_id=sid,
                action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            ).exists()
        )


class ShootingDayInProgressAndModelValidationTests(ScheduleModuleAPITestBase):
    def test_in_progress_shooting_day_status_workflow(self):
        self.client.force_authenticate(self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 3},
            format="json",
        ).data
        sid = sched["id"]
        d1, d2, d3 = [d["id"] for d in sched["days"]]

        res_ip = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/"),
            {"status": ShootingDay.Status.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(res_ip.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ip.data["status"], "IN_PROGRESS")

        res_comp = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{d2}/"),
            {"status": ShootingDay.Status.COMPLETED},
            format="json",
        )
        self.assertEqual(res_comp.status_code, status.HTTP_200_OK)
        self.assertEqual(res_comp.data["status"], "COMPLETED")

        dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        self.client.put(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1}/departments/{dd['id']}/estimate/"
            ),
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Camera Kit",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "32000.00",
                            }
                        ],
                    }
                ]
            },
            format="json",
        )
        sched_detail = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(
            [d["status"] for d in sched_detail["days"]],
            ["IN_PROGRESS", "COMPLETED", "PLANNED"],
        )
        self.assertEqual(Decimal(sched_detail["estimated_total"]), Decimal("32000.00"))

    def test_model_full_clean_enforces_production_and_department_ownership(self):
        sched = Schedule.objects.create(production=self.leo, schedule_number=1, name="Sked 1")
        day = ShootingDay.objects.create(schedule=sched, day_number=1)

        # Valid same-production ScheduleDayDepartment passes full_clean()
        valid_dd = ScheduleDayDepartment(
            shooting_day=day,
            production_department=self.leo_camera_dept,
            name="Camera",
        )
        valid_dd.full_clean()
        valid_dd.save()

        # Cross-production ProductionCustomDepartment rejected on ScheduleDayDepartment.full_clean()
        cross_prod_dd = ScheduleDayDepartment(
            shooting_day=day,
            production_department=self.vikram_camera_dept,
            name="Camera",
        )
        with self.assertRaises(DjangoValidationError):
            cross_prod_dd.full_clean()

        # Valid ScheduleSubcategory (built-in & custom) passes full_clean()
        valid_builtin_sub = ScheduleSubcategory(
            day_department=valid_dd,
            subcategory_template=self.cam_hire_tmpl,
            name="Camera Hire",
        )
        valid_builtin_sub.full_clean()

        leo_custom = ScheduleCustomSubcategory.objects.create(
            production=self.leo,
            production_department=self.leo_camera_dept,
            name="Special Lens",
        )
        valid_custom_sub = ScheduleSubcategory(
            day_department=valid_dd,
            custom_subcategory=leo_custom,
            name="Special Lens",
        )
        valid_custom_sub.full_clean()

        # Cross-department built-in template rejected by full_clean()
        wrong_dept_tmpl_sub = ScheduleSubcategory(
            day_department=valid_dd,
            subcategory_template=self.light_hire_tmpl,
            name="Light Hire",
        )
        with self.assertRaises(DjangoValidationError):
            wrong_dept_tmpl_sub.full_clean()

        # Template attached to custom department rejected by full_clean()
        custom_dd = ScheduleDayDepartment.objects.create(
            shooting_day=day,
            production_department=self.leo_drone_dept,
            name="Drone Unit",
        )
        tmpl_on_custom_dd = ScheduleSubcategory(
            day_department=custom_dd,
            subcategory_template=self.cam_hire_tmpl,
            name="Camera Hire",
        )
        with self.assertRaises(DjangoValidationError):
            tmpl_on_custom_dd.full_clean()

        # Cross-production & cross-department custom subcategory rejected by full_clean()
        vik_custom = ScheduleCustomSubcategory.objects.create(
            production=self.vikram,
            production_department=self.vikram_camera_dept,
            name="Vikram Custom",
        )
        cross_prod_custom_sub = ScheduleSubcategory(
            day_department=valid_dd,
            custom_subcategory=vik_custom,
            name="Vikram Custom",
        )
        with self.assertRaises(DjangoValidationError):
            cross_prod_custom_sub.full_clean()

        leo_light_custom = ScheduleCustomSubcategory.objects.create(
            production=self.leo,
            production_department=self.leo_lighting_dept,
            name="LEO Light Custom",
        )
        cross_dept_custom_sub = ScheduleSubcategory(
            day_department=valid_dd,
            custom_subcategory=leo_light_custom,
            name="LEO Light Custom",
        )
        with self.assertRaises(DjangoValidationError):
            cross_dept_custom_sub.full_clean()


class ScheduleEstimateSummaryRecoveryTests(ScheduleModuleAPITestBase):
    """
    Regression suite verifying Schedule Estimate Summary original vs revised
    estimate calculations across creations, updates, deletions, identical item names,
    legacy pre-0007 NULL snapshots, ambiguous histories, and shared costs.
    """

    def _create_schedule_with_camera_day1(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        return sid, d1_id, d2_id, dd1["id"]

    def _get_summary(self, sid):
        res = self.client.get(self._schedules_url(self.leo.id, f"{sid}/estimate-summary/"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        return res.data

    def _extract_item_id(self, estimate_payload, sub_id, index=-1):
        for sub in estimate_payload["subcategories"]:
            if sub["id"] == sub_id:
                return sub["items"][index]["id"]
        raise AssertionError(f"Subcategory {sub_id} not found in payload")

    def test_created_updated_deleted_and_totals_consistency(self):
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()

        rig_sub = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/"),
            {"name": "Special Camera Rig"},
            format="json",
        )
        self.assertEqual(rig_sub.status_code, status.HTTP_201_CREATED)
        rig_custom_sub_id = rig_sub.data["custom_subcategory_id"]

        saved = self.client.put(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/estimate/"),
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Camera Rental",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "30000.00",
                            }
                        ],
                    },
                    {
                        "subcategory_template_id": self.cam_batta_tmpl.id,
                        "items": [
                            {
                                "item_name": "Camera Crew Batta",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "5000.00",
                            }
                        ],
                    },
                    {
                        "id": rig_sub.data["id"],
                        "custom_subcategory_id": rig_custom_sub_id,
                        "items": [
                            {
                                "item_name": "Special Rig Rental",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "12000.00",
                            }
                        ],
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(saved.status_code, status.HTTP_200_OK)

        by_sub_item = {
            sub["name"]: sub["items"][0]["id"] for sub in saved.data["subcategories"]
        }
        rental_id = by_sub_item["Camera Hire"]
        batta_id = by_sub_item["Camera Batta"]

        # Update Camera Rental 30,000 -> 45,000 and delete Camera Crew Batta 5,000
        self.assertEqual(
            self.client.patch(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{rental_id}/"
                ),
                {"fixed_amount": "45000.00", "reason": "Upgraded package"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{batta_id}/"
                )
            ).status_code,
            status.HTTP_200_OK,
        )

        del_rev = ScheduleEstimateRevision.objects.get(
            estimate_item_id_snapshot=batta_id,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
        )
        self.assertIsNone(del_rev.estimate_item_id)

        comp = self._get_summary(sid)
        summary = comp["summary"]
        self.assertEqual(Decimal(str(summary["original_estimate"])), Decimal("47000.00"))
        self.assertEqual(Decimal(str(summary["revised_estimate"])), Decimal("57000.00"))
        self.assertFalse(summary["has_ambiguous_history"])
        self.assertEqual(summary["ambiguous_histories"], [])

        day1_row = next(d for d in comp["shooting_days"] if d["shooting_day_id"] == d1_id)
        self.assertEqual(Decimal(str(day1_row["original_estimate"])), Decimal("47000.00"))
        self.assertEqual(Decimal(str(day1_row["revised_estimate"])), Decimal("57000.00"))

        self.assertEqual(len(comp["departments"]), 1)
        cam_dept = comp["departments"][0]
        self.assertEqual(cam_dept["production_department_id"], self.leo_camera_dept.id)
        self.assertEqual(Decimal(str(cam_dept["original_estimate"])), Decimal("47000.00"))
        self.assertEqual(Decimal(str(cam_dept["revised_estimate"])), Decimal("57000.00"))

        sub_map = {s["name"]: s for s in cam_dept["subcategories"]}
        self.assertEqual(Decimal(str(sub_map["Camera Hire"]["original_estimate"])), Decimal("30000.00"))
        self.assertEqual(Decimal(str(sub_map["Camera Hire"]["revised_estimate"])), Decimal("45000.00"))
        self.assertEqual(Decimal(str(sub_map["Camera Batta"]["original_estimate"])), Decimal("5000.00"))
        self.assertEqual(Decimal(str(sub_map["Camera Batta"]["revised_estimate"])), Decimal("0.00"))
        self.assertTrue(sub_map["Camera Batta"]["items"][0]["is_deleted"])
        self.assertEqual(
            Decimal(str(sub_map["Special Camera Rig"]["original_estimate"])),
            Decimal("12000.00"),
        )
        self.assertEqual(
            Decimal(str(sub_map["Special Camera Rig"]["revised_estimate"])),
            Decimal("12000.00"),
        )

    def test_multiple_updates_before_deletion_recovers_initial_amount_only(self):
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()
        sub = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/"),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        )
        sub_id = sub.data["id"]
        item_res = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/{sub_id}/items/",
            ),
            {
                "item_name": "Steadicam Rig",
                "calculation_mode": "FIXED",
                "fixed_amount": "10000.00",
            },
            format="json",
        )
        item_id = self._extract_item_id(item_res.data, sub_id)

        self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item_id}/"
            ),
            {"fixed_amount": "14000.00"},
            format="json",
        )
        self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item_id}/"
            ),
            {"fixed_amount": "18000.00"},
            format="json",
        )
        self.client.delete(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item_id}/"
            )
        )

        comp = self._get_summary(sid)
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("0.00"))
        self.assertFalse(comp["summary"]["has_ambiguous_history"])

    def test_multiple_deleted_items_with_identical_names_post_0007_no_double_count(self):
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()
        sub = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/"),
            {"subcategory_template_id": self.cam_batta_tmpl.id},
            format="json",
        )
        sub_id = sub.data["id"]
        items_url = self._schedules_url(
            self.leo.id,
            f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/{sub_id}/items/",
        )
        r1 = self.client.post(
            items_url,
            {"item_name": "Assistant Batta", "calculation_mode": "FIXED", "fixed_amount": "3000.00"},
            format="json",
        )
        item1_id = self._extract_item_id(r1.data, sub_id, index=-1)

        r2 = self.client.post(
            items_url,
            {"item_name": "Assistant Batta", "calculation_mode": "FIXED", "fixed_amount": "4500.00"},
            format="json",
        )
        item2_id = self._extract_item_id(r2.data, sub_id, index=-1)

        r3 = self.client.post(
            items_url,
            {"item_name": "Assistant Batta", "calculation_mode": "FIXED", "fixed_amount": "2500.00"},
            format="json",
        )
        active_item_id = self._extract_item_id(r3.data, sub_id, index=-1)

        self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item1_id}/"
            ),
            {"fixed_amount": "3500.00"},
            format="json",
        )
        self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item2_id}/"
            ),
            {"fixed_amount": "6000.00"},
            format="json",
        )
        self.client.delete(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item1_id}/"
            )
        )
        self.client.delete(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item2_id}/"
            )
        )

        comp = self._get_summary(sid)
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("2500.00"))
        self.assertFalse(comp["summary"]["has_ambiguous_history"])
        items = comp["departments"][0]["subcategories"][0]["items"]
        self.assertEqual(len(items), 3)
        active_entries = [i for i in items if not i.get("is_deleted")]
        self.assertEqual(len(active_entries), 1)
        self.assertEqual(active_entries[0]["id"], active_item_id)

    def test_legacy_deleted_records_with_null_snapshot_multiple_updates_and_distinguishable_duplicates(self):
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()
        sched = Schedule.objects.get(pk=sid)
        day1 = ShootingDay.objects.get(pk=d1_id)
        dd1 = ScheduleDayDepartment.objects.get(pk=dd1_id)

        def _state(name, amount, notes=""):
            return {
                "item_name": name,
                "calculation_mode": "FIXED",
                "quantity": "1.00",
                "unit": "",
                "rate": "0.00",
                "fixed_amount": amount,
                "estimated_amount": amount,
                "original_estimated_amount": amount,
                "notes": notes,
            }

        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=sched,
            shooting_day=day1,
            day_department=dd1,
            estimate_item=None,
            estimate_item_id_snapshot=None,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="Legacy Rig",
            revision_number=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            previous_amount=None,
            new_amount=Decimal("7000.00"),
            previous_state=None,
            new_state=_state("Legacy Rig", "7000.00", "A"),
            changed_by=self.owner,
        )
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=sched,
            shooting_day=day1,
            day_department=dd1,
            estimate_item=None,
            estimate_item_id_snapshot=None,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="Legacy Rig",
            revision_number=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            previous_amount=Decimal("7000.00"),
            new_amount=Decimal("9000.00"),
            previous_state=_state("Legacy Rig", "7000.00", "A"),
            new_state=_state("Legacy Rig", "9000.00", "A"),
            changed_by=self.owner,
        )
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=sched,
            shooting_day=day1,
            day_department=dd1,
            estimate_item=None,
            estimate_item_id_snapshot=None,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="Legacy Rig",
            revision_number=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=Decimal("9000.00"),
            new_amount=None,
            previous_state=_state("Legacy Rig", "9000.00", "A"),
            new_state=None,
            changed_by=self.owner,
        )

        for label in ("Unit 1", "Unit 2"):
            ScheduleEstimateRevision.objects.create(
                production=self.leo,
                schedule=sched,
                shooting_day=day1,
                day_department=dd1,
                estimate_item=None,
                estimate_item_id_snapshot=None,
                department_name_snapshot="Camera",
                subcategory_name_snapshot="Camera Hire",
                item_name_snapshot="Focus Puller",
                revision_number=1,
                action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
                previous_amount=None,
                new_amount=Decimal("2000.00"),
                previous_state=None,
                new_state=_state("Focus Puller", "2000.00", label),
                changed_by=self.owner,
            )
        for label in ("Unit 1", "Unit 2"):
            ScheduleEstimateRevision.objects.create(
                production=self.leo,
                schedule=sched,
                shooting_day=day1,
                day_department=dd1,
                estimate_item=None,
                estimate_item_id_snapshot=None,
                department_name_snapshot="Camera",
                subcategory_name_snapshot="Camera Hire",
                item_name_snapshot="Focus Puller",
                revision_number=2,
                action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
                previous_amount=Decimal("2000.00"),
                new_amount=None,
                previous_state=_state("Focus Puller", "2000.00", label),
                new_state=None,
                changed_by=self.owner,
            )

        comp = self._get_summary(sid)
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("11000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("0.00"))
        self.assertFalse(comp["summary"]["has_ambiguous_history"])

    def test_ambiguous_legacy_revision_histories_are_excluded_and_reported(self):
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()
        sched = Schedule.objects.get(pk=sid)
        day1 = ShootingDay.objects.get(pk=d1_id)
        dd1 = ScheduleDayDepartment.objects.get(pk=dd1_id)

        identical_state = {
            "item_name": "Generic Lamp",
            "calculation_mode": "FIXED",
            "quantity": "1.00",
            "unit": "",
            "rate": "0.00",
            "fixed_amount": "4000.00",
            "estimated_amount": "4000.00",
            "original_estimated_amount": "4000.00",
            "notes": "",
        }
        for _ in range(2):
            ScheduleEstimateRevision.objects.create(
                production=self.leo,
                schedule=sched,
                shooting_day=day1,
                day_department=dd1,
                estimate_item=None,
                estimate_item_id_snapshot=None,
                department_name_snapshot="Camera",
                subcategory_name_snapshot="Camera Hire",
                item_name_snapshot="Generic Lamp",
                revision_number=1,
                action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
                previous_amount=None,
                new_amount=Decimal("4000.00"),
                previous_state=None,
                new_state=identical_state,
                changed_by=self.owner,
            )
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=sched,
            shooting_day=day1,
            day_department=dd1,
            estimate_item=None,
            estimate_item_id_snapshot=None,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Hire",
            item_name_snapshot="Generic Lamp",
            revision_number=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=Decimal("4000.00"),
            new_amount=None,
            previous_state=identical_state,
            new_state=None,
            changed_by=self.owner,
        )

        comp = self._get_summary(sid)
        self.assertTrue(comp["summary"]["has_ambiguous_history"])
        self.assertGreater(len(comp["summary"]["ambiguous_histories"]), 0)
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("0.00"))

    def test_shared_cost_creation_update_allocation_change_and_removal_no_double_count(self):
        sid, d1_id, d2_id, _ = self._create_schedule_with_camera_day1()

        sc = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Camera Crane Package",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "allocation_method": "EQUAL_SPLIT",
                "total_amount": "10000.00",
                "shooting_day_ids": [d1_id, d2_id],
            },
            format="json",
        )
        self.assertEqual(sc.status_code, status.HTTP_201_CREATED)
        sc_id = sc.data["id"]

        comp1 = self._get_summary(sid)
        self.assertEqual(Decimal(str(comp1["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp1["summary"]["revised_estimate"])), Decimal("10000.00"))

        upd = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "allocation_method": "CUSTOM",
                "total_amount": "14000.00",
                "allocations": [
                    {"shooting_day_id": d1_id, "allocated_amount": "14000.00"}
                ],
            },
            format="json",
        )
        self.assertEqual(upd.status_code, status.HTTP_200_OK)

        comp2 = self._get_summary(sid)
        self.assertEqual(Decimal(str(comp2["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp2["summary"]["revised_estimate"])), Decimal("14000.00"))
        self.assertFalse(comp2["summary"]["has_ambiguous_history"])

        rem = self.client.delete(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/")
        )
        self.assertEqual(rem.status_code, status.HTTP_204_NO_CONTENT)

        comp3 = self._get_summary(sid)
        self.assertEqual(Decimal(str(comp3["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp3["summary"]["revised_estimate"])), Decimal("0.00"))


class MalformedSnapshotHistoryRecoveryTests(ScheduleModuleAPITestBase):
    """
    Verify snapshot-based revision recovery validates complete item revision
    chains and marks malformed/inconsistent histories as ambiguous without
    corrupting valid items, shared costs, or schedule totals.
    """

    def _setup_valid_baseline(self):
        self.client.force_authenticate(self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Validation Schedule", "planned_days_count": 2},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        dd1_id = dd1["id"]

        saved = self.client.put(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/estimate/"),
            {
                "subcategories": [
                    {
                        "subcategory_template_id": self.cam_hire_tmpl.id,
                        "items": [
                            {
                                "item_name": "Valid Active Camera",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "20000.00",
                            },
                            {
                                "item_name": "Valid Deleted Lens",
                                "calculation_mode": "FIXED",
                                "fixed_amount": "8000.00",
                            },
                        ],
                    }
                ]
            },
            format="json",
        ).data
        items_by_name = {it["item_name"]: it["id"] for it in saved["subcategories"][0]["items"]}
        valid_del_id = items_by_name["Valid Deleted Lens"]

        self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{valid_del_id}/"
            ),
            {"fixed_amount": "11000.00"},
            format="json",
        )
        self.client.delete(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{valid_del_id}/"
            )
        )

        sc_resp = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Valid Shared Generator",
                "production_department_id": self.leo_lighting_dept.id,
                "subcategory_template_id": self.light_hire_tmpl.id,
                "allocation_method": "EQUAL_SPLIT",
                "total_amount": "10000.00",
                "shooting_day_ids": [d1_id, d2_id],
            },
            format="json",
        )
        self.assertEqual(sc_resp.status_code, status.HTTP_201_CREATED)

        return {
            "schedule": Schedule.objects.get(pk=sid),
            "day1": ShootingDay.objects.get(pk=d1_id),
            "dd1": ScheduleDayDepartment.objects.get(pk=dd1_id),
        }

    def _snapshot_state(self, name, amount, notes=""):
        return {
            "item_name": name,
            "group_label": "",
            "calculation_mode": "FIXED",
            "base_mode": None,
            "quantity": None,
            "unit": "Fixed",
            "rate": None,
            "fixed_amount": amount,
            "base_amount": amount,
            "components": [],
            "components_total": "0.00",
            "estimated_amount": amount,
            "notes": notes,
        }

    def _create_rev(
        self,
        ctx,
        *,
        snap_id,
        rev_num,
        action_type,
        prev_amt,
        new_amt,
        prev_state,
        new_state,
        item_name="Corrupt Rig",
    ):
        return ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=ctx["schedule"],
            shooting_day=ctx["day1"],
            day_department=ctx["dd1"],
            estimate_item=None,
            estimate_item_id_snapshot=snap_id,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot=item_name,
            revision_number=rev_num,
            action_type=action_type,
            previous_amount=prev_amt,
            new_amount=new_amt,
            previous_state=prev_state,
            new_state=new_state,
            changed_by=self.owner,
        )

    def _assert_malformed_isolated_and_baseline_intact(self, ctx, item_name="Corrupt Rig"):
        sid = ctx["schedule"].id
        res = self.client.get(self._schedules_url(self.leo.id, f"{sid}/estimate-summary/"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        comp = res.data

        summary = comp["summary"]
        self.assertTrue(summary["has_ambiguous_history"])
        self.assertGreater(len(summary["ambiguous_histories"]), 0)
        self.assertEqual(Decimal(str(summary["original_estimate"])), Decimal("38000.00"))
        self.assertEqual(Decimal(str(summary["revised_estimate"])), Decimal("30000.00"))

        all_item_names = [
            it["item_name"]
            for dept in comp["departments"]
            for sub in dept["subcategories"]
            for it in sub["items"]
        ]
        self.assertNotIn(item_name, all_item_names)
        self.assertIn("Valid Active Camera", all_item_names)
        self.assertIn("Valid Deleted Lens", all_item_names)
        self.assertIn("Valid Shared Generator", all_item_names)

    def test_missing_creation_revision_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        s7 = self._snapshot_state("Corrupt Rig", "7000.00")
        self._create_rev(
            ctx,
            snap_id=90001,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("7000.00"),
            prev_state=s5,
            new_state=s7,
        )
        self._create_rev(
            ctx,
            snap_id=90001,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("7000.00"),
            new_amt=None,
            prev_state=s7,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_duplicate_creation_revisions_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        s6 = self._snapshot_state("Corrupt Rig", "6000.00")
        self._create_rev(
            ctx,
            snap_id=90002,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90002,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("6000.00"),
            prev_state=None,
            new_state=s6,
        )
        self._create_rev(
            ctx,
            snap_id=90002,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("6000.00"),
            new_amt=None,
            prev_state=s6,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_missing_revision_number_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        self._create_rev(
            ctx,
            snap_id=90003,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90003,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=None,
            prev_state=s5,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_duplicate_revision_number_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        s7 = self._snapshot_state("Corrupt Rig", "7000.00")
        self._create_rev(
            ctx,
            snap_id=90004,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90004,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("7000.00"),
            prev_state=s5,
            new_state=s7,
        )
        self._create_rev(
            ctx,
            snap_id=90004,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("7000.00"),
            new_amt=None,
            prev_state=s7,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_incorrect_revision_chronology_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        s7 = self._snapshot_state("Corrupt Rig", "7000.00")
        self._create_rev(
            ctx,
            snap_id=90005,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("7000.00"),
            prev_state=s5,
            new_state=s7,
        )
        self._create_rev(
            ctx,
            snap_id=90005,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90005,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("7000.00"),
            new_amt=None,
            prev_state=s7,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_mismatched_previous_state_rejected(self):
        ctx = self._setup_valid_baseline()
        s5_orig = self._snapshot_state("Corrupt Rig", "5000.00", notes="Original")
        s5_tampered = self._snapshot_state("Corrupt Rig", "5000.00", notes="Tampered")
        s7 = self._snapshot_state("Corrupt Rig", "7000.00", notes="Updated")
        self._create_rev(
            ctx,
            snap_id=90006,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5_orig,
        )
        self._create_rev(
            ctx,
            snap_id=90006,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("7000.00"),
            prev_state=s5_tampered,
            new_state=s7,
        )
        self._create_rev(
            ctx,
            snap_id=90006,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("7000.00"),
            new_amt=None,
            prev_state=s7,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_mismatched_previous_amount_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        s7 = self._snapshot_state("Corrupt Rig", "7000.00")
        self._create_rev(
            ctx,
            snap_id=90007,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90007,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("7000.00"),
            prev_state=s5,
            new_state=s7,
        )
        self._create_rev(
            ctx,
            snap_id=90007,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("6500.00"),
            new_amt=None,
            prev_state=s7,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_duplicate_deletion_revision_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        self._create_rev(
            ctx,
            snap_id=90008,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90008,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=None,
            prev_state=s5,
            new_state=None,
        )
        self._create_rev(
            ctx,
            snap_id=90008,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=None,
            prev_state=s5,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_revision_after_deletion_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        s8 = self._snapshot_state("Corrupt Rig", "8000.00")
        self._create_rev(
            ctx,
            snap_id=90009,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90009,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=None,
            prev_state=s5,
            new_state=None,
        )
        self._create_rev(
            ctx,
            snap_id=90009,
            rev_num=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("8000.00"),
            prev_state=s5,
            new_state=s8,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_inconsistent_creation_amounts_rejected(self):
        ctx = self._setup_valid_baseline()
        s9 = self._snapshot_state("Corrupt Rig", "9000.00")
        self._create_rev(
            ctx,
            snap_id=90010,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s9,
        )
        self._create_rev(
            ctx,
            snap_id=90010,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=None,
            prev_state=s9,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_inconsistent_deletion_amounts_rejected(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Corrupt Rig", "5000.00")
        self._create_rev(
            ctx,
            snap_id=90011,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=s5,
        )
        self._create_rev(
            ctx,
            snap_id=90011,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=Decimal("5000.00"),
            prev_state=s5,
            new_state=None,
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_valid_snapshot_chain_starting_above_one_recovers_cleanly(self):
        ctx = self._setup_valid_baseline()
        s5 = self._snapshot_state("Valid NonOne Rig", "4000.00")
        s6 = self._snapshot_state("Valid NonOne Rig", "6500.00")
        self._create_rev(
            ctx,
            snap_id=90012,
            rev_num=5,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("4000.00"),
            prev_state=None,
            new_state=s5,
            item_name="Valid NonOne Rig",
        )
        self._create_rev(
            ctx,
            snap_id=90012,
            rev_num=6,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            prev_amt=Decimal("4000.00"),
            new_amt=Decimal("6500.00"),
            prev_state=s5,
            new_state=s6,
            item_name="Valid NonOne Rig",
        )
        self._create_rev(
            ctx,
            snap_id=90012,
            rev_num=7,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("6500.00"),
            new_amt=None,
            prev_state=s6,
            new_state=None,
            item_name="Valid NonOne Rig",
        )
        comp = self.client.get(
            self._schedules_url(self.leo.id, f"{ctx['schedule'].id}/estimate-summary/")
        ).data
        self.assertFalse(comp["summary"]["has_ambiguous_history"])
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("42000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("30000.00"))

    def test_invalid_decimal_precision_rejected(self):
        ctx = self._setup_valid_baseline()
        bad_state = self._snapshot_state("Bad Decimal Rig", "5000.005")
        self._create_rev(
            ctx,
            snap_id=90013,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=bad_state,
            item_name="Bad Decimal Rig",
        )
        self._create_rev(
            ctx,
            snap_id=90013,
            rev_num=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            prev_amt=Decimal("5000.00"),
            new_amt=None,
            prev_state=bad_state,
            new_state=None,
            item_name="Bad Decimal Rig",
        )
        self._assert_malformed_isolated_and_baseline_intact(
            ctx, item_name="Bad Decimal Rig"
        )

    def test_inconsistent_day_department_ids_rejected(self):
        ctx = self._setup_valid_baseline()
        lighting_dd1 = ScheduleDayDepartment.objects.get(
            shooting_day=ctx["day1"],
            production_department=self.leo_lighting_dept,
        )
        s5 = self._snapshot_state("CrossDept Rig", "5000.00")
        s7 = self._snapshot_state("CrossDept Rig", "7000.00")

        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=ctx["schedule"],
            shooting_day=ctx["day1"],
            day_department=ctx["dd1"],
            estimate_item=None,
            estimate_item_id_snapshot=90014,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="CrossDept Rig",
            revision_number=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            previous_amount=None,
            new_amount=Decimal("5000.00"),
            previous_state=None,
            new_state=s5,
            changed_by=self.owner,
        )
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=ctx["schedule"],
            shooting_day=ctx["day1"],
            day_department=lighting_dd1,
            estimate_item=None,
            estimate_item_id_snapshot=90014,
            department_name_snapshot="Lighting",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="CrossDept Rig",
            revision_number=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
            previous_amount=Decimal("5000.00"),
            new_amount=Decimal("7000.00"),
            previous_state=s5,
            new_state=s7,
            changed_by=self.owner,
        )
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=ctx["schedule"],
            shooting_day=ctx["day1"],
            day_department=ctx["dd1"],
            estimate_item=None,
            estimate_item_id_snapshot=90014,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="CrossDept Rig",
            revision_number=3,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=Decimal("7000.00"),
            new_amount=None,
            previous_state=s7,
            new_state=None,
            changed_by=self.owner,
        )

        # Valid nullable day_department_id chain recovers cleanly (1500.00)
        s_null_ok = self._snapshot_state("Valid Nullable Dept Rig", "1500.00")
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=ctx["schedule"],
            shooting_day=ctx["day1"],
            day_department=ctx["dd1"],
            estimate_item=None,
            estimate_item_id_snapshot=90015,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="Valid Nullable Dept Rig",
            revision_number=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            previous_amount=None,
            new_amount=Decimal("1500.00"),
            previous_state=None,
            new_state=s_null_ok,
            changed_by=self.owner,
        )
        ScheduleEstimateRevision.objects.create(
            production=self.leo,
            schedule=ctx["schedule"],
            shooting_day=ctx["day1"],
            day_department=None,
            estimate_item=None,
            estimate_item_id_snapshot=90015,
            department_name_snapshot="Camera",
            subcategory_name_snapshot="Camera Batta",
            item_name_snapshot="Valid Nullable Dept Rig",
            revision_number=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=Decimal("1500.00"),
            new_amount=None,
            previous_state=s_null_ok,
            new_state=None,
            changed_by=self.owner,
        )

        comp = self.client.get(
            self._schedules_url(self.leo.id, f"{ctx['schedule'].id}/estimate-summary/")
        ).data
        self.assertTrue(comp["summary"]["has_ambiguous_history"])
        self.assertTrue(
            any(
                "department" in entry["reason"].lower()
                for entry in comp["summary"]["ambiguous_histories"]
            )
        )
        self.assertEqual(
            Decimal(str(comp["summary"]["original_estimate"])),
            Decimal("39500.00"),
        )
        self.assertEqual(
            Decimal(str(comp["summary"]["revised_estimate"])),
            Decimal("30000.00"),
        )
        all_item_names = [
            it["item_name"]
            for d in comp["departments"]
            for s in d["subcategories"]
            for it in s["items"]
        ]
        self.assertNotIn("CrossDept Rig", all_item_names)
        self.assertIn("Valid Nullable Dept Rig", all_item_names)


class ScheduleMigrationOptionASafetyTests(TransactionTestCase):
    """
    Verify Schedule migration 0008 safely migrates from DepartmentBudget to
    Option A ProductionCustomDepartment forward and cleanly rolls back to 0007
    without losing data, always leaving the test DB on latest migrations.
    """

    serialized_rollback = True

    _LATEST = [
        ("budgets", "0011_consolidate_production_department_descriptions"),
        ("schedules", "0017_schedulesharedcost_pricing_methods"),
    ]
    _PRE_0008 = [
        ("budgets", "0011_consolidate_production_department_descriptions"),
        ("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot"),
    ]

    def test_migration_0008_forward_and_reverse_preserves_option_a_identities(self):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(self._PRE_0008)
            executor.loader.build_graph()
            apps_0007 = executor.loader.project_state(self._PRE_0008).apps

            Org0007 = apps_0007.get_model("accounts", "Organization")
            Prod0007 = apps_0007.get_model("productions", "Production")
            DeptTmpl0007 = apps_0007.get_model("budgets", "DepartmentTemplate")
            ProdDept0007 = apps_0007.get_model("budgets", "ProductionCustomDepartment")
            DeptBudget0007 = apps_0007.get_model("budgets", "DepartmentBudget")
            SubTmpl0007 = apps_0007.get_model("schedules", "ScheduleSubcategoryTemplate")
            Sched0007 = apps_0007.get_model("schedules", "Schedule")
            Day0007 = apps_0007.get_model("schedules", "ShootingDay")
            DayDept0007 = apps_0007.get_model("schedules", "ScheduleDayDepartment")
            CustomSub0007 = apps_0007.get_model("schedules", "ScheduleCustomSubcategory")
            Shared0007 = apps_0007.get_model("schedules", "ScheduleSharedCost")

            org = Org0007.objects.create(name="Option A Mig Org")
            prod = Prod0007.objects.create(
                organization=org,
                name="Mig Film",
                code="OPT-01",
                status="ACTIVE",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("3000000.00"),
            )
            cam_tmpl, _ = DeptTmpl0007.objects.get_or_create(
                code="CAMERA",
                defaults={"name": "Camera", "sort_order": 10, "is_active": True},
            )
            sub_tmpl, _ = SubTmpl0007.objects.get_or_create(
                department_template=cam_tmpl,
                code="CAMERA_HIRE",
                defaults={
                    "name": "Camera Hire",
                    "default_unit": "Day",
                    "sort_order": 10,
                    "is_active": True,
                },
            )
            cam_identity = ProdDept0007.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name="",
                code="",
                description="",
                is_active=True,
                sort_order=10,
            )
            cam_budget = DeptBudget0007.objects.create(
                production=prod,
                custom_department=cam_identity,
                allocated_amount=Decimal("450000.00"),
                is_active=True,
                sort_order=10,
            )
            sched = Sched0007.objects.create(
                production=prod,
                schedule_number=1,
                name="Opt A Mig Sked",
            )
            day1 = Day0007.objects.create(schedule=sched, day_number=1)
            dd = DayDept0007.objects.create(
                shooting_day=day1,
                department_budget=cam_budget,
                name="Camera",
                code="CAMERA",
            )
            csub = CustomSub0007.objects.create(
                production=prod,
                department_budget=cam_budget,
                name="Steadicam Option A",
            )
            sc = Shared0007.objects.create(
                schedule=sched,
                department_budget=cam_budget,
                subcategory_template=sub_tmpl,
                title="Shared Opt A",
                total_amount=Decimal("12000.00"),
            )

            # Forward 0007 -> 0008
            executor.loader.build_graph()
            executor.migrate(self._LATEST)
            apps_0008 = executor.loader.project_state(self._LATEST).apps
            DayDept0008 = apps_0008.get_model("schedules", "ScheduleDayDepartment")
            CustomSub0008 = apps_0008.get_model("schedules", "ScheduleCustomSubcategory")
            Shared0008 = apps_0008.get_model("schedules", "ScheduleSharedCost")

            self.assertEqual(
                DayDept0008.objects.get(pk=dd.pk).production_department_id,
                cam_identity.id,
            )
            self.assertEqual(
                CustomSub0008.objects.get(pk=csub.pk).production_department_id,
                cam_identity.id,
            )
            self.assertEqual(
                Shared0008.objects.get(pk=sc.pk).production_department_id,
                cam_identity.id,
            )

            # Reverse 0008 -> 0007 restores exact DepartmentBudget IDs
            executor.loader.build_graph()
            executor.migrate(self._PRE_0008)
            apps_rev = executor.loader.project_state(self._PRE_0008).apps
            RevDayDept = apps_rev.get_model("schedules", "ScheduleDayDepartment")
            RevCustomSub = apps_rev.get_model("schedules", "ScheduleCustomSubcategory")
            RevShared = apps_rev.get_model("schedules", "ScheduleSharedCost")

            self.assertEqual(RevDayDept.objects.get(pk=dd.pk).department_budget_id, cam_budget.id)
            self.assertEqual(RevCustomSub.objects.get(pk=csub.pk).department_budget_id, cam_budget.id)
            self.assertEqual(RevShared.objects.get(pk=sc.pk).department_budget_id, cam_budget.id)
        finally:
            executor.loader.build_graph()
            executor.migrate(self._LATEST)


class DailyExtensionCostRecoveryTests(ScheduleModuleAPITestBase):
    """
    Verify standalone extension-only ScheduleEstimateItem records keep
    original_estimate = 0.00 before and after deletion recovery.
    """

    def test_daily_extension_only_item_deletion_recovery_preserves_original_zero(self):
        self.client.force_authenticate(user=self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Daily Ext Recovery", "planned_days_count": 1, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]

        ext_resp = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {"count": 1},
            format="json",
        )
        self.assertEqual(ext_resp.status_code, status.HTTP_201_CREATED)
        ext_day_id = ext_resp.data[0]["id"]

        dd_ext = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{ext_day_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        sub_ext = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{ext_day_id}/departments/{dd_ext['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        ext_day_item_res = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{ext_day_id}/departments/{dd_ext['id']}/subcategories/{sub_ext['id']}/items/",
            ),
            {
                "item_name": "Extension Day Crew",
                "calculation_mode": "FIXED",
                "fixed_amount": "2000.00",
                "is_extension_cost": True,
            },
            format="json",
        )
        self.assertEqual(ext_day_item_res.status_code, status.HTTP_201_CREATED)
        ext_day_item_id = ext_day_item_res.data["subcategories"][0]["items"][0]["id"]

        summary = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_original_estimate"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_revised_estimate"])),
            Decimal("2000.00"),
        )

        del_ext_item = self.client.delete(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{ext_day_id}/departments/{dd_ext['id']}/items/{ext_day_item_id}/",
            ),
            {"reason": "Removed extension day crew"},
            format="json",
        )
        self.assertEqual(del_ext_item.status_code, status.HTTP_200_OK)

        summary_after = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertFalse(summary_after["summary"]["has_ambiguous_history"])
        self.assertEqual(
            Decimal(str(summary_after["summary"]["shooting_days_original_estimate"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(summary_after["summary"]["shooting_days_revised_estimate"])),
            Decimal("0.00"),
        )


class Phase2BulkRepeatEstimateTests(ScheduleModuleAPITestBase):
    """
    Phase 2 regression tests verifying atomic bulk creation of independent
    day-level ScheduleEstimateItem rows across multiple shooting days
    (explicit shooting_day_ids or starting_day_id + repeat_count).
    """

    def _bulk_repeat_url(self, prod_id, sched_id):
        return self._schedules_url(prod_id, f"{sched_id}/items/bulk-repeat/")

    def test_bulk_repeat_explicit_days_creates_independent_editable_items(self):
        self.client.force_authenticate(user=self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Bulk Explicit Sked", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        d3_id = sched["days"][2]["id"]

        budget_count_before = DepartmentBudget.objects.filter(
            production=self.leo
        ).count()

        res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Sony FX6 Camera",
                "calculation_mode": "DAYS_RATE",
                "quantity": "1.00",
                "unit": "day",
                "rate": "5000.00",
                "shooting_day_ids": [d1_id, d3_id],
                "reason": "Camera needed on Day 1 and Day 3",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["created_count"], 2)
        self.assertEqual(
            Decimal(str(res.data["per_day_estimated_amount"])), Decimal("5000.00")
        )
        self.assertEqual(
            Decimal(str(res.data["total_created_amount"])), Decimal("10000.00")
        )
        self.assertEqual(
            Decimal(str(res.data["shooting_days_estimated_total"])), Decimal("10000.00")
        )
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.leo).count(),
            budget_count_before,
        )
        self.assertEqual(ScheduleSharedCost.objects.filter(schedule_id=sid).count(), 0)

        # Day 2 stays empty
        detail = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(Decimal(str(detail["days"][1]["estimated_total"])), Decimal("0.00"))

        d1_item = res.data["created_items"][0]
        d3_item = res.data["created_items"][1]

        # Independently edit Day 3 item without touching Day 1
        upd_d3 = self.client.patch(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d3_id}/departments/{d3_item['day_department_id']}/items/{d3_item['id']}/",
            ),
            {"rate": "6500.00", "reason": "Extra lens package on Day 3"},
            format="json",
        )
        self.assertEqual(upd_d3.status_code, status.HTTP_200_OK)

        # Independently delete Day 1 item -> original recovery retains 5,000 + Day 3 orig 5,000
        del_d1 = self.client.delete(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{d1_item['day_department_id']}/items/{d1_item['id']}/",
            ),
            {"reason": "Cancelled Day 1 rental"},
            format="json",
        )
        self.assertEqual(del_d1.status_code, status.HTTP_200_OK)

        summary = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertFalse(summary["summary"]["has_ambiguous_history"])
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_original_estimate"])),
            Decimal("10000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_revised_estimate"])),
            Decimal("6500.00"),
        )

    def test_bulk_repeat_range_skips_cancelled_days_and_supports_multicomponent_and_zero(self):
        self.client.force_authenticate(user=self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Range Repeat Sked", "planned_days_count": 4, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        d3_id = sched["days"][2]["id"]

        # Cancel Day 2 so Day 1 + repeat_count=2 selects [Day 1, Day 3]
        self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{d2_id}/"),
            {"status": "CANCELLED"},
            format="json",
        )

        # Repeat MULTI_COMPONENT using unmaterialized built-in dept + custom subcategory name
        res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "department_template_id": self.unmat_tmpl.id,
                "custom_subcategory_name": "Daily Rigging Crew",
                "item_name": "Head Rigger",
                "calculation_mode": "MULTI_COMPONENT",
                "base_mode": "DAYS_RATE",
                "quantity": "1.00",
                "rate": "3000.00",
                "components": [
                    {"component_type": "BATTA", "label": "Daily Batta", "amount": "500.00"},
                ],
                "starting_day_id": d1_id,
                "repeat_count": 2,
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["created_count"], 2)
        self.assertEqual(
            [row["shooting_day_id"] for row in res.data["created_items"]],
            [d1_id, d3_id],
        )
        self.assertEqual(
            Decimal(str(res.data["per_day_estimated_amount"])), Decimal("3500.00")
        )
        self.assertEqual(
            Decimal(str(res.data["total_created_amount"])), Decimal("7000.00")
        )

        # Confirm revisions & components were created on every repeated day
        for row in res.data["created_items"]:
            rev = ScheduleEstimateRevision.objects.get(
                estimate_item_id=row["id"],
                action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            )
            self.assertEqual(rev.new_amount, Decimal("3500.00"))
            self.assertEqual(len(rev.new_state["components"]), 1)

        # Zero-value repeat also creates ITEM_CREATED revisions cleanly
        zero_res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Zero Placeholder Item",
                "calculation_mode": "FIXED",
                "fixed_amount": "0.00",
                "shooting_day_ids": [d1_id, d3_id],
            },
            format="json",
        )
        self.assertEqual(zero_res.status_code, status.HTTP_201_CREATED)
        for row in zero_res.data["created_items"]:
            self.assertEqual(
                ScheduleEstimateRevision.objects.filter(
                    estimate_item_id=row["id"],
                    action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
                ).count(),
                1,
            )

    def test_bulk_repeat_validation_atomicity_and_permissions(self):
        self.client.force_authenticate(user=self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Bulk Guard Sked", "planned_days_count": 2, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]

        # Cancel Day 2 -> explicit selection containing cancelled day rolls back / rejects
        self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{d2_id}/"),
            {"status": "CANCELLED"},
            format="json",
        )
        cancelled_res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Bad Cancelled Repeat",
                "calculation_mode": "FIXED",
                "fixed_amount": "1000.00",
                "shooting_day_ids": [d1_id, d2_id],
            },
            format="json",
        )
        self.assertEqual(cancelled_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            ScheduleDayDepartment.objects.filter(shooting_day__schedule_id=sid).count(),
            0,
        )

        # Insufficient active days in range rejected
        short_res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Too Many Days",
                "calculation_mode": "FIXED",
                "fixed_amount": "1000.00",
                "starting_day_id": d1_id,
                "repeat_count": 3,
            },
            format="json",
        )
        self.assertEqual(short_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Missing rate rolls back atomically (no partial day departments created)
        bad_calc = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Missing Rate",
                "calculation_mode": "DAYS_RATE",
                "quantity": "1.00",
                "shooting_day_ids": [d1_id],
            },
            format="json",
        )
        self.assertEqual(bad_calc.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            ScheduleDayDepartment.objects.filter(shooting_day__schedule_id=sid).count(),
            0,
        )

        # Accountant blocked (403), Outsider blocked (404), COMPLETED schedule blocked (400)
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sid),
                {
                    "production_department_id": self.leo_camera_dept.id,
                    "subcategory_template_id": self.cam_hire_tmpl.id,
                    "item_name": "Acct",
                    "calculation_mode": "FIXED",
                    "fixed_amount": "100.00",
                    "shooting_day_ids": [d1_id],
                },
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sid),
                {
                    "production_department_id": self.leo_camera_dept.id,
                    "subcategory_template_id": self.cam_hire_tmpl.id,
                    "item_name": "Outsider",
                    "calculation_mode": "FIXED",
                    "fixed_amount": "100.00",
                    "shooting_day_ids": [d1_id],
                },
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.client.force_authenticate(user=self.owner)
        self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"status": "COMPLETED"},
            format="json",
        )
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sid),
                {
                    "production_department_id": self.leo_camera_dept.id,
                    "subcategory_template_id": self.cam_hire_tmpl.id,
                    "item_name": "Completed Locked",
                    "calculation_mode": "FIXED",
                    "fixed_amount": "100.00",
                    "shooting_day_ids": [d1_id],
                },
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_workflow_b_copy_source_item_with_components_and_extension_flag(self):
        self.client.force_authenticate(user=self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Workflow B Copy", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        d3_id = sched["days"][2]["id"]

        # Create source MULTI_COMPONENT item on Day 1
        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        sub1 = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        src_resp = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{sub1['id']}/items/",
            ),
            {
                "item_name": "ARRI Alexa Mini",
                "group_label": "A-Cam",
                "calculation_mode": "MULTI_COMPONENT",
                "base_mode": "DAYS_RATE",
                "quantity": "2.00",
                "unit": "days",
                "rate": "2500.00",
                "is_extension_cost": True,
                "notes": "Main body kit",
                "components": [
                    {"component_type": "BATTA", "label": "Tech Batta", "amount": "400.00"},
                    {"component_type": "CONVEYANCE", "label": "Transport", "amount": "600.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(src_resp.status_code, status.HTTP_201_CREATED)
        src_id = src_resp.data["subcategories"][0]["items"][0]["id"]

        # Workflow B: pass ONLY source_estimate_item_id + target days (include_amounts defaults True)
        rep = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "source_estimate_item_id": src_id,
                "shooting_day_ids": [d2_id, d3_id],
            },
            format="json",
        )
        self.assertEqual(rep.status_code, status.HTTP_201_CREATED)
        self.assertEqual(rep.data["created_count"], 2)
        self.assertEqual(rep.data["department_name"], "Camera")
        self.assertEqual(rep.data["subcategory_name"], "Camera Hire")
        self.assertEqual(Decimal(str(rep.data["per_day_estimated_amount"])), Decimal("6000.00"))
        self.assertEqual(Decimal(str(rep.data["total_created_amount"])), Decimal("12000.00"))

        d2_item_info = rep.data["created_items"][0]
        self.assertTrue(d2_item_info["is_extension_cost"])
        self.assertEqual(Decimal(str(d2_item_info["original_estimated_amount"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(d2_item_info["estimated_amount"])), Decimal("6000.00"))

        d2_detail = self.client.get(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d2_id}/departments/{d2_item_info['day_department_id']}/estimate/",
            )
        ).data
        d2_item = d2_detail["subcategories"][0]["items"][0]
        self.assertEqual(len(d2_item["components"]), 2)
        self.assertEqual(d2_item["components"][0]["label"], "Tech Batta")
        self.assertEqual(Decimal(str(d2_item["components"][1]["amount"])), Decimal("600.00"))

        # Edit Day 2 independently -> Day 1 and Day 3 stay unchanged
        self.client.patch(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d2_id}/departments/{d2_item_info['day_department_id']}/items/{d2_item_info['id']}/",
            ),
            {"rate": "3000.00"},
            format="json",
        )
        d3_item_obj = ScheduleEstimateItem.objects.get(pk=rep.data["created_items"][1]["id"])
        self.assertEqual(d3_item_obj.estimated_amount, Decimal("6000.00"))
        self.assertEqual(
            ScheduleEstimateRevision.objects.filter(
                estimate_item_id=d3_item_obj.id,
                action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            ).count(),
            1,
        )

    def test_workflow_b_copy_source_item_zero_amounts_with_range(self):
        self.client.force_authenticate(user=self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Workflow B Zero Copy", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]

        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        sub1 = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        src = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{sub1['id']}/items/",
            ),
            {
                "item_name": "Focus Puller Kit",
                "calculation_mode": "MULTI_COMPONENT",
                "base_mode": "FIXED",
                "fixed_amount": "4500.00",
                "components": [
                    {"component_type": "CONVEYANCE", "label": "Auto", "amount": "500.00"},
                ],
            },
            format="json",
        ).data
        src_id = src["subcategories"][0]["items"][0]["id"]

        rep = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "source_estimate_item_id": src_id,
                "starting_day_id": d2_id,
                "repeat_count": 2,
                "include_amounts": False,
            },
            format="json",
        )
        self.assertEqual(rep.status_code, status.HTTP_201_CREATED)
        self.assertEqual(rep.data["created_count"], 2)
        self.assertEqual(Decimal(str(rep.data["per_day_estimated_amount"])), Decimal("0.00"))
        for row in rep.data["created_items"]:
            rev = ScheduleEstimateRevision.objects.get(
                estimate_item_id=row["id"],
                action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            )
            self.assertEqual(rev.new_amount, Decimal("0.00"))
            self.assertEqual(rev.new_state["components"][0]["amount"], "0.00")

    def test_workflow_b_safeguards_errors_and_atomic_rollback(self):
        self.client.force_authenticate(user=self.owner)
        sched1 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Workflow B Guards 1", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sched2 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Workflow B Guards 2", "planned_days_count": 2, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched1["id"]
        d1_id = sched1["days"][0]["id"]
        d2_id = sched1["days"][1]["id"]
        d3_id = sched1["days"][2]["id"]

        # Create normal item on Day 1 + shared-cost item on Day 1..2
        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        sub1 = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        src = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{sub1['id']}/items/",
            ),
            {
                "item_name": "Steadicam Operator",
                "calculation_mode": "FIXED",
                "fixed_amount": "8000.00",
            },
            format="json",
        ).data
        src_id = src["subcategories"][0]["items"][0]["id"]

        sc = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Shared Dolly",
                "production_department_id": self.leo_lighting_dept.id,
                "subcategory_template_id": self.light_hire_tmpl.id,
                "total_amount": "4000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [d1_id, d2_id],
            },
            format="json",
        ).data
        shared_item_id = sc["allocations"][0]["estimate_item_id"]

        # 1. Cross-schedule source_estimate_item_id rejected (404)
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sched2["id"]),
                {
                    "source_estimate_item_id": src_id,
                    "shooting_day_ids": [sched2["days"][0]["id"]],
                },
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # 2. Shared-cost allocation item rejected (400)
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sid),
                {
                    "source_estimate_item_id": shared_item_id,
                    "shooting_day_ids": [d3_id],
                },
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # 3. Repeating onto source shooting day [d1_id, d3_id] fails & rolls back (Day 3 remains untouched)
        same_day_res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "source_estimate_item_id": src_id,
                "shooting_day_ids": [d1_id, d3_id],
            },
            format="json",
        )
        self.assertEqual(same_day_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            ScheduleDayDepartment.objects.filter(shooting_day_id=d3_id).count(),
            0,
        )

        # 4. Deactivated department blocks Workflow B copy
        self.leo_camera_dept.is_active = False
        self.leo_camera_dept.save(update_fields=["is_active", "updated_at"])
        inactive_res = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "source_estimate_item_id": src_id,
                "shooting_day_ids": [d2_id],
            },
            format="json",
        )
        self.assertEqual(inactive_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.leo_camera_dept.is_active = True
        self.leo_camera_dept.save(update_fields=["is_active", "updated_at"])

        # 5. Accountant (403) & Outsider (404) blocked
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sid),
                {
                    "source_estimate_item_id": src_id,
                    "shooting_day_ids": [d2_id],
                },
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(
            self.client.post(
                self._bulk_repeat_url(self.leo.id, sid),
                {
                    "source_estimate_item_id": src_id,
                    "shooting_day_ids": [d2_id],
                },
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_hire_and_batta_layouts_custom_fields_calculations_revisions_and_isolation(self):
        """
        Verify Hire vs Batta effective_layout detection, persistent custom fields
        (ADDITIVE, DEDUCTION, INFO), Batta allowance math (allowances never
        multiplied by call sheets), field rename/delete recalculations with revision
        history, day isolation, and Workflow B + Workflow A bulk repeat propagation.
        """
        self.client.force_authenticate(user=self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Hire Batta Separation", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        d3_id = sched["days"][2]["id"]

        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data

        # Add Hire & Batta subcategories
        hire_sub = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        batta_sub_resp = self.client.post(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/"
            ),
            {"subcategory_template_id": self.cam_batta_tmpl.id},
            format="json",
        )
        self.assertEqual(batta_sub_resp.status_code, status.HTTP_201_CREATED)
        batta_sub = batta_sub_resp.data

        self.assertEqual(hire_sub["effective_layout"], "HIRE")
        self.assertEqual(batta_sub["effective_layout"], "BATTA")

        # 1. Add custom fields to Hire (INFO + ADDITIVE + DEDUCTION)
        cf_base_url = self._schedules_url(
            self.leo.id,
            f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{hire_sub['id']}/custom-fields/",
        )
        res = self.client.post(
            cf_base_url,
            {"label": "Rental Days", "effect": "INFO"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        res = self.client.post(
            cf_base_url,
            {"label": "Transport", "effect": "ADDITIVE"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        res = self.client.post(
            cf_base_url,
            {"label": "Discount", "effect": "DEDUCTION"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        hire_sub_updated = next(
            s for s in res.data["subcategories"] if s["id"] == hire_sub["id"]
        )
        self.assertEqual(len(hire_sub_updated["custom_fields"]), 3)
        rental_days_key = hire_sub_updated["custom_fields"][0]["key"]
        transport_key = hire_sub_updated["custom_fields"][1]["key"]
        discount_key = hire_sub_updated["custom_fields"][2]["key"]

        # Duplicate / reserved column name rejected
        self.assertEqual(
            self.client.post(
                cf_base_url,
                {"label": "transport", "effect": "ADDITIVE"},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                cf_base_url,
                {"label": "Rate", "effect": "ADDITIVE"},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Deduction exceeding base + additions is rejected cleanly
        over_deduction_resp = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{hire_sub['id']}/items/",
            ),
            {
                "item_name": "Invalid Discount Item",
                "calculation_mode": "QUANTITY_RATE",
                "unit": "Units",
                "quantity": "1.00",
                "rate": "15000.00",
                "custom_field_values": {
                    transport_key: "500.00",
                    discount_key: "15600.00",
                },
            },
            format="json",
        )
        self.assertEqual(over_deduction_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Create Hire item: 1 * 15000 + 500 Transport - 200 Discount = 15300 (Rental Days = 3 days does not add)
        hire_item_resp = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{hire_sub['id']}/items/",
            ),
            {
                "item_name": "Arri Alexa Mini LF",
                "calculation_mode": "QUANTITY_RATE",
                "unit": "Units",
                "quantity": "1.00",
                "rate": "15000.00",
                "custom_field_values": {
                    rental_days_key: "3 days",
                    transport_key: "500.00",
                    discount_key: "200.00",
                },
            },
            format="json",
        )
        self.assertEqual(hire_item_resp.status_code, status.HTTP_201_CREATED)
        hire_item = next(
            i
            for s in hire_item_resp.data["subcategories"]
            if s["id"] == hire_sub["id"]
            for i in s["items"]
        )
        self.assertEqual(Decimal(str(hire_item["estimated_amount"])), Decimal("15300.00"))
        self.assertEqual(hire_item["custom_field_values"][rental_days_key], "3 days")

        # 2. Add custom field to Batta + create Focus Puller (1.5 * 4000 + 200 + 120 + 120 + 120 + 300 = 6860)
        batta_cf_url = self._schedules_url(
            self.leo.id,
            f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{batta_sub['id']}/custom-fields/",
        )
        batta_cf_res = self.client.post(
            batta_cf_url,
            {"label": "Night Allowance", "effect": "AUTO"},
            format="json",
        )
        self.assertEqual(batta_cf_res.status_code, status.HTTP_201_CREATED)
        batta_sub_updated = next(
            s for s in batta_cf_res.data["subcategories"] if s["id"] == batta_sub["id"]
        )
        night_key = batta_sub_updated["custom_fields"][0]["key"]
        self.assertEqual(batta_sub_updated["custom_fields"][0]["effect"], "ADDITIVE")

        batta_item_resp = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1['id']}/subcategories/{batta_sub['id']}/items/",
            ),
            {
                "item_name": "Focus Puller",
                "calculation_mode": "MULTI_COMPONENT",
                "base_mode": "CALL_SHEET_RATE",
                "unit": "call sheet",
                "quantity": "1.50",
                "rate": "4000.00",
                "components": [
                    {"component_type": "CONVEYANCE", "label": "Conveyance", "amount": "200.00"},
                    {"component_type": "BREAKFAST", "label": "BF Without", "amount": "120.00"},
                    {"component_type": "LUNCH", "label": "L Without", "amount": "120.00"},
                    {"component_type": "DINNER", "label": "DIN Without", "amount": "120.00"},
                ],
                "custom_field_values": {night_key: "300.00"},
            },
            format="json",
        )
        self.assertEqual(batta_item_resp.status_code, status.HTTP_201_CREATED)
        batta_item = next(
            i
            for s in batta_item_resp.data["subcategories"]
            if s["id"] == batta_sub["id"]
            for i in s["items"]
        )
        # Base = 6000; allowances (200+120+120+120 = 560) NOT multiplied by 1.5; custom = 300 -> Total 6860
        self.assertEqual(Decimal(str(batta_item["base_amount"])), Decimal("6000.00"))
        self.assertEqual(Decimal(str(batta_item["components_total"])), Decimal("560.00"))
        self.assertEqual(Decimal(str(batta_item["estimated_amount"])), Decimal("6860.00"))

        # Confirm persistence on fresh GET refetch
        refetch_res = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1['id']}/estimate/"
            )
        )
        self.assertEqual(refetch_res.status_code, status.HTTP_200_OK)
        refetched_batta_sub = next(
            s for s in refetch_res.data["subcategories"] if s["id"] == batta_sub["id"]
        )
        self.assertEqual(refetched_batta_sub["custom_fields"][0]["label"], "Night Allowance")
        self.assertEqual(
            refetched_batta_sub["items"][0]["custom_field_values"][night_key],
            "300.00",
        )

        # 3. Workflow B repeat copies Batta allowances + custom field schema/values to Day 2
        repeat_b = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "source_estimate_item_id": batta_item["id"],
                "shooting_day_ids": [d2_id],
                "include_amounts": True,
            },
            format="json",
        )
        self.assertEqual(repeat_b.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(repeat_b.data["per_day_estimated_amount"])), Decimal("6860.00"))

        d2_dept = ScheduleDayDepartment.objects.get(
            shooting_day_id=d2_id,
            production_department=self.leo_camera_dept,
        )
        d2_est = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d2_id}/departments/{d2_dept.id}/estimate/"
            )
        ).data
        d2_batta_sub = d2_est["subcategories"][0]
        self.assertEqual(d2_batta_sub["effective_layout"], "BATTA")
        self.assertEqual(len(d2_batta_sub["custom_fields"]), 1)
        self.assertEqual(d2_batta_sub["items"][0]["custom_field_values"][night_key], "300.00")

        # Day isolation check: adding another field on Day 1 does NOT mutate Day 2's custom_fields
        self.client.post(
            batta_cf_url,
            {"label": "Extra Travel", "effect": "ADDITIVE"},
            format="json",
        )
        d2_est_after = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d2_id}/departments/{d2_dept.id}/estimate/"
            )
        ).data
        self.assertEqual(len(d2_est_after["subcategories"][0]["custom_fields"]), 1)

        # 4. Deleting custom field on Day 1 recalculates Day 1 item & creates ITEM_UPDATED revision
        del_cf_res = self.client.delete(f"{batta_cf_url}{night_key}/")
        self.assertEqual(del_cf_res.status_code, status.HTTP_200_OK)
        d1_batta_sub_after = next(
            s for s in del_cf_res.data["subcategories"] if s["id"] == batta_sub["id"]
        )
        self.assertEqual(
            Decimal(str(d1_batta_sub_after["items"][0]["estimated_amount"])),
            Decimal("6560.00"),
        )
        self.assertTrue(
            ScheduleEstimateRevision.objects.filter(
                estimate_item_id=batta_item["id"],
                action_type=ScheduleEstimateRevision.ActionType.ITEM_UPDATED,
                new_amount=Decimal("6560.00"),
            ).exists()
        )

        # 5. Workflow A with source_subcategory_id copies Hire custom columns to Day 3
        repeat_a = self.client.post(
            self._bulk_repeat_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "source_subcategory_id": hire_sub["id"],
                "item_name": "Zoom Lens",
                "calculation_mode": "QUANTITY_RATE",
                "unit": "Units",
                "quantity": "1.00",
                "rate": "5000.00",
                "custom_field_values": {transport_key: "250.00"},
                "shooting_day_ids": [d3_id],
            },
            format="json",
        )
        self.assertEqual(repeat_a.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(repeat_a.data["per_day_estimated_amount"])), Decimal("5250.00"))

        # 6. Permissions & completed schedule lock enforce read-only custom field restrictions
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.post(
                cf_base_url,
                {"label": "Blocked", "effect": "INFO"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(user=self.manager)
        self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"status": "COMPLETED"},
            format="json",
        )
        self.assertEqual(
            self.client.post(
                cf_base_url,
                {"label": "Locked", "effect": "INFO"},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )


class CustomSubcategoryLayoutPersistenceTests(ScheduleModuleAPITestBase):
    """
    Verify ScheduleCustomSubcategory.layout_type persistence, cross-day reuse,
    per-day override priority, built-in template classification, and STANDARD default.
    """

    def test_custom_subcategory_layout_persistence_reuse_overrides_and_builtins(self):
        self.client.force_authenticate(user=self.manager)

        # Resolve Lighting built-in department identity (Option A)
        depts_resp = self.client.get(
            self._schedules_url(self.leo.id, "departments/")
        )
        self.assertEqual(depts_resp.status_code, status.HTTP_200_OK)
        lighting_tmpl = DepartmentTemplate.objects.get(code="LIGHTING")

        # 1-3. Create custom HIRE, BATTA, and STANDARD (+ default STANDARD) subcategories
        csub_hire_res = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "production_department_id": self.leo_camera_dept.id,
                "name": "Drone Rig Package",
                "layout_type": "HIRE",
            },
            format="json",
        )
        self.assertEqual(csub_hire_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(csub_hire_res.data["layout_type"], "HIRE")
        self.assertEqual(csub_hire_res.data["effective_layout"], "HIRE")

        csub_batta_res = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "production_department_id": self.leo_camera_dept.id,
                "name": "Drone Operator Crew",
                "layout_type": "BATTA",
            },
            format="json",
        )
        self.assertEqual(csub_batta_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(csub_batta_res.data["layout_type"], "BATTA")
        self.assertEqual(csub_batta_res.data["effective_layout"], "BATTA")

        csub_std_res = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "department_template_id": lighting_tmpl.id,
                "name": "Generator Fuel & Maintenance",
                "layout_type": "STANDARD",
            },
            format="json",
        )
        self.assertEqual(csub_std_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(csub_std_res.data["layout_type"], "STANDARD")
        self.assertEqual(csub_std_res.data["effective_layout"], "STANDARD")

        # Omitting layout_type must safely default to STANDARD (never HIRE)
        csub_default_res = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "department_template_id": lighting_tmpl.id,
                "name": "Lighting Consumables Kit",
            },
            format="json",
        )
        self.assertEqual(csub_default_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(csub_default_res.data["layout_type"], "STANDARD")
        self.assertEqual(csub_default_res.data["effective_layout"], "STANDARD")

        # Create 3-day schedule
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Layout Persistence Schedule", "planned_days_count": 3},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]
        d2_id = sched["days"][1]["id"]
        d3_id = sched["days"][2]["id"]

        d1_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        d2_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d2_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        d3_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d3_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        d1_light = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/"),
            {"department_template_id": lighting_tmpl.id},
            format="json",
        ).data
        d2_light = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d2_id}/departments/"),
            {"department_template_id": lighting_tmpl.id},
            format="json",
        ).data

        # 4-6. Reusing custom HIRE / BATTA / STANDARD on Day 1 and Day 2 retains saved layout
        for dd_id in (d1_cam["id"], d2_cam["id"]):
            day_num = d1_id if dd_id == d1_cam["id"] else d2_id
            r_hire = self.client.post(
                self._schedules_url(
                    self.leo.id,
                    f"{sid}/days/{day_num}/departments/{dd_id}/subcategories/",
                ),
                {"custom_subcategory_id": csub_hire_res.data["id"]},
                format="json",
            )
            self.assertEqual(r_hire.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r_hire.data["layout_type"], "AUTO")
            self.assertEqual(r_hire.data["effective_layout"], "HIRE")

            r_batta = self.client.post(
                self._schedules_url(
                    self.leo.id,
                    f"{sid}/days/{day_num}/departments/{dd_id}/subcategories/",
                ),
                {"custom_subcategory_id": csub_batta_res.data["id"]},
                format="json",
            )
            self.assertEqual(r_batta.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r_batta.data["layout_type"], "AUTO")
            self.assertEqual(r_batta.data["effective_layout"], "BATTA")

        for dd_id, day_num in ((d1_light["id"], d1_id), (d2_light["id"], d2_id)):
            r_std = self.client.post(
                self._schedules_url(
                    self.leo.id,
                    f"{sid}/days/{day_num}/departments/{dd_id}/subcategories/",
                ),
                {"custom_subcategory_id": csub_std_res.data["id"]},
                format="json",
            )
            self.assertEqual(r_std.status_code, status.HTTP_201_CREATED)
            self.assertEqual(r_std.data["effective_layout"], "STANDARD")

        # Day dept payload exposes layout_type on available_custom_subcategories
        est_d1_cam = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{d1_cam['id']}/estimate/"
            )
        ).data
        avail_map = {
            c["id"]: c for c in est_d1_cam["available_custom_subcategories"]
        }
        self.assertEqual(avail_map[csub_hire_res.data["id"]]["layout_type"], "HIRE")
        self.assertEqual(avail_map[csub_batta_res.data["id"]]["layout_type"], "BATTA")

        # Inline creation of a new custom subcategory via shooting-day endpoint saves layout_type too
        inline_batta = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{d1_cam['id']}/subcategories/",
            ),
            {"name": "Rigging Assistant Team", "layout_type": "BATTA"},
            format="json",
        )
        self.assertEqual(inline_batta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(inline_batta.data["effective_layout"], "BATTA")
        saved_inline_csub = ScheduleCustomSubcategory.objects.get(
            pk=inline_batta.data["custom_subcategory_id"]
        )
        self.assertEqual(saved_inline_csub.layout_type, "BATTA")

        # 7. Explicit shooting-day layout override takes priority without mutating saved custom subcategory
        d2_hire_sub = next(
            s
            for s in self.client.get(
                self._schedules_url(
                    self.leo.id,
                    f"{sid}/days/{d2_id}/departments/{d2_cam['id']}/estimate/",
                )
            ).data["subcategories"]
            if s["custom_subcategory_id"] == csub_hire_res.data["id"]
        )
        patch_override = self.client.patch(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d2_id}/departments/{d2_cam['id']}/subcategories/{d2_hire_sub['id']}/",
            ),
            {"layout_type": "STANDARD"},
            format="json",
        )
        self.assertEqual(patch_override.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_override.data["layout_type"], "STANDARD")
        self.assertEqual(patch_override.data["effective_layout"], "STANDARD")

        csub_hire_db = ScheduleCustomSubcategory.objects.get(pk=csub_hire_res.data["id"])
        self.assertEqual(csub_hire_db.layout_type, "HIRE")

        # Create an existing estimate item under Day 2 overridden subcategory to verify data safety
        std_item_res = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d2_id}/departments/{d2_cam['id']}/subcategories/{d2_hire_sub['id']}/items/",
            ),
            {
                "item_name": "Misc Drone Permit",
                "calculation_mode": "FIXED",
                "fixed_amount": "2500.00",
            },
            format="json",
        )
        self.assertEqual(std_item_res.status_code, status.HTTP_201_CREATED)

        # 8. Updating saved custom subcategory layout affects future selections while preserving Day 2 override
        upd_csub = self.client.patch(
            self._schedules_url(
                self.leo.id, f"custom-subcategories/{csub_hire_res.data['id']}/"
            ),
            {"layout_type": "BATTA"},
            format="json",
        )
        self.assertEqual(upd_csub.status_code, status.HTTP_200_OK)
        self.assertEqual(upd_csub.data["layout_type"], "BATTA")
        self.assertEqual(upd_csub.data["effective_layout"], "BATTA")

        # Day 2 explicit STANDARD override and its estimate item remain untouched
        d2_est_after = self.client.get(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d2_id}/departments/{d2_cam['id']}/estimate/"
            )
        ).data
        d2_sub_after = next(
            s for s in d2_est_after["subcategories"] if s["id"] == d2_hire_sub["id"]
        )
        self.assertEqual(d2_sub_after["layout_type"], "STANDARD")
        self.assertEqual(d2_sub_after["effective_layout"], "STANDARD")
        self.assertEqual(len(d2_sub_after["items"]), 1)
        self.assertEqual(Decimal(d2_sub_after["items"][0]["estimated_amount"]), Decimal("2500.00"))

        # Future selection on Day 3 automatically receives updated BATTA layout
        d3_sel = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d3_id}/departments/{d3_cam['id']}/subcategories/",
            ),
            {"custom_subcategory_id": csub_hire_res.data["id"]},
            format="json",
        )
        self.assertEqual(d3_sel.status_code, status.HTTP_201_CREATED)
        self.assertEqual(d3_sel.data["layout_type"], "AUTO")
        self.assertEqual(d3_sel.data["effective_layout"], "BATTA")

        # 9-10. Built-in templates retain Hire/Batta and classify Diesel & Fuel as STANDARD
        cam_hire_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template__code="CAMERA", name="Camera Hire"
        )
        cam_batta_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template__code="CAMERA", name="Camera Batta"
        )
        light_hire_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template=lighting_tmpl, name="Light Hire"
        )
        light_batta_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template=lighting_tmpl, name="Lightman Batta"
        )
        diesel_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template=lighting_tmpl, name="Diesel & Fuel"
        )
        self.assertEqual(cam_hire_tmpl.effective_layout, "HIRE")
        self.assertEqual(cam_batta_tmpl.effective_layout, "BATTA")
        self.assertEqual(light_hire_tmpl.effective_layout, "HIRE")
        self.assertEqual(light_batta_tmpl.effective_layout, "BATTA")
        self.assertEqual(diesel_tmpl.effective_layout, "STANDARD")

        diesel_day_res = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{d1_light['id']}/subcategories/",
            ),
            {"subcategory_template_id": diesel_tmpl.id},
            format="json",
        )
        self.assertEqual(diesel_day_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(diesel_day_res.data["effective_layout"], "STANDARD")


class ScheduleMigration0015LayoutPreservationTests(TransactionTestCase):
    """
    Verify migration 0015 safely adds ScheduleCustomSubcategory.layout_type
    and preserves existing Batta / Hire / explicit layout records without data loss.
    """

    serialized_rollback = True

    _PRE_0015 = [
        ("budgets", "0011_consolidate_production_department_descriptions"),
        ("schedules", "0014_remove_scheduleperiodcost_created_by_and_more"),
    ]
    _LATEST = [
        ("budgets", "0011_consolidate_production_department_descriptions"),
        ("schedules", "0017_schedulesharedcost_pricing_methods"),
    ]

    def test_migration_0015_backfills_and_preserves_custom_subcategory_layouts(self):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(self._PRE_0015)
            executor.loader.build_graph()
            apps_pre = executor.loader.project_state(self._PRE_0015).apps

            Org = apps_pre.get_model("accounts", "Organization")
            Prod = apps_pre.get_model("productions", "Production")
            DeptTmpl = apps_pre.get_model("budgets", "DepartmentTemplate")
            ProdDept = apps_pre.get_model("budgets", "ProductionCustomDepartment")
            Sched = apps_pre.get_model("schedules", "Schedule")
            Day = apps_pre.get_model("schedules", "ShootingDay")
            DayDept = apps_pre.get_model("schedules", "ScheduleDayDepartment")
            CustomSub = apps_pre.get_model("schedules", "ScheduleCustomSubcategory")
            DaySub = apps_pre.get_model("schedules", "ScheduleSubcategory")

            org = Org.objects.create(name="Mig0015 Org")
            prod = Prod.objects.create(
                organization=org,
                name="Mig0015 Film",
                code="M15",
                status="ACTIVE",
                start_date=date(2026, 7, 1),
                total_budget=Decimal("1000000.00"),
            )
            cam_tmpl, _ = DeptTmpl.objects.get_or_create(
                code="CAMERA",
                defaults={"name": "Camera", "sort_order": 10, "is_active": True},
            )
            cam_dept = ProdDept.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name="",
                code="",
                description="",
                is_active=True,
                sort_order=10,
            )
            sched = Sched.objects.create(
                production=prod,
                schedule_number=1,
                name="Mig0015 Sched",
            )
            day1 = Day.objects.create(schedule=sched, day_number=1)
            dd1 = DayDept.objects.create(
                shooting_day=day1,
                production_department=cam_dept,
                name="Camera",
                code="CAMERA",
            )

            batta_csub = CustomSub.objects.create(
                production=prod,
                production_department=cam_dept,
                name="Steadicam Crew Batta",
                code="STEADICAM_CREW_BATTA",
            )
            hire_csub = CustomSub.objects.create(
                production=prod,
                production_department=cam_dept,
                name="Special Lens Hire",
                code="SPECIAL_LENS_HIRE",
            )
            misc_csub = CustomSub.objects.create(
                production=prod,
                production_department=cam_dept,
                name="Generator Diesel",
                code="GENERATOR_DIESEL",
            )
            override_csub = CustomSub.objects.create(
                production=prod,
                production_department=cam_dept,
                name="Operator Package",
                code="OPERATOR_PACKAGE",
            )
            DaySub.objects.create(
                day_department=dd1,
                custom_subcategory=override_csub,
                name=override_csub.name,
                code=override_csub.code,
                layout_type="BATTA",
            )

            executor.loader.build_graph()
            executor.migrate(self._LATEST)
            apps_post = executor.loader.project_state(self._LATEST).apps
            PostCustomSub = apps_post.get_model("schedules", "ScheduleCustomSubcategory")

            self.assertEqual(PostCustomSub.objects.get(pk=batta_csub.pk).layout_type, "BATTA")
            self.assertEqual(PostCustomSub.objects.get(pk=hire_csub.pk).layout_type, "HIRE")
            self.assertEqual(PostCustomSub.objects.get(pk=misc_csub.pk).layout_type, "STANDARD")
            self.assertEqual(PostCustomSub.objects.get(pk=override_csub.pk).layout_type, "BATTA")
        finally:
            executor.loader.build_graph()
            executor.migrate(self._LATEST)


class SharedCostCustomFieldsTests(ScheduleModuleAPITestBase):
    """
    Verify Shared Cost custom fields (ADDITIVE, DEDUCTION, INFO),
    Decimal final amount calculation, negative rejection, Equal/Custom splits,
    editing/updating allocations, and revision snapshot breakdowns.
    """

    def test_shared_cost_custom_fields_calculations_splits_and_revisions(self):
        self.client.force_authenticate(user=self.manager)

        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Shared Custom Fields Sched", "planned_days_count": 5},
            format="json",
        ).data
        sid = sched["id"]
        day_ids = [d["id"] for d in sched["days"]]

        cam_hire_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template__code="CAMERA", name="Camera Hire"
        )

        # 1. Legacy Shared Cost with no custom fields (backward compatible total_amount only)
        plain_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Plain Shared Gear",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "total_amount": "10000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids[:2],
            },
            format="json",
        )
        self.assertEqual(plain_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(plain_res.data["base_amount"]), Decimal("10000.00"))
        self.assertEqual(Decimal(plain_res.data["additions_total"]), Decimal("0.00"))
        self.assertEqual(Decimal(plain_res.data["deductions_total"]), Decimal("0.00"))
        self.assertEqual(Decimal(plain_res.data["total_amount"]), Decimal("10000.00"))
        self.assertEqual(plain_res.data["custom_fields"], [])

        # 2-5, 7. Shared Cost with ADDITIVE + DEDUCTION + INFO fields -> Equal Split across 5 days
        # Base 20,000 + Additional Charges 1,000 + Overtime 500 - Discount 500 = 21,000 / 5 = 4,200 each
        # First test 20,000 + 1,000 - 500 = 20,500 across 5 days -> 4,100 each
        sc_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Camera Package Deal",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "base_amount": "20000.00",
                "custom_fields": [
                    {"key": "cf_transport", "label": "Additional Charges", "effect": "ADDITIVE"},
                    {"key": "cf_discount", "label": "Discount", "effect": "DEDUCTION"},
                    {"key": "cf_vendor_ref", "label": "Vendor Note", "effect": "INFO"},
                ],
                "custom_field_values": {
                    "cf_transport": "1000.00",
                    "cf_discount": "500.00",
                    "cf_vendor_ref": "PO-9981",
                },
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids,
            },
            format="json",
        )
        self.assertEqual(sc_res.status_code, status.HTTP_201_CREATED)
        sc = sc_res.data
        self.assertEqual(Decimal(sc["base_amount"]), Decimal("20000.00"))
        self.assertEqual(Decimal(sc["additions_total"]), Decimal("1000.00"))
        self.assertEqual(Decimal(sc["deductions_total"]), Decimal("500.00"))
        self.assertEqual(Decimal(sc["total_amount"]), Decimal("20500.00"))
        self.assertEqual(sc["custom_field_values"]["cf_vendor_ref"], "PO-9981")
        self.assertEqual(len(sc["allocations"]), 5)
        for alloc in sc["allocations"]:
            self.assertEqual(Decimal(alloc["allocated_amount"]), Decimal("4100.00"))

        # Multiple additive and deduction fields + negative final amount rejection (6)
        neg_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Invalid Over-Discounted",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "base_amount": "1000.00",
                "custom_fields": [
                    {"key": "cf_add", "label": "Transport", "effect": "ADDITIVE"},
                    {"key": "cf_disc", "label": "Rebate", "effect": "DEDUCTION"},
                ],
                "custom_field_values": {
                    "cf_add": "200.00",
                    "cf_disc": "1500.00",
                },
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids[:2],
            },
            format="json",
        )
        self.assertEqual(neg_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 8. Custom Split using adjusted Final Shared Cost
        # Base 10,000 + Add1 600 + Add2 400 - Ded1 300 - Ded2 200 = 10,500
        custom_split_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Grip Van Split",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "base_amount": "10000.00",
                "custom_fields": [
                    {"key": "cf_driver", "label": "Driver Allowance", "effect": "ADDITIVE"},
                    {"key": "cf_toll", "label": "Toll Extra", "effect": "ADDITIVE"},
                    {"key": "cf_rebate_a", "label": "Discount A", "effect": "DEDUCTION"},
                    {"key": "cf_rebate_b", "label": "Discount B", "effect": "DEDUCTION"},
                ],
                "custom_field_values": {
                    "cf_driver": "600.00",
                    "cf_toll": "400.00",
                    "cf_rebate_a": "300.00",
                    "cf_rebate_b": "200.00",
                },
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": day_ids[0], "allocated_amount": "4500.00"},
                    {"shooting_day_id": day_ids[1], "allocated_amount": "6000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(custom_split_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            Decimal(custom_split_res.data["total_amount"]),
            Decimal("10500.00"),
        )

        # Mismatched custom split vs adjusted final total rejected (400)
        bad_split_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Bad Split Sum",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "base_amount": "10000.00",
                "custom_fields": [
                    {"key": "cf_extra", "label": "Extra", "effect": "ADDITIVE"},
                ],
                "custom_field_values": {"cf_extra": "500.00"},
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": day_ids[0], "allocated_amount": "5000.00"},
                    {"shooting_day_id": day_ids[1], "allocated_amount": "5000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(bad_split_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 9-11. Edit existing Shared Cost keeping existing fields & updating values recalculates allocations + revision snapshots
        patch_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc['id']}/"),
            {
                "custom_field_values": {
                    "cf_transport": "2500.00",
                    "cf_discount": "500.00",
                    "cf_vendor_ref": "PO-9981-REV",
                },
            },
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        # New Final = 20,000 + 2,500 - 500 = 22,000 / 5 = 4,400 each
        self.assertEqual(Decimal(patch_res.data["total_amount"]), Decimal("22000.00"))
        self.assertEqual(len(patch_res.data["custom_fields"]), 3)
        for alloc in patch_res.data["allocations"]:
            self.assertEqual(Decimal(alloc["allocated_amount"]), Decimal("4400.00"))

        # Verify revision snapshots recorded previous (20,500 breakdown) and new (22,000 breakdown)
        revs = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/revisions/")
        ).data
        sc_update_rev = next(
            r
            for r in revs
            if r["action_type"] == "SHARED_COST_UPDATED"
            and r["item_name"] == "Camera Package Deal"
        )
        self.assertEqual(Decimal(str(sc_update_rev["previous_amount"])), Decimal("4100.00"))
        self.assertEqual(Decimal(str(sc_update_rev["new_amount"])), Decimal("4400.00"))
        self.assertEqual(
            Decimal(sc_update_rev["previous_state"]["shared_cost_breakdown"]["total_amount"]),
            Decimal("20500.00"),
        )
        self.assertEqual(
            Decimal(sc_update_rev["previous_state"]["shared_cost_breakdown"]["additions_total"]),
            Decimal("1000.00"),
        )
        self.assertEqual(
            Decimal(sc_update_rev["new_state"]["shared_cost_breakdown"]["total_amount"]),
            Decimal("22000.00"),
        )
        self.assertEqual(
            Decimal(sc_update_rev["new_state"]["shared_cost_breakdown"]["additions_total"]),
            Decimal("2500.00"),
        )
        self.assertEqual(
            sc_update_rev["new_state"]["shared_cost_breakdown"]["custom_field_values"]["cf_vendor_ref"],
            "PO-9981-REV",
        )

        # Schedule summary includes adjusted shared costs once (10,000 + 22,000 + 10,500 = 42,500) without double counting
        summary_resp = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertEqual(Decimal(str(summary_resp["summary"]["revised_estimate"])), Decimal("42500.00"))


class SharedCostPricingMethodsTests(ScheduleModuleAPITestBase):
    """Verify Shared Cost 4 pricing methods, Custom Fields integration, and migration safety."""

    def _setup_schedule(self, total_days=5):
        self.client.force_authenticate(user=self.manager)
        res = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Pricing Methods Schedule", "planned_days_count": total_days},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        sid = res.data["id"]
        days = res.data["days"]
        cam_hire_tmpl = ScheduleSubcategoryTemplate.objects.get(
            department_template__code="CAMERA",
            name="Camera Hire",
        )
        return sid, days, cam_hire_tmpl

    def test_all_four_pricing_methods_validation_allocations_and_revisions(self):
        sid, days, cam_hire_tmpl = self._setup_schedule(total_days=5)
        day_ids = [d["id"] for d in days]

        # 1. TOTAL_PACKAGE default & backward compatible legacy total_amount
        legacy_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Legacy Package Camera",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "total_amount": "15000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids[:3],
            },
            format="json",
        )
        self.assertEqual(legacy_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(legacy_res.data["pricing_method"], "TOTAL_PACKAGE")
        self.assertIsNone(legacy_res.data["rate_per_unit"])
        self.assertIsNone(legacy_res.data["chargeable_days"])
        self.assertIsNone(legacy_res.data["quantity"])
        self.assertEqual(legacy_res.data["unit"], "")
        self.assertEqual(Decimal(legacy_res.data["base_amount"]), Decimal("15000.00"))
        self.assertEqual(Decimal(legacy_res.data["total_amount"]), Decimal("15000.00"))

        # 2. PER_SHOOTING_DAY: ₹10,000 × 5 active days = ₹50,000 (₹10,000 each)
        per_shoot_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Alexa Mini Daily Package",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_SHOOTING_DAY",
                "rate_per_unit": "10000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids,
            },
            format="json",
        )
        self.assertEqual(per_shoot_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(per_shoot_res.data["pricing_method"], "PER_SHOOTING_DAY")
        self.assertEqual(Decimal(per_shoot_res.data["rate_per_unit"]), Decimal("10000.00"))
        self.assertEqual(Decimal(per_shoot_res.data["base_amount"]), Decimal("50000.00"))
        self.assertEqual(Decimal(per_shoot_res.data["total_amount"]), Decimal("50000.00"))
        self.assertEqual(len(per_shoot_res.data["allocations"]), 5)
        for alloc in per_shoot_res.data["allocations"]:
            self.assertEqual(Decimal(alloc["allocated_amount"]), Decimal("10000.00"))

        # 3. PER_SHOOTING_DAY day count change via PATCH: 5 days -> 3 days = ₹30,000
        patch_days_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{per_shoot_res.data['id']}/"),
            {"shooting_day_ids": day_ids[:3]},
            format="json",
        )
        self.assertEqual(patch_days_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_days_res.data["pricing_method"], "PER_SHOOTING_DAY")
        self.assertEqual(Decimal(patch_days_res.data["base_amount"]), Decimal("30000.00"))
        self.assertEqual(Decimal(patch_days_res.data["total_amount"]), Decimal("30000.00"))
        self.assertEqual(len(patch_days_res.data["allocations"]), 3)
        for alloc in patch_days_res.data["allocations"]:
            self.assertEqual(Decimal(alloc["allocated_amount"]), Decimal("10000.00"))

        # 4. PER_RENTAL_DAY integer: 6 chargeable days × ₹5,000 = ₹30,000 split across 2 shoot days
        rental_int_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "6-Day Outstation Rental",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_RENTAL_DAY",
                "chargeable_days": "6.00",
                "rate_per_unit": "5000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids[:2],
            },
            format="json",
        )
        self.assertEqual(rental_int_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(rental_int_res.data["base_amount"]), Decimal("30000.00"))
        self.assertEqual(Decimal(rental_int_res.data["total_amount"]), Decimal("30000.00"))
        self.assertEqual(len(rental_int_res.data["allocations"]), 2)
        for alloc in rental_int_res.data["allocations"]:
            self.assertEqual(Decimal(alloc["allocated_amount"]), Decimal("15000.00"))
        # Must NOT create extra ShootingDay records
        self.assertEqual(
            ShootingDay.objects.filter(schedule_id=sid).count(),
            5,
        )

        # 5. PER_RENTAL_DAY fractional (0.5 + 7 + 0.5 = 8.0 or 8.5 days) across 3 shoot days
        rental_frac_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Puducherry Camera Travel + Rental",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_RENTAL_DAY",
                "chargeable_days": "8.50",
                "rate_per_unit": "5000.00",
                "custom_fields": [
                    {"key": "cf_transport", "label": "Transport", "effect": "ADDITIVE"},
                    {"key": "cf_disc", "label": "Discount", "effect": "DEDUCTION"},
                    {"key": "cf_note", "label": "Agreement", "effect": "INFO"},
                ],
                "custom_field_values": {
                    "cf_transport": "1500.00",
                    "cf_disc": "500.00",
                    "cf_note": "Outward 0.5 + 7.5 + Return 0.5",
                },
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": day_ids[0], "allocated_amount": "14500.00"},
                    {"shooting_day_id": day_ids[1], "allocated_amount": "14500.00"},
                    {"shooting_day_id": day_ids[2], "allocated_amount": "14500.00"},
                ],
            },
            format="json",
        )
        # 8.5 × 5000 = 42,500 + 1,500 - 500 = 43,500
        self.assertEqual(rental_frac_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(rental_frac_res.data["base_amount"]), Decimal("42500.00"))
        self.assertEqual(Decimal(rental_frac_res.data["additions_total"]), Decimal("1500.00"))
        self.assertEqual(Decimal(rental_frac_res.data["deductions_total"]), Decimal("500.00"))
        self.assertEqual(Decimal(rental_frac_res.data["total_amount"]), Decimal("43500.00"))

        # 6. QUANTITY_RATE integer + fractional + custom fields
        qty_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Walkie Talkie Fleet",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "QUANTITY_RATE",
                "unit": "Walkie Sets",
                "quantity": "12.50",
                "rate_per_unit": "400.00",
                "custom_fields": [
                    {"key": "cf_bat", "label": "Extra Batteries", "effect": "ADDITIVE"},
                ],
                "custom_field_values": {"cf_bat": "500.00"},
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": day_ids[:4],
            },
            format="json",
        )
        # 12.5 × 400 = 5,000 + 500 = 5,500 / 4 = 1,375 each
        self.assertEqual(qty_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(qty_res.data["unit"], "Walkie Sets")
        self.assertEqual(Decimal(qty_res.data["quantity"]), Decimal("12.50"))
        self.assertEqual(Decimal(qty_res.data["base_amount"]), Decimal("5000.00"))
        self.assertEqual(Decimal(qty_res.data["total_amount"]), Decimal("5500.00"))
        for alloc in qty_res.data["allocations"]:
            self.assertEqual(Decimal(alloc["allocated_amount"]), Decimal("1375.00"))

        # 7. Switch pricing method cleanly via PATCH (PER_RENTAL_DAY -> TOTAL_PACKAGE) and verify cleared fields & revision snapshot
        switch_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{rental_int_res.data['id']}/"),
            {
                "pricing_method": "TOTAL_PACKAGE",
                "base_amount": "28000.00",
            },
            format="json",
        )
        self.assertEqual(switch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(switch_res.data["pricing_method"], "TOTAL_PACKAGE")
        self.assertIsNone(switch_res.data["rate_per_unit"])
        self.assertIsNone(switch_res.data["chargeable_days"])
        self.assertIsNone(switch_res.data["quantity"])
        self.assertEqual(Decimal(switch_res.data["total_amount"]), Decimal("28000.00"))

        revs = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/revisions/")
        ).data
        sw_rev = next(
            r
            for r in revs
            if r["action_type"] == "SHARED_COST_UPDATED"
            and r["item_name"] == "6-Day Outstation Rental"
        )
        self.assertEqual(
            sw_rev["previous_state"]["shared_cost_breakdown"]["pricing_method"],
            "PER_RENTAL_DAY",
        )
        self.assertEqual(
            Decimal(sw_rev["previous_state"]["shared_cost_breakdown"]["chargeable_days"]),
            Decimal("6.00"),
        )
        self.assertEqual(
            sw_rev["new_state"]["shared_cost_breakdown"]["pricing_method"],
            "TOTAL_PACKAGE",
        )

        # 8. Schedule summary equals sum of all active shared costs (15000 + 30000 + 28000 + 43500 + 5500 = 122000) without double counting
        summary_resp = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertEqual(
            Decimal(str(summary_resp["summary"]["revised_estimate"])),
            Decimal("122000.00"),
        )

    def test_pricing_methods_validation_and_cancelled_days_rejected(self):
        sid, days, cam_hire_tmpl = self._setup_schedule(total_days=4)
        day_ids = [d["id"] for d in days]

        # Cancel Day 4
        cancel_res = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/days/{day_ids[3]}/"),
            {"status": "CANCELLED", "reason": "Weather cancellation"},
            format="json",
        )
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)

        # Cancelled day rejected in PER_SHOOTING_DAY
        bad_cancel_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Cancelled Day Test",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_SHOOTING_DAY",
                "rate_per_unit": "5000.00",
                "shooting_day_ids": day_ids,
            },
            format="json",
        )
        self.assertEqual(bad_cancel_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Selecting the 3 active days succeeds with 3 × 5000 = 15000
        active_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Active Days Only",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_SHOOTING_DAY",
                "rate_per_unit": "5000.00",
                "shooting_day_ids": day_ids[:3],
            },
            format="json",
        )
        self.assertEqual(active_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(active_res.data["base_amount"]), Decimal("15000.00"))

        invalid_payloads = [
            # Negative total after deductions in PER_SHOOTING_DAY
            {
                "title": "Negative Final",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_SHOOTING_DAY",
                "rate_per_unit": "1000.00",
                "custom_fields": [{"key": "cf_d", "label": "Disc", "effect": "DEDUCTION"}],
                "custom_field_values": {"cf_d": "3500.00"},
                "shooting_day_ids": day_ids[:3],
            },
            # Missing rate_per_unit in PER_SHOOTING_DAY
            {
                "title": "Missing Daily Rate",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_SHOOTING_DAY",
                "shooting_day_ids": day_ids[:2],
            },
            # Zero chargeable_days in PER_RENTAL_DAY
            {
                "title": "Zero Rental Days",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_RENTAL_DAY",
                "chargeable_days": "0.00",
                "rate_per_unit": "5000.00",
                "shooting_day_ids": day_ids[:2],
            },
            # Zero quantity in QUANTITY_RATE
            {
                "title": "Zero Quantity",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "QUANTITY_RATE",
                "quantity": "0.00",
                "rate_per_unit": "500.00",
                "shooting_day_ids": day_ids[:2],
            },
            # Negative rate in QUANTITY_RATE
            {
                "title": "Negative Rate",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "QUANTITY_RATE",
                "quantity": "5.00",
                "rate_per_unit": "-100.00",
                "shooting_day_ids": day_ids[:2],
            },
            # Custom split mismatch with computed total
            {
                "title": "Custom Split Mismatch",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": cam_hire_tmpl.id,
                "pricing_method": "PER_RENTAL_DAY",
                "chargeable_days": "4.00",
                "rate_per_unit": "2500.00",
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": day_ids[0], "allocated_amount": "5000.00"},
                    {"shooting_day_id": day_ids[1], "allocated_amount": "4000.00"},
                ],
            },
        ]
        for bad_payload in invalid_payloads:
            bad_res = self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
                bad_payload,
                format="json",
            )
            self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST, msg=bad_payload["title"])


class ScheduleMigration0017PricingMethodsTests(TransactionTestCase):
    """Verify migration 0017 safely backfills existing Shared Costs to TOTAL_PACKAGE."""

    serialized_rollback = True

    _PRE_0017 = [
        ("budgets", "0011_consolidate_production_department_descriptions"),
        ("schedules", "0016_schedulesharedcost_custom_fields_and_breakdown"),
    ]
    _LATEST = [
        ("budgets", "0011_consolidate_production_department_descriptions"),
        ("schedules", "0017_schedulesharedcost_pricing_methods"),
    ]

    def test_migration_0017_defaults_existing_shared_costs_to_total_package(self):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(self._PRE_0017)
            executor.loader.build_graph()
            apps_pre = executor.loader.project_state(self._PRE_0017).apps

            Organization = apps_pre.get_model("accounts", "Organization")
            Production = apps_pre.get_model("productions", "Production")
            DepartmentTemplate = apps_pre.get_model("budgets", "DepartmentTemplate")
            ProductionCustomDepartment = apps_pre.get_model("budgets", "ProductionCustomDepartment")
            Schedule = apps_pre.get_model("schedules", "Schedule")
            ScheduleSubcategoryTemplate = apps_pre.get_model("schedules", "ScheduleSubcategoryTemplate")
            ScheduleSharedCost = apps_pre.get_model("schedules", "ScheduleSharedCost")

            org = Organization.objects.create(name="Mig0017 Org")
            prod = Production.objects.create(
                organization=org,
                name="Mig0017 Film",
                code="M17",
                status="ACTIVE",
                start_date=date(2026, 7, 1),
                total_budget=Decimal("1000000.00"),
            )
            dept_tmpl, _ = DepartmentTemplate.objects.get_or_create(
                code="CAMERA_M17",
                defaults={"name": "Camera M17", "sort_order": 99, "is_active": True},
            )
            prod_dept = ProductionCustomDepartment.objects.create(
                production=prod,
                department_template=dept_tmpl,
                name="",
                code="",
                description="",
                is_active=True,
                sort_order=99,
            )
            sub_tmpl = ScheduleSubcategoryTemplate.objects.create(
                department_template=dept_tmpl,
                name="Camera Hire M17",
                is_active=True,
            )
            sched = Schedule.objects.create(
                production=prod,
                schedule_number=1,
                name="Schedule 1",
                status="DRAFT",
            )
            sc = ScheduleSharedCost.objects.create(
                schedule=sched,
                production_department=prod_dept,
                subcategory_template=sub_tmpl,
                title="Pre-0017 Package",
                base_amount=Decimal("25000.00"),
                additions_total=Decimal("500.00"),
                deductions_total=Decimal("0.00"),
                total_amount=Decimal("25500.00"),
            )

            executor.migrate(self._LATEST)
            executor.loader.build_graph()
            apps_post = executor.loader.project_state(self._LATEST).apps
            PostSharedCost = apps_post.get_model("schedules", "ScheduleSharedCost")
            migrated_sc = PostSharedCost.objects.get(pk=sc.pk)
            self.assertEqual(migrated_sc.pricing_method, "TOTAL_PACKAGE")
            self.assertIsNone(migrated_sc.rate_per_unit)
            self.assertIsNone(migrated_sc.chargeable_days)
            self.assertIsNone(migrated_sc.quantity)
            self.assertEqual(migrated_sc.unit, "")
            self.assertEqual(migrated_sc.base_amount, Decimal("25000.00"))
            self.assertEqual(migrated_sc.total_amount, Decimal("25500.00"))
        finally:
            executor.migrate(self._LATEST)
