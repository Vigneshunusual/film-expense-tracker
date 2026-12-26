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
    SchedulePeriodCost,
    SchedulePeriodCostComponent,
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
        ("schedules", "0012_scheduleestimateitem_is_extension_cost_and_more"),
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


class PeriodCostBackendPhase1Tests(ScheduleModuleAPITestBase):
    """
    Phase 1 Backend verification for SchedulePeriodCost, SchedulePeriodCostComponent,
    Option A identity, calculation engine reuse, immutable revisions, deleted
    period-cost recovery, 3-level totals separation, and read-only / permission guards.
    """

    def _period_costs_url(self, prod_id, sched_id, suffix=""):
        return self._schedules_url(prod_id, f"{sched_id}/period-costs/{suffix}")

    def test_period_cost_types_optional_dates_and_rental_vs_shooting_days(self):
        self.client.force_authenticate(user=self.manager)

        sched_res = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Phase1 Sked", "planned_days_count": 2, "status": "ACTIVE"},
            format="json",
        )
        self.assertEqual(sched_res.status_code, status.HTTP_201_CREATED)
        sid = sched_res.data["id"]

        # 1. One-time software licence — NO dates required, uses unmaterialized built-in dept
        budget_count_before = DepartmentBudget.objects.filter(
            production=self.leo
        ).count()

        lic_res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "department_template_id": self.unmat_tmpl.id,
                "custom_subcategory_name": "Software Licences",
                "item_name": "DaVinci Resolve Studio",
                "period_type": "ONE_TIME_LICENCE",
                "calculation_mode": "FIXED",
                "fixed_amount": "25000.00",
                "reason": "Initial permanent licence",
            },
            format="json",
        )
        self.assertEqual(lic_res.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(lic_res.data["period_start_date"])
        self.assertIsNone(lic_res.data["period_end_date"])
        self.assertEqual(Decimal(str(lic_res.data["estimated_amount"])), Decimal("25000.00"))
        self.assertEqual(
            DepartmentBudget.objects.filter(production=self.leo).count(),
            budget_count_before,
        )

        # 2. Monthly subscription (3 months x 2000 = 6000) reusing same dept/custom subcat
        sub_res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "department_template_id": self.unmat_tmpl.id,
                "custom_subcategory_name": "software licences",
                "item_name": "Adobe Premiere Pro",
                "period_type": "MONTHLY_SUBSCRIPTION",
                "calculation_mode": "QUANTITY_RATE",
                "quantity": "3.00",
                "unit": "months",
                "rate": "2000.00",
            },
            format="json",
        )
        self.assertEqual(sub_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            sub_res.data["custom_subcategory_id"],
            lic_res.data["custom_subcategory_id"],
        )
        self.assertEqual(Decimal(str(sub_res.data["estimated_amount"])), Decimal("6000.00"))

        # 3. Date-range rental: 6 calendar days while schedule only has 2 shooting days
        rental_res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Hyderabad Camera Kit Rental",
                "period_type": "DATE_RANGE_RENTAL",
                "period_start_date": "2026-01-10",
                "period_end_date": "2026-01-15",
                "calculation_mode": "DAYS_RATE",
                "quantity": "6.00",
                "unit": "calendar days",
                "rate": "1000.00",
            },
            format="json",
        )
        self.assertEqual(rental_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(rental_res.data["estimated_amount"])), Decimal("6000.00"))

        # Verify shooting days were NOT auto-created or inflated
        detail = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(detail["shooting_days_count"], 2)
        self.assertTrue(
            all(Decimal(str(d["estimated_total"])) == Decimal("0.00") for d in detail["days"])
        )
        self.assertEqual(
            Decimal(str(detail["shooting_days_estimated_total"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(detail["period_costs_total"])),
            Decimal("37000.00"),
        )
        self.assertEqual(
            Decimal(str(detail["estimated_total"])),
            Decimal("37000.00"),
        )

        # Invalid date order rejected
        bad_date_res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Invalid Date Rental",
                "period_type": "DATE_RANGE_RENTAL",
                "period_start_date": "2026-01-15",
                "period_end_date": "2026-01-10",
                "calculation_mode": "FIXED",
                "fixed_amount": "1000.00",
            },
            format="json",
        )
        self.assertEqual(bad_date_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_zero_value_components_revision_snapshots_and_deleted_recovery(self):
        self.client.force_authenticate(user=self.owner)

        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Recovery Sked", "planned_days_count": 2, "status": "PLANNED"},
            format="json",
        ).data
        sid = sched["id"]
        self.assertTrue(sched["can_delete"])

        # Add a zero-value period cost -> immediately blocks schedule deletion & records creation rev
        zero_pc = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Zero Placeholder Licence",
                "period_type": "FIXED_SUBSCRIPTION",
                "calculation_mode": "FIXED",
                "fixed_amount": "0.00",
            },
            format="json",
        )
        self.assertEqual(zero_pc.status_code, status.HTTP_201_CREATED)
        zero_id = zero_pc.data["id"]

        sched_after_zero = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/")
        ).data
        self.assertFalse(sched_after_zero["can_delete"])
        del_sched_res = self.client.delete(
            self._schedules_url(self.leo.id, f"{sid}/")
        )
        self.assertEqual(del_sched_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Create MULTI_COMPONENT period cost -> update component -> delete -> verify recovery
        comp_res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Negotiated Drone Package",
                "period_type": "NEGOTIATED_PACKAGE",
                "calculation_mode": "MULTI_COMPONENT",
                "base_mode": "FIXED",
                "fixed_amount": "10000.00",
                "components": [
                    {"component_type": "CONVEYANCE", "label": "Transport", "amount": "1500.00"},
                    {"component_type": "OTHER", "label": "Battery Pack", "amount": "500.00"},
                ],
                "reason": "Initial package",
            },
            format="json",
        )
        self.assertEqual(comp_res.status_code, status.HTTP_201_CREATED)
        comp_id = comp_res.data["id"]
        self.assertEqual(Decimal(str(comp_res.data["base_amount"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp_res.data["components_total"])), Decimal("2000.00"))
        self.assertEqual(Decimal(str(comp_res.data["estimated_amount"])), Decimal("12000.00"))

        # Update components (add + remove) and verify snapshot captures exact components
        upd_res = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{comp_id}/"),
            {
                "components": [
                    {"component_type": "CONVEYANCE", "label": "Transport", "amount": "2500.00"},
                ],
                "reason": "Adjusted transport",
            },
            format="json",
        )
        self.assertEqual(upd_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(upd_res.data["estimated_amount"])), Decimal("12500.00"))
        self.assertEqual(Decimal(str(upd_res.data["original_estimated_amount"])), Decimal("12000.00"))

        revs = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/revisions/?period_cost_id={comp_id}")
        ).data
        self.assertEqual(len(revs), 2)
        self.assertEqual(revs[0]["action_type"], "PERIOD_COST_UPDATED")
        self.assertEqual(len(revs[0]["previous_state"]["components"]), 2)
        self.assertEqual(len(revs[0]["new_state"]["components"]), 1)
        self.assertEqual(revs[0]["new_state"]["components"][0]["label"], "Transport")
        self.assertEqual(revs[1]["action_type"], "PERIOD_COST_CREATED")

        # Delete the MULTI_COMPONENT period cost
        del_pc = self.client.delete(
            self._period_costs_url(self.leo.id, sid, f"{comp_id}/"),
            {"reason": "Cancelled vendor package"},
            format="json",
        )
        self.assertEqual(del_pc.status_code, status.HTTP_204_NO_CONTENT)

        # Verify revision filter via snapshot ID still finds all 3 revisions (CREATED, UPDATED, DELETED)
        revs_after = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/revisions/?period_cost_id={comp_id}")
        ).data
        self.assertEqual(len(revs_after), 3)
        self.assertEqual(revs_after[0]["action_type"], "PERIOD_COST_DELETED")
        self.assertIsNone(revs_after[0]["period_cost_id"])
        self.assertEqual(revs_after[0]["period_cost_id_snapshot"], comp_id)

        # Now update zero placeholder to 5000 (original remains 0) + add day item + shared cost
        self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{zero_id}/"),
            {"fixed_amount": "5000.00"},
            format="json",
        )
        sched_full = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/")
        ).data
        day1_id = sched_full["days"][0]["id"]
        day2_id = sched_full["days"][1]["id"]

        dd1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"production_department_id": self.leo_camera_dept.id},
            format="json",
        ).data
        sub1 = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{dd1['id']}/subcategories/",
            ),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{dd1['id']}/subcategories/{sub1['id']}/items/",
            ),
            {
                "item_name": "Day 1 Camera Body",
                "calculation_mode": "FIXED",
                "fixed_amount": "4000.00",
            },
            format="json",
        )
        sc_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Shared Generator",
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "total_amount": "6000.00",
                "allocation_method": "EQUAL_SPLIT",
                "shooting_day_ids": [day1_id, day2_id],
            },
            format="json",
        )
        self.assertEqual(sc_res.status_code, status.HTTP_201_CREATED)

        # Verify 3-level totals without double-counting shared cost or inflating day totals
        summary = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_original_estimate"])),
            Decimal("10000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_revised_estimate"])),
            Decimal("10000.00"),
        )
        # Deleted Negotiated Drone Package (orig=12000) + zero_id (orig=0) -> 12000 original
        self.assertEqual(
            Decimal(str(summary["summary"]["period_costs_original_estimate"])),
            Decimal("12000.00"),
        )
        # Only active zero_id (revised=5000) remains
        self.assertEqual(
            Decimal(str(summary["summary"]["period_costs_revised_estimate"])),
            Decimal("5000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["original_estimate"])),
            Decimal("22000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["revised_estimate"])),
            Decimal("15000.00"),
        )

        detail_final = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/")
        ).data
        self.assertEqual(
            Decimal(str(detail_final["shooting_days_estimated_total"])),
            Decimal("10000.00"),
        )
        self.assertEqual(
            Decimal(str(detail_final["period_costs_total"])),
            Decimal("5000.00"),
        )
        self.assertEqual(
            Decimal(str(detail_final["estimated_total"])),
            Decimal("15000.00"),
        )

    def test_period_cost_permissions_isolation_and_completed_readonly(self):
        self.client.force_authenticate(user=self.owner)
        sched_res = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Lock Test Sked", "planned_days_count": 1, "status": "ACTIVE"},
            format="json",
        )
        sid = sched_res.data["id"]

        pc = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "VFX Annual Plan",
                "period_type": "ANNUAL_SUBSCRIPTION",
                "calculation_mode": "FIXED",
                "fixed_amount": "12000.00",
            },
            format="json",
        ).data

        # Accountant can read, cannot write
        self.client.force_authenticate(user=self.accountant)
        self.assertEqual(
            self.client.get(self._period_costs_url(self.leo.id, sid)).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(
                self._period_costs_url(self.leo.id, sid),
                {
                    "production_department_id": self.leo_camera_dept.id,
                    "subcategory_template_id": self.cam_hire_tmpl.id,
                    "item_name": "Unauthorized",
                    "calculation_mode": "FIXED",
                    "fixed_amount": "100.00",
                },
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Outsider blocked
        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(
            self.client.get(self._period_costs_url(self.leo.id, sid)).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Mark schedule COMPLETED -> writes blocked
        self.client.force_authenticate(user=self.owner)
        self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/"),
            {"status": "COMPLETED"},
            format="json",
        )
        patch_locked = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{pc['id']}/"),
            {"fixed_amount": "15000.00"},
            format="json",
        )
        self.assertEqual(patch_locked.status_code, status.HTTP_400_BAD_REQUEST)
        del_locked = self.client.delete(
            self._period_costs_url(self.leo.id, sid, f"{pc['id']}/")
        )
        self.assertEqual(del_locked.status_code, status.HTTP_400_BAD_REQUEST)


class Phase1BTravelEngagementAndExtensionTests(ScheduleModuleAPITestBase):
    """
    Phase 1B regression tests verifying:
    - Chennai -> Puducherry travel-day calculation (0.5 + 7 + 0.5 = 8 chargeable days)
    - Manual quantity overrides preserved across PATCH date/rule changes & explicit recalc
    - Chronological validation across all 4 optional dates
    - Extension rate & hold-rate precedence (no silent original-rate fallback)
    - Selective batch extension-impact/apply/ with atomic rollback on error
    - Original estimate preservation on extended & standalone is_extension_cost items + recovery
    - Zero-effect ShootingDayArtist / ShootingDayEquipmentRequirement isolation
    """

    def _period_costs_url(self, prod_id, sched_id, suffix=""):
        return self._schedules_url(prod_id, f"{sched_id}/period-costs/{suffix}")

    def test_puducherry_rental_travel_days_extension_and_original_preservation(self):
        self.client.force_authenticate(user=self.manager)

        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Puducherry Shoot", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]

        # Create Camera Rental with HALF_TRAVEL_DAYS:
        # Dec 1 outward (0.5) + Dec 2-8 engagement (7) + Dec 9 return (0.5) = 8 days
        cam_res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Puducherry Camera Package",
                "period_type": "DATE_RANGE_RENTAL",
                "chargeable_day_rule": "HALF_TRAVEL_DAYS",
                "outward_travel_date": "2026-12-01",
                "period_start_date": "2026-12-02",
                "period_end_date": "2026-12-08",
                "return_travel_date": "2026-12-09",
                "engagement_days": "7.00",
                "calculation_mode": "DAYS_RATE",
                "unit": "chargeable days",
                "rate": "5000.00",
                "extension_unit_rate": "5000.00",
            },
            format="json",
        )
        self.assertEqual(cam_res.status_code, status.HTTP_201_CREATED)
        pc_id = cam_res.data["id"]
        self.assertEqual(Decimal(str(cam_res.data["quantity"])), Decimal("8.00"))
        self.assertEqual(Decimal(str(cam_res.data["outward_travel_days"])), Decimal("0.50"))
        self.assertEqual(Decimal(str(cam_res.data["return_travel_days"])), Decimal("0.50"))
        self.assertEqual(Decimal(str(cam_res.data["estimated_amount"])), Decimal("40000.00"))
        self.assertEqual(Decimal(str(cam_res.data["original_estimated_amount"])), Decimal("40000.00"))

        # Add 1 weather extension shooting day -> must NOT auto-modify camera rental
        ext_day_res = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {"count": 1},
            format="json",
        )
        self.assertEqual(ext_day_res.status_code, status.HTTP_201_CREATED)
        ext_day_id = ext_day_res.data[0]["id"]

        pc_unchanged = self.client.get(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/")
        ).data
        self.assertEqual(Decimal(str(pc_unchanged["estimated_amount"])), Decimal("40000.00"))
        self.assertEqual(Decimal(str(pc_unchanged["extension_amount"])), Decimal("0.00"))

        # Selectively extend camera rental by +1 chargeable day (at extension_unit_rate 5000)
        ext_pc_res = self.client.post(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/extend/"),
            {
                "additional_days": "1.00",
                "new_period_end_date": "2026-12-09",
                "new_return_travel_date": "2026-12-10",
                "triggered_by_shooting_day_id": ext_day_id,
                "reason": "Weather delay in Puducherry (+1 shoot day)",
            },
            format="json",
        )
        self.assertEqual(ext_pc_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(ext_pc_res.data["extension_days_added"])), Decimal("1.00"))
        self.assertEqual(Decimal(str(ext_pc_res.data["extension_amount"])), Decimal("5000.00"))
        self.assertEqual(Decimal(str(ext_pc_res.data["estimated_amount"])), Decimal("45000.00"))
        self.assertEqual(Decimal(str(ext_pc_res.data["original_estimated_amount"])), Decimal("40000.00"))

        # Summary & revisions verify Original=40000 vs Revised=45000
        summary = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertEqual(
            Decimal(str(summary["summary"]["period_costs_original_estimate"])),
            Decimal("40000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["period_costs_revised_estimate"])),
            Decimal("45000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["original_estimate"])),
            Decimal("40000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["revised_estimate"])),
            Decimal("45000.00"),
        )

        revs = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/revisions/?period_cost_id={pc_id}")
        ).data
        self.assertEqual(len(revs), 2)
        self.assertEqual(revs[0]["action_type"], "PERIOD_COST_EXTENDED")
        self.assertEqual(Decimal(str(revs[0]["previous_amount"])), Decimal("40000.00"))
        self.assertEqual(Decimal(str(revs[0]["new_amount"])), Decimal("45000.00"))

    def test_manual_quantity_override_patch_preservation_and_explicit_recalculation(self):
        self.client.force_authenticate(user=self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Override Rules", "planned_days_count": 2, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]

        # Create negotiated manual quantity 6.50 over 2026-12-01..2026-12-10
        res = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Negotiated Grip Package",
                "period_type": "DATE_RANGE_RENTAL",
                "chargeable_day_rule": "HALF_TRAVEL_DAYS",
                "is_manual_quantity_override": True,
                "outward_travel_date": "2026-12-01",
                "period_start_date": "2026-12-02",
                "period_end_date": "2026-12-08",
                "return_travel_date": "2026-12-09",
                "engagement_days": "7.00",
                "calculation_mode": "DAYS_RATE",
                "quantity": "6.50",
                "rate": "4000.00",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        pc_id = res.data["id"]
        self.assertTrue(res.data["is_manual_quantity_override"])
        self.assertEqual(Decimal(str(res.data["quantity"])), Decimal("6.50"))
        self.assertEqual(Decimal(str(res.data["estimated_amount"])), Decimal("26000.00"))

        # 1. Changing period_end_date without recalculate_quantity keeps 6.50 intact
        patch_dates = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/"),
            {
                "period_end_date": "2026-12-10",
                "return_travel_date": "2026-12-11",
            },
            format="json",
        )
        self.assertEqual(patch_dates.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(patch_dates.data["quantity"])), Decimal("6.50"))
        self.assertEqual(Decimal(str(patch_dates.data["estimated_amount"])), Decimal("26000.00"))

        # 2. Changing chargeable_day_rule without recalculate_quantity also keeps 6.50 intact
        patch_rule = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/"),
            {"chargeable_day_rule": "FULL_TRAVEL_DAYS"},
            format="json",
        )
        self.assertEqual(patch_rule.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(patch_rule.data["quantity"])), Decimal("6.50"))

        # 3. Explicit recalculate_quantity=True with engagement_days recomputes (1.0 + 7.0 + 1.0 = 9.00)
        recalc = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/"),
            {
                "chargeable_day_rule": "FULL_TRAVEL_DAYS",
                "outward_travel_days": "1.00",
                "return_travel_days": "1.00",
                "engagement_days": "7.00",
                "recalculate_quantity": True,
            },
            format="json",
        )
        self.assertEqual(recalc.status_code, status.HTTP_200_OK)
        self.assertFalse(recalc.data["is_manual_quantity_override"])
        self.assertEqual(Decimal(str(recalc.data["quantity"])), Decimal("9.00"))
        self.assertEqual(Decimal(str(recalc.data["estimated_amount"])), Decimal("36000.00"))

        # Chronological travel date violation rejected
        bad_chrono = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Bad Dates",
                "period_type": "DATE_RANGE_RENTAL",
                "outward_travel_date": "2026-12-05",
                "period_start_date": "2026-12-02",
                "calculation_mode": "FIXED",
                "fixed_amount": "1000.00",
            },
            format="json",
        )
        self.assertEqual(bad_chrono.status_code, status.HTTP_400_BAD_REQUEST)

    def test_switching_travel_rule_recalculates_with_new_rule_defaults(self):
        self.client.force_authenticate(user=self.manager)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Travel Rule Switch", "planned_days_count": 2, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]

        # Create HALF_TRAVEL_DAYS (0.50 + 7.00 + 0.50 = 8.00)
        created = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Switchable Rental",
                "period_type": "DATE_RANGE_RENTAL",
                "chargeable_day_rule": "HALF_TRAVEL_DAYS",
                "engagement_days": "7.00",
                "calculation_mode": "DAYS_RATE",
                "rate": "5000.00",
            },
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        pc_id = created.data["id"]
        self.assertEqual(Decimal(str(created.data["quantity"])), Decimal("8.00"))
        self.assertEqual(Decimal(str(created.data["estimated_amount"])), Decimal("40000.00"))

        # Switch to FULL_TRAVEL_DAYS with recalculate_quantity=True WITHOUT sending travel factors
        switched = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/"),
            {
                "chargeable_day_rule": "FULL_TRAVEL_DAYS",
                "recalculate_quantity": True,
            },
            format="json",
        )
        self.assertEqual(switched.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(switched.data["outward_travel_days"])), Decimal("1.00"))
        self.assertEqual(Decimal(str(switched.data["return_travel_days"])), Decimal("1.00"))
        self.assertEqual(Decimal(str(switched.data["quantity"])), Decimal("9.00"))
        self.assertEqual(Decimal(str(switched.data["estimated_amount"])), Decimal("45000.00"))

        # Explicitly supplied custom travel factors still take precedence over rule defaults
        custom_factors = self.client.patch(
            self._period_costs_url(self.leo.id, sid, f"{pc_id}/"),
            {
                "chargeable_day_rule": "HALF_TRAVEL_DAYS",
                "outward_travel_days": "0.25",
                "return_travel_days": "0.25",
                "recalculate_quantity": True,
            },
            format="json",
        )
        self.assertEqual(custom_factors.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(custom_factors.data["quantity"])), Decimal("7.50"))
        self.assertEqual(Decimal(str(custom_factors.data["estimated_amount"])), Decimal("37500.00"))

    def test_extension_rate_precedence_hold_rates_and_atomic_batch_rollback(self):
        self.client.force_authenticate(user=self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Artist & Batch Sked", "planned_days_count": 3, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]

        # Create non-financial artist & equipment info records (zero financial effect)
        ShootingDayArtist.objects.create(
            shooting_day_id=d1_id,
            artist_name="Lead Hero",
            artist_category=ShootingDayArtist.ArtistCategory.PRIMARY,
        )
        ShootingDayEquipmentRequirement.objects.create(
            shooting_day_id=d1_id,
            equipment_type=ShootingDayEquipmentRequirement.EquipmentType.CAMERA,
            equipment_name="ARRI Alexa",
        )

        # Artist with shoot-day rate (25,000 x 3 = 75,000) + hold-day rate (10,000 x 4 = 40,000)
        # Note: extension_unit_rate intentionally left NULL to verify rate precedence enforcement
        artist_pc = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "department_template_id": self.unmat_tmpl.id,
                "custom_subcategory_name": "Lead Cast Agreements",
                "item_name": "Lead Actor Engagement",
                "period_type": "ENGAGEMENT_PERIOD",
                "calculation_mode": "DAYS_RATE",
                "quantity": "3.00",
                "rate": "25000.00",
                "hold_days": "4.00",
                "hold_rate": "10000.00",
            },
            format="json",
        )
        self.assertEqual(artist_pc.status_code, status.HTTP_201_CREATED)
        artist_id = artist_pc.data["id"]
        self.assertEqual(Decimal(str(artist_pc.data["base_amount"])), Decimal("75000.00"))
        self.assertEqual(Decimal(str(artist_pc.data["hold_amount"])), Decimal("40000.00"))
        self.assertEqual(Decimal(str(artist_pc.data["estimated_amount"])), Decimal("115000.00"))

        # Flat retainer crew (never auto-extended)
        retainer_pc = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "department_template_id": self.unmat_tmpl.id,
                "custom_subcategory_name": "Lead Cast Agreements",
                "item_name": "Stunt Coordinator Flat Buyout",
                "period_type": "FLAT_RETAINER",
                "calculation_mode": "FIXED",
                "fixed_amount": "50000.00",
            },
            format="json",
        ).data

        # Silently extending without override_rate / extension_unit_rate / use_existing_rate=True fails
        silent_ext = self.client.post(
            self._period_costs_url(self.leo.id, sid, f"{artist_id}/extend/"),
            {"additional_days": "1.00"},
            format="json",
        )
        self.assertEqual(silent_ext.status_code, status.HTTP_400_BAD_REQUEST)

        # Silent hold extension without override_hold_rate or use_existing_hold_rate=True fails
        silent_hold_ext = self.client.post(
            self._period_costs_url(self.leo.id, sid, f"{artist_id}/extend/"),
            {"additional_hold_days": "1.00"},
            format="json",
        )
        self.assertEqual(silent_hold_ext.status_code, status.HTTP_400_BAD_REQUEST)

        # Atomic batch rollback test: entry #1 valid (artist +1 shoot @ override 30,000),
        # entry #2 invalid (retainer additional_days=1 without rate) -> whole batch rolls back
        ext_day = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {"count": 1},
            format="json",
        ).data[0]

        batch_fail = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/extension-impact/apply/"),
            {
                "triggered_by_shooting_day_id": ext_day["id"],
                "extensions": [
                    {
                        "period_cost_id": artist_id,
                        "additional_days": "1.00",
                        "override_rate": "30000.00",
                    },
                    {
                        "period_cost_id": retainer_pc["id"],
                        "additional_days": "1.00",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(batch_fail.status_code, status.HTTP_400_BAD_REQUEST)

        # Confirm entry #1 rolled back cleanly
        artist_after_fail = self.client.get(
            self._period_costs_url(self.leo.id, sid, f"{artist_id}/")
        ).data
        self.assertEqual(Decimal(str(artist_after_fail["estimated_amount"])), Decimal("115000.00"))
        self.assertEqual(
            ScheduleEstimateRevision.objects.filter(
                period_cost_id=artist_id,
                action_type=ScheduleEstimateRevision.ActionType.PERIOD_COST_EXTENDED,
            ).count(),
            0,
        )

        # Valid selective batch: extend artist (+1 shoot day at override 28,000 + 1 hold day via use_existing_hold_rate)
        # while Stunt Coordinator Flat Buyout remains untouched at 50,000
        batch_ok = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/extension-impact/apply/"),
            {
                "triggered_by_shooting_day_id": ext_day["id"],
                "reason": "Weather hold + 1 extra shoot day",
                "extensions": [
                    {
                        "period_cost_id": artist_id,
                        "additional_days": "1.00",
                        "override_rate": "28000.00",
                        "additional_hold_days": "1.00",
                        "use_existing_hold_rate": True,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(batch_ok.status_code, status.HTTP_200_OK)
        updated_artist = batch_ok.data["updated_period_costs"][0]
        # 115,000 + 28,000 + 10,000 = 153,000 revised; 115,000 original
        self.assertEqual(Decimal(str(updated_artist["estimated_amount"])), Decimal("153000.00"))
        self.assertEqual(Decimal(str(updated_artist["original_estimated_amount"])), Decimal("115000.00"))
        self.assertEqual(Decimal(str(batch_ok.data["shooting_days_estimated_total"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(batch_ok.data["period_costs_total"])), Decimal("203000.00"))

    def test_standalone_extension_only_cost_deletion_recovery_preserves_original_zero(self):
        self.client.force_authenticate(user=self.owner)
        sched = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Standalone Ext Recovery", "planned_days_count": 1, "status": "ACTIVE"},
            format="json",
        ).data
        sid = sched["id"]
        d1_id = sched["days"][0]["id"]

        # Baseline period cost = 40,000
        self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Base Rental",
                "period_type": "DATE_RANGE_RENTAL",
                "calculation_mode": "FIXED",
                "fixed_amount": "40000.00",
            },
            format="json",
        )

        ext_day_id = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {"count": 1},
            format="json",
        ).data[0]["id"]

        # Standalone extension-only period cost = 5,000 (original must be 0.00)
        ext_pc = self.client.post(
            self._period_costs_url(self.leo.id, sid),
            {
                "production_department_id": self.leo_camera_dept.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "item_name": "Extra Rain Protection Kit",
                "period_type": "OTHER",
                "calculation_mode": "FIXED",
                "fixed_amount": "5000.00",
                "is_extension_cost": True,
                "triggered_by_shooting_day_id": ext_day_id,
            },
            format="json",
        )
        self.assertEqual(ext_pc.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(ext_pc.data["original_estimated_amount"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(ext_pc.data["estimated_amount"])), Decimal("5000.00"))

        # Standalone extension-only daily item = 2,000 (original must be 0.00)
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

        # Delete the standalone extension period cost -> verify recovered Original stays 40,000 (NOT 45,000)
        del_ext_pc = self.client.delete(
            self._period_costs_url(self.leo.id, sid, f"{ext_pc.data['id']}/"),
            {"reason": "No longer needed"},
            format="json",
        )
        self.assertEqual(del_ext_pc.status_code, status.HTTP_204_NO_CONTENT)

        summary = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertFalse(summary["summary"]["has_ambiguous_history"])
        self.assertEqual(
            Decimal(str(summary["summary"]["period_costs_original_estimate"])),
            Decimal("40000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["period_costs_revised_estimate"])),
            Decimal("40000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_original_estimate"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["shooting_days_revised_estimate"])),
            Decimal("2000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["original_estimate"])),
            Decimal("40000.00"),
        )
        self.assertEqual(
            Decimal(str(summary["summary"]["revised_estimate"])),
            Decimal("42000.00"),
        )

        # Also delete standalone extension-only ScheduleEstimateItem -> recovered Original remains 0.00
        del_ext_item = self.client.delete(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{ext_day_id}/departments/{dd_ext['id']}/items/{ext_day_item_id}/",
            ),
            {"reason": "Removed extension day crew"},
            format="json",
        )
        self.assertEqual(del_ext_item.status_code, status.HTTP_200_OK)

        summary_after_day_del = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/estimate-summary/")
        ).data
        self.assertFalse(summary_after_day_del["summary"]["has_ambiguous_history"])
        self.assertEqual(
            Decimal(str(summary_after_day_del["summary"]["shooting_days_original_estimate"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(summary_after_day_del["summary"]["shooting_days_revised_estimate"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(summary_after_day_del["summary"]["original_estimate"])),
            Decimal("40000.00"),
        )
        self.assertEqual(
            Decimal(str(summary_after_day_del["summary"]["revised_estimate"])),
            Decimal("40000.00"),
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
