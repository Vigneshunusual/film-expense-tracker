from datetime import date
from decimal import Decimal
from unittest.mock import patch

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
    ScheduleSubcategory,
    ScheduleSubcategoryTemplate,
    ShootingDay,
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

        # Budget departments owned by Budget Module for LEO
        self.leo_camera_budget = self._create_budget_dept(
            production=self.leo,
            department_template=self.camera_tmpl,
            allocated_amount=Decimal("1000000.00"),
            is_active=True,
            sort_order=10,
        )
        self.leo_lighting_budget = self._create_budget_dept(
            production=self.leo,
            department_template=self.lighting_tmpl,
            allocated_amount=Decimal("500000.00"),
            is_active=True,
            sort_order=20,
        )
        self.leo_drone_budget = self._create_budget_dept(
            production=self.leo,
            name="Drone Unit",
            code="DRONE_UNIT",
            allocated_amount=Decimal("250000.00"),
            is_active=True,
            sort_order=200,
        )
        self.leo_inactive_budget = self._create_budget_dept(
            production=self.leo,
            department_template=self.food_tmpl,
            allocated_amount=Decimal("300000.00"),
            is_active=False,
            sort_order=30,
        )

        # Budget departments for VIKRAM & Completed & Other Org
        self.vikram_camera_budget = self._create_budget_dept(
            production=self.vikram,
            department_template=self.camera_tmpl,
            allocated_amount=Decimal("400000.00"),
            is_active=True,
            sort_order=10,
        )
        self.completed_camera_budget = self._create_budget_dept(
            production=self.completed_prod,
            department_template=self.camera_tmpl,
            allocated_amount=Decimal("100000.00"),
            is_active=True,
            sort_order=10,
        )
        self.other_org_camera_budget = self._create_budget_dept(
            production=self.other_org_prod,
            department_template=self.camera_tmpl,
            allocated_amount=Decimal("100000.00"),
            is_active=True,
            sort_order=10,
        )

    def _create_budget_dept(
        self,
        *,
        production,
        department_template=None,
        name="",
        code="",
        allocated_amount=Decimal("0.00"),
        is_active=True,
        sort_order=0,
    ):
        if department_template is not None:
            identity, _ = ProductionCustomDepartment.objects.get_or_create(
                production=production,
                department_template=department_template,
                defaults={
                    "name": "",
                    "code": "",
                    "description": "",
                    "is_active": True,
                    "sort_order": sort_order,
                },
            )
        else:
            identity = ProductionCustomDepartment.objects.create(
                production=production,
                department_template=None,
                name=name,
                code=code,
                description="",
                is_active=True,
                sort_order=sort_order,
            )
        return DepartmentBudget.objects.create(
            production=production,
            custom_department=identity,
            allocated_amount=allocated_amount,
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

    def test_available_departments_come_exclusively_from_active_budget_departments(self):
        self.client.force_authenticate(self.manager)
        res = self.client.get(self._schedules_url(self.leo.id, "departments/"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        dept_ids = {d["department_budget_id"] for d in res.data}
        self.assertEqual(
            dept_ids,
            {
                self.leo_camera_budget.id,
                self.leo_lighting_budget.id,
                self.leo_drone_budget.id,
            },
        )
        self.assertNotIn(self.leo_inactive_budget.id, dept_ids)
        self.assertNotIn(self.vikram_camera_budget.id, dept_ids)

        drone_entry = next(
            d for d in res.data if d["department_budget_id"] == self.leo_drone_budget.id
        )
        self.assertTrue(drone_entry["is_custom"])
        self.assertIsNone(drone_entry["department_template_id"])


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
            {"department_budget_id": self.leo_camera_budget.id},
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
    def test_budget_department_rules_and_budget_untouched(self):
        self.client.force_authenticate(self.manager)
        sched1 = self.client.post(
            self._schedules_url(self.leo.id),
            {"name": "Schedule 1", "planned_days_count": 3},
            format="json",
        ).data
        sid = sched1["id"]
        day1_id = sched1["days"][0]["id"]
        day2_id = sched1["days"][1]["id"]

        # Built-in Budget dept works
        r_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        )
        self.assertEqual(r_cam.status_code, status.HTTP_201_CREATED)

        # Custom Budget dept (Drone Unit) works, returns no built-in templates
        r_drone = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"department_budget_id": self.leo_drone_budget.id},
            format="json",
        )
        self.assertEqual(r_drone.status_code, status.HTTP_201_CREATED)
        self.assertTrue(r_drone.data["is_custom"])
        self.assertEqual(r_drone.data["available_subcategory_templates"], [])

        # Built-in subcategory template rejected on custom Budget dept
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
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        )
        self.assertEqual(r_dup_dept.status_code, status.HTTP_400_BAD_REQUEST)

        # Same dept allowed on Day 2
        r_day2_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        )
        self.assertEqual(r_day2_cam.status_code, status.HTTP_201_CREATED)

        # Inactive or cross-production DepartmentBudget rejected
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
                {"department_budget_id": self.leo_inactive_budget.id},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
                {"department_budget_id": self.vikram_camera_budget.id},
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
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        ).data
        dd_s1_d2 = self.client.post(
            self._schedules_url(self.leo.id, f"{sched1['id']}/days/{s1_d2}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        ).data
        dd_s2_d1 = self.client.post(
            self._schedules_url(self.leo.id, f"{sched2['id']}/days/{s2_d1}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        ).data
        dd_vik = self.client.post(
            self._schedules_url(self.vikram.id, f"{vik_sched['id']}/days/{v_d1}/departments/"),
            {"department_budget_id": self.vikram_camera_budget.id},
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

        # Saved once in LEO's production custom subcategory library
        self.assertEqual(
            ScheduleCustomSubcategory.objects.filter(
                production=self.leo, department_budget=self.leo_camera_budget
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
                "department_budget_id": self.leo_camera_budget.id,
                "name": "special camera rig",
            },
            format="json",
        )
        self.assertEqual(dup_custom.status_code, status.HTTP_400_BAD_REQUEST)

        collide_builtin = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "department_budget_id": self.leo_camera_budget.id,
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

        # 1. Create custom department and save a ₹0.00 DepartmentBudget record.
        custom_resp = self.client.post(
            f"/api/productions/{self.leo.id}/budgets/custom-departments/",
            {"name": "Aerial Rig"},
            format="json",
        )
        self.assertEqual(custom_resp.status_code, status.HTTP_201_CREATED)
        aerial_cd_id = custom_resp.data["custom_department_id"]

        aerial_cd = ProductionCustomDepartment.objects.get(pk=aerial_cd_id)
        aerial_budget = DepartmentBudget.objects.create(
            production=self.leo,
            custom_department=aerial_cd,
            allocated_amount=Decimal("0.00"),
            is_active=True,
            sort_order=aerial_cd.sort_order,
        )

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
            {"department_budget_id": aerial_budget.id},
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
                "department_budget_id": aerial_budget.id,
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

        # Also add active Camera on Day 1 and create an inactive custom subcategory under Aerial Rig
        # before deactivation to test _copy_day_structure and update_production_custom_subcategory.
        cam_dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day1_id}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        )
        self.assertEqual(cam_dd.status_code, status.HTTP_201_CREATED)
        inactive_csub = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "department_budget_id": aerial_budget.id,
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

        # 3. Deactivate custom department via Budget API (DepartmentBudget.is_active stays True).
        deact = self.client.delete(
            f"/api/productions/{self.leo.id}/budgets/custom-departments/{aerial_cd_id}/"
        )
        self.assertEqual(deact.status_code, status.HTTP_200_OK)
        self.assertFalse(deact.data["is_department_active"])
        aerial_budget.refresh_from_db()
        self.assertTrue(aerial_budget.is_active)

        # 4. Excluded from available Schedule departments.
        avail_after_deact = self.client.get(
            self._schedules_url(self.leo.id, "departments/")
        )
        self.assertEqual(avail_after_deact.status_code, status.HTTP_200_OK)
        self.assertNotIn(
            aerial_budget.id,
            [d["department_budget_id"] for d in avail_after_deact.data],
        )

        # 5. Rejected when adding to another shooting day (Day 2), saving an existing estimate,
        # adding a subcategory to the existing day department, adding/editing an item,
        # reactivating a reusable custom subcategory, creating a custom subcategory, or creating a shared cost.
        add_day2 = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/departments/"),
            {"department_budget_id": aerial_budget.id},
            format="json",
        )
        self.assertEqual(add_day2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("DEPARTMENT_BUDGET_NOT_FOUND", str(add_day2.data))

        # 5A. save_day_department_estimate() rejected under inactive department.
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

        # 5B. add_subcategory_to_day_department() & create_estimate_item() rejected under inactive department.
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

        # 5C. update_production_custom_subcategory() reactivation rejected under inactive department.
        react_csub = self.client.patch(
            self._schedules_url(
                self.leo.id, f"custom-subcategories/{inactive_csub_id}/"
            ),
            {"is_active": True},
            format="json",
        )
        self.assertEqual(react_csub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("INACTIVE_DEPARTMENT", str(react_csub.data))

        # 5D. _copy_day_structure() copies active departments (Camera) and skips inactive (Aerial Rig).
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
        copied_dept_budget_ids = [
            d["department_budget_id"] for d in ext_resp.data[0]["departments"]
        ]
        self.assertIn(self.leo_camera_budget.id, copied_dept_budget_ids)
        self.assertNotIn(aerial_budget.id, copied_dept_budget_ids)

        # 6. Rejected when creating a new custom subcategory under it.
        new_csub = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "department_budget_id": aerial_budget.id,
                "name": "Blocked New Subcat",
            },
            format="json",
        )
        self.assertEqual(new_csub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("DEPARTMENT_BUDGET_NOT_FOUND", str(new_csub.data))

        # 7. Rejected as a new shared-cost target.
        new_shared = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "department_budget_id": aerial_budget.id,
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
        self.assertIn("DEPARTMENT_BUDGET_NOT_FOUND", str(new_shared.data))

        # 8. Historical Schedule records remain completely readable & intact.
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
        comp_read = self.client.get(
            self._schedules_url(self.leo.id, f"{sid}/comparison/")
        )
        self.assertEqual(comp_read.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Decimal(comp_read.data["summary"]["original_estimate"]),
            Decimal("16000.00"),
        )

        # 9. Restoring the custom department restores Schedule availability and write operations.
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
            aerial_budget.id,
            [d["department_budget_id"] for d in avail_after_restore.data],
        )

        react_csub_ok = self.client.patch(
            self._schedules_url(
                self.leo.id, f"custom-subcategories/{inactive_csub_id}/"
            ),
            {"is_active": True},
            format="json",
        )
        self.assertEqual(react_csub_ok.status_code, status.HTTP_200_OK)

        add_sub_ok = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/subcategories/",
            ),
            {"name": "Restored Extra Subcat"},
            format="json",
        )
        self.assertEqual(add_sub_ok.status_code, status.HTTP_201_CREATED)

        current_subs = self.client.get(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/estimate/",
            )
        ).data["subcategories"]
        est_payload_subs = [
            {
                "id": sub["id"],
                "items": (
                    [
                        {
                            "item_name": "Updated Rig Package",
                            "calculation_mode": "FIXED",
                            "fixed_amount": "14000.00",
                        }
                    ]
                    if sub["id"] == hist_sub_id
                    else sub["items"]
                ),
            }
            for sub in current_subs
        ]
        est_put_ok = self.client.put(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{day1_id}/departments/{hist_dd_id}/estimate/",
            ),
            {"subcategories": est_payload_subs},
            format="json",
        )
        self.assertEqual(est_put_ok.status_code, status.HTTP_200_OK)

        ext_ok = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/"),
            {
                "count": 1,
                "copy_structure_from_day_id": day1_id,
                "include_amounts": False,
            },
            format="json",
        )
        self.assertEqual(ext_ok.status_code, status.HTTP_201_CREATED)
        self.assertIn(
            aerial_budget.id,
            [d["department_budget_id"] for d in ext_ok.data[0]["departments"]],
        )

        add_day2_ok = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{day2_id}/departments/"),
            {"department_budget_id": aerial_budget.id},
            format="json",
        )
        self.assertEqual(add_day2_ok.status_code, status.HTTP_201_CREATED)

        new_csub_ok = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {
                "department_budget_id": aerial_budget.id,
                "name": "Restored Subcat",
            },
            format="json",
        )
        self.assertEqual(new_csub_ok.status_code, status.HTTP_201_CREATED)

        new_shared_ok = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "department_budget_id": aerial_budget.id,
                "custom_subcategory_name": "Restored Shared Sub",
                "title": "Restored Shared Cost",
                "total_amount": "5000.00",
                "allocations": [
                    {"shooting_day_id": day2_id, "allocated_amount": "5000.00"}
                ],
            },
            format="json",
        )
        self.assertEqual(new_shared_ok.status_code, status.HTTP_201_CREATED)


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
            {"department_budget_id": self.leo_camera_budget.id},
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
        # Sub 1 = 5000 + 16000 + 30000 = 51000
        # Sub 2 = 2000 + 6000 + (10000 + 500 + 200 + 350 = 11050) = 19050
        # Total = 70050.00
        self.assertEqual(Decimal(res.data["subcategories"][0]["subtotal"]), Decimal("51000.00"))
        self.assertEqual(Decimal(res.data["subcategories"][1]["subtotal"]), Decimal("19050.00"))
        self.assertEqual(Decimal(res.data["department_total"]), Decimal("70050.00"))
        self.assertEqual(Decimal(res.data["day_total"]), Decimal("70050.00"))

        # Partial PATCH on one item merges missing fields cleanly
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

        # Reject invalid inputs (negative / non-multi with components)
        bad_neg = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1}/departments/{dd['id']}/subcategories/{res.data['subcategories'][0]['id']}/items/",
            ),
            {
                "item_name": "Bad Neg",
                "calculation_mode": "FIXED",
                "fixed_amount": "-10.00",
            },
            format="json",
        )
        self.assertEqual(bad_neg.status_code, status.HTTP_400_BAD_REQUEST)

    def test_db_uniqueness_constraints_protect_concurrency(self):
        s1 = Schedule.objects.create(production=self.leo, schedule_number=1, name="Sked 1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Schedule.objects.create(production=self.leo, schedule_number=1, name="Sked Dup")

        ShootingDay.objects.create(schedule=s1, day_number=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ShootingDay.objects.create(schedule=s1, day_number=1)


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
                "department_budget_id": self.leo_camera_budget.id,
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

        # Schedule total equals 100.00 exactly (no double-counting!)
        detail = self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data
        self.assertEqual(Decimal(detail["estimated_total"]), Decimal("100.00"))

        # Linked estimate item cannot be mutated directly via item PATCH/DELETE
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

        # Custom split mismatch rejected; valid custom split update via /shared-costs/<id>/ works
        sc_id = sc_res.data["id"]
        mismatch = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "30000.00",
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": d1, "allocated_amount": "10000.00"},
                    {"shooting_day_id": d2, "allocated_amount": "10000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST)

        valid_upd = self.client.patch(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/"),
            {
                "total_amount": "30000.00",
                "allocation_method": "CUSTOM",
                "allocations": [
                    {"shooting_day_id": d1, "allocated_amount": "12000.00"},
                    {"shooting_day_id": d2, "allocated_amount": "8000.00"},
                    {"shooting_day_id": d3, "allocated_amount": "10000.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(valid_upd.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Decimal(self.client.get(self._schedules_url(self.leo.id, f"{sid}/")).data["estimated_total"]),
            Decimal("30000.00"),
        )

        # Reject cross-schedule shooting day and cancelled shooting day
        s2_d1 = sched2["days"][0]["id"]
        cross_sched = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Cross Schedule Attempt",
                "department_budget_id": self.leo_lighting_budget.id,
                "subcategory_template_id": self.light_hire_tmpl.id,
                "total_amount": "5000.00",
                "shooting_day_ids": [d4, s2_d1],
            },
            format="json",
        )
        self.assertEqual(cross_sched.status_code, status.HTTP_400_BAD_REQUEST)

        # Delete shared cost cleans up allocations and brings total back to 0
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


class RevisionAndComparisonTest(ScheduleModuleAPITestBase):
    def test_revision_immutability_and_comparison_not_recorded(self):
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
            {"department_budget_id": self.leo_camera_budget.id},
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

        # Screen 5 comparison preserves original & revised estimate, NOT_RECORDED actuals
        comp = self.client.get(self._schedules_url(self.leo.id, f"{sid}/comparison/"))
        self.assertEqual(comp.status_code, status.HTTP_200_OK)
        self.assertFalse(comp.data["has_expense_module"])
        self.assertEqual(Decimal(comp.data["summary"]["original_estimate"]), Decimal("60000.00"))
        self.assertEqual(Decimal(comp.data["summary"]["revised_estimate"]), Decimal("70000.00"))
        self.assertIsNone(comp.data["summary"]["actual_amount"])
        self.assertIsNone(comp.data["summary"]["variance"])
        self.assertEqual(comp.data["summary"]["recording_status"], "NOT_RECORDED")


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
        d1, d2 = sched["days"][0]["id"], sched["days"][1]["id"]

        dd_cam = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        ).data
        dd_vik = None
        vik_sched = self.client.post(
            self._schedules_url(self.vikram.id),
            {"name": "Vikram Sked", "planned_days_count": 1},
            format="json",
        ).data
        vik_cam_custom = self.client.post(
            self._schedules_url(self.vikram.id, "custom-subcategories/"),
            {"department_budget_id": self.vikram_camera_budget.id, "name": "Vikram Rig"},
            format="json",
        ).data

        leo_custom_sub_1 = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {"department_budget_id": self.leo_camera_budget.id, "name": "Special Rig A"},
            format="json",
        ).data
        leo_custom_sub_2 = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {"department_budget_id": self.leo_camera_budget.id, "name": "Special Rig B"},
            format="json",
        ).data
        leo_light_custom = self.client.post(
            self._schedules_url(self.leo.id, "custom-subcategories/"),
            {"department_budget_id": self.leo_lighting_budget.id, "name": "Light Rig"},
            format="json",
        ).data

        url = self._schedules_url(
            self.leo.id, f"{sid}/days/{d1}/departments/{dd_cam['id']}/estimate/"
        )

        # Initial PUT with one built-in subcategory + one custom subcategory + two items each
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

        # 1. Valid update with matching built-in template ID & omitted source on custom ID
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

        # 2. Reject mismatched built-in template ID on existing built-in subcategory
        bad_tmpl_swap = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "subcategory_template_id": self.cam_batta_tmpl.id,
                        "items": [],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(bad_tmpl_swap.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Reject custom subcategory ID submitted for existing built-in subcategory
        bad_builtin_to_custom = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": builtin_sub_id,
                        "custom_subcategory_id": leo_custom_sub_1["id"],
                        "items": [],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(bad_builtin_to_custom.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Reject different custom subcategory ID submitted for existing custom subcategory
        bad_custom_swap = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": custom_sub_row_id,
                        "custom_subcategory_id": leo_custom_sub_2["id"],
                        "items": [],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(bad_custom_swap.status_code, status.HTTP_400_BAD_REQUEST)

        # 5. Reject built-in template ID submitted for existing custom subcategory
        bad_custom_to_builtin = self.client.put(
            url,
            {
                "subcategories": [
                    {
                        "id": custom_sub_row_id,
                        "subcategory_template_id": self.cam_batta_tmpl.id,
                        "items": [],
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(bad_custom_to_builtin.status_code, status.HTTP_400_BAD_REQUEST)

        # 6. Reject cross-department & cross-production sources
        self.assertEqual(
            self.client.put(
                url,
                {
                    "subcategories": [
                        {
                            "id": builtin_sub_id,
                            "subcategory_template_id": self.light_hire_tmpl.id,
                            "items": [],
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.put(
                url,
                {
                    "subcategories": [
                        {
                            "id": custom_sub_row_id,
                            "custom_subcategory_id": leo_light_custom["id"],
                            "items": [],
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.put(
                url,
                {
                    "subcategories": [
                        {
                            "id": custom_sub_row_id,
                            "custom_subcategory_id": vik_cam_custom["id"],
                            "items": [],
                        }
                    ]
                },
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Failed validations did not delete any existing subcategories or items!
        after_failures = self.client.get(url).data
        self.assertEqual(len(after_failures["subcategories"]), 2)
        self.assertEqual(Decimal(after_failures["department_total"]), Decimal("49000.00"))

        # 7. Validation failure mid-payload rolls back atomically (zero partial deletes!)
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

        # 8. Intentional PUT full-replacement removes omitted subcategory & omitted item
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

        # Transition Day 1 -> IN_PROGRESS, Day 2 -> COMPLETED; Day 3 stays PLANNED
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

        # Day 1 IN_PROGRESS accepts department estimates and rolls into Schedule total
        dd = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1}/departments/"),
            {"department_budget_id": self.leo_camera_budget.id},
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
            department_budget=self.leo_camera_budget,
            name="Camera",
        )
        valid_dd.full_clean()
        valid_dd.save()

        # Cross-production DepartmentBudget rejected on ScheduleDayDepartment.full_clean()
        cross_prod_dd = ScheduleDayDepartment(
            shooting_day=day,
            department_budget=self.vikram_camera_budget,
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
            department_budget=self.leo_camera_budget,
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

        # Template attached to custom Budget department rejected by full_clean()
        custom_dd = ScheduleDayDepartment.objects.create(
            shooting_day=day,
            department_budget=self.leo_drone_budget,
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
            department_budget=self.vikram_camera_budget,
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
            department_budget=self.leo_lighting_budget,
            name="LEO Light Custom",
        )
        cross_dept_custom_sub = ScheduleSubcategory(
            day_department=valid_dd,
            custom_subcategory=leo_light_custom,
            name="LEO Light Custom",
        )
        with self.assertRaises(DjangoValidationError):
            cross_dept_custom_sub.full_clean()


class ScheduleMigration0003SafetyTests(TransactionTestCase):
    serialized_rollback = True

    @classmethod
    def setUpClass(cls):
        executor = MigrationExecutor(connection)
        executor.migrate(
            [
                ("budgets", "0007_unique_dept_budget_name_ci"),
                ("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot"),
            ]
        )
        super().setUpClass()

    def test_migration_0003_preserves_builtin_and_custom_departments_forward_and_reverse(
        self,
    ):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("schedules", "0002_seed_subcategory_library")])
            executor.loader.build_graph()
            old_apps = executor.loader.project_state(
                [("schedules", "0002_seed_subcategory_library")]
            ).apps

            OldOrg = old_apps.get_model("accounts", "Organization")
            OldProd = old_apps.get_model("productions", "Production")
            OldDeptTmpl = old_apps.get_model("budgets", "DepartmentTemplate")
            OldDeptBudget = old_apps.get_model("budgets", "DepartmentBudget")
            OldSubTmpl = old_apps.get_model("schedules", "ScheduleSubcategoryTemplate")
            OldSched = old_apps.get_model("schedules", "Schedule")
            OldDay = old_apps.get_model("schedules", "ShootingDay")
            OldCustomDept = old_apps.get_model("schedules", "ScheduleCustomDepartment")
            OldDayDept = old_apps.get_model("schedules", "ScheduleDayDepartment")
            OldSharedCost = old_apps.get_model("schedules", "ScheduleSharedCost")

            org = OldOrg.objects.create(name="Mig Safety Org")
            prod_a = OldProd.objects.create(
                organization=org,
                name="Prod A",
                code="MGA-01",
                status="ACTIVE",
                start_date=date(2026, 5, 1),
                total_budget=Decimal("5000000.00"),
            )
            prod_b = OldProd.objects.create(
                organization=org,
                name="Prod B",
                code="MGB-01",
                status="PLANNED",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("2000000.00"),
            )

            cam_tmpl = OldDeptTmpl.objects.get(code="CAMERA")
            light_tmpl = OldDeptTmpl.objects.get(code="LIGHTING")
            cam_sub_tmpl = OldSubTmpl.objects.filter(department_template=cam_tmpl).first()

            # Prod A already has Camera DepartmentBudget with non-zero allocation;
            # Prod A does NOT yet have Lighting DepartmentBudget;
            # Prod A and Prod B each have a custom ScheduleCustomDepartment.
            prod_a_cam_budget = OldDeptBudget.objects.create(
                production=prod_a,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
                allocated_amount=Decimal("900000.00"),
                is_active=True,
                sort_order=10,
            )
            prod_b_cam_budget = OldDeptBudget.objects.create(
                production=prod_b,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
                allocated_amount=Decimal("400000.00"),
                is_active=True,
                sort_order=10,
            )

            prod_a_existing_custom_budget = OldDeptBudget.objects.create(
                production=prod_a,
                department_template=None,
                name="Underwater VFX",
                code="UNDERWATER_VFX",
                description="Existing Budget custom dept",
                allocated_amount=Decimal("275000.00"),
                is_active=True,
                sort_order=140,
            )
            prod_a_blank_desc_budget = OldDeptBudget.objects.create(
                production=prod_a,
                department_template=None,
                name="Special Rain Rig",
                code="SPECIAL_RAIN_RIG",
                description="",
                allocated_amount=Decimal("180000.00"),
                is_active=False,
                sort_order=145,
            )
            prod_a_independent_custom_budget = OldDeptBudget.objects.create(
                production=prod_a,
                department_template=None,
                name="Budget-Only Special Dept",
                code="BUDGET_ONLY_DEPT",
                description="Created independently in Budget",
                allocated_amount=Decimal("125000.00"),
                is_active=True,
                sort_order=160,
            )

            custom_a = OldCustomDept.objects.create(
                production=prod_a,
                name="Aerial Drone Unit",
                code="AERIAL_DRONE_UNIT",
                description="Prod A Aerial Unit",
                is_active=True,
                sort_order=110,
            )
            unused_custom_a = OldCustomDept.objects.create(
                production=prod_a,
                name="Stunt Riggers",
                code="STUNT_RIGGERS_CUSTOM",
                description="Unused stunt rigging department",
                is_active=True,
                sort_order=135,
            )
            unused_inactive_custom_a = OldCustomDept.objects.create(
                production=prod_a,
                name="Legacy Standby Unit",
                code="LEGACY_STANDBY",
                description="Inactive unused custom department",
                is_active=False,
                sort_order=150,
            )
            matching_custom_a = OldCustomDept.objects.create(
                production=prod_a,
                name="underwater vfx",
                code="UNDERWATER_VFX_DUP",
                description="Different Schedule description",
                is_active=False,
                sort_order=999,
            )
            matching_blank_desc_custom_a = OldCustomDept.objects.create(
                production=prod_a,
                name="special rain rig",
                code="RAIN_RIG_SCHED",
                description="Backfilled from Schedule custom dept",
                is_active=True,
                sort_order=888,
            )
            custom_b = OldCustomDept.objects.create(
                production=prod_b,
                name="Underwater Unit",
                code="UNDERWATER_UNIT",
                description="Prod B Underwater Unit",
                is_active=True,
                sort_order=120,
            )

            sched_a = OldSched.objects.create(
                production=prod_a, schedule_number=1, name="Sched A"
            )
            day_a = OldDay.objects.create(schedule=sched_a, day_number=1)
            sched_b = OldSched.objects.create(
                production=prod_b, schedule_number=1, name="Sched B"
            )
            day_b = OldDay.objects.create(schedule=sched_b, day_number=1)

            dd_a_cam = OldDayDept.objects.create(
                shooting_day=day_a,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
            )
            dd_a_light = OldDayDept.objects.create(
                shooting_day=day_a,
                department_template=light_tmpl,
                name="Lighting",
                code="LIGHTING",
            )
            dd_a_custom = OldDayDept.objects.create(
                shooting_day=day_a,
                custom_department=custom_a,
                name="Aerial Drone Unit",
                code="AERIAL_DRONE_UNIT",
            )
            dd_b_custom = OldDayDept.objects.create(
                shooting_day=day_b,
                custom_department=custom_b,
                name="Underwater Unit",
                code="UNDERWATER_UNIT",
            )
            sc_a = OldSharedCost.objects.create(
                schedule=sched_a,
                department_template=cam_tmpl,
                subcategory_template=cam_sub_tmpl,
                title="Shared Camera Package",
                total_amount=Decimal("50000.00"),
            )
            sc_b = OldSharedCost.objects.create(
                schedule=sched_b,
                custom_department=custom_b,
                custom_subcategory_name="Tank Setup",
                title="Shared Pool Cost",
                total_amount=Decimal("25000.00"),
            )

            # Migrate forward 0002 -> 0003
            executor.loader.build_graph()
            executor.migrate(
                [("schedules", "0003_remove_schedulecustomdepartment_created_by_and_more")]
            )
            apps_0003 = executor.loader.project_state(
                [("schedules", "0003_remove_schedulecustomdepartment_created_by_and_more")]
            ).apps

            DeptBudget0003 = apps_0003.get_model("budgets", "DepartmentBudget")
            DayDept0003 = apps_0003.get_model("schedules", "ScheduleDayDepartment")
            Shared0003 = apps_0003.get_model("schedules", "ScheduleSharedCost")

            # Existing built-in mapped without changing allocation; Prod B not mixed with Prod A
            mapped_dd_a_cam = DayDept0003.objects.select_related("department_budget").get(
                pk=dd_a_cam.pk
            )
            self.assertEqual(mapped_dd_a_cam.department_budget_id, prod_a_cam_budget.id)
            self.assertNotEqual(mapped_dd_a_cam.department_budget_id, prod_b_cam_budget.id)
            self.assertEqual(
                mapped_dd_a_cam.department_budget.allocated_amount,
                Decimal("900000.00"),
            )

            # Missing built-in Lighting created under Prod A cleanly
            mapped_dd_a_light = DayDept0003.objects.select_related(
                "department_budget"
            ).get(pk=dd_a_light.pk)
            self.assertEqual(mapped_dd_a_light.department_budget.production_id, prod_a.id)
            self.assertEqual(
                mapped_dd_a_light.department_budget.department_template_id, light_tmpl.id
            )

            # Custom departments mapped/created per production without cross-production mixing
            mapped_dd_a_custom = DayDept0003.objects.select_related(
                "department_budget"
            ).get(pk=dd_a_custom.pk)
            self.assertEqual(mapped_dd_a_custom.department_budget.production_id, prod_a.id)
            self.assertIsNone(mapped_dd_a_custom.department_budget.department_template_id)
            self.assertEqual(mapped_dd_a_custom.department_budget.name, "Aerial Drone Unit")

            mapped_dd_b_custom = DayDept0003.objects.select_related(
                "department_budget"
            ).get(pk=dd_b_custom.pk)
            self.assertEqual(mapped_dd_b_custom.department_budget.production_id, prod_b.id)
            self.assertEqual(mapped_dd_b_custom.department_budget.name, "Underwater Unit")

            mapped_sc_a = Shared0003.objects.get(pk=sc_a.pk)
            self.assertEqual(mapped_sc_a.department_budget_id, prod_a_cam_budget.id)
            mapped_sc_b = Shared0003.objects.get(pk=sc_b.pk)
            self.assertEqual(
                mapped_sc_b.department_budget_id, mapped_dd_b_custom.department_budget_id
            )

            # Unused ScheduleCustomDepartment rows migrated cleanly into exact production
            migrated_unused_a = DeptBudget0003.objects.get(
                production_id=prod_a.id,
                name="Stunt Riggers",
            )
            self.assertIsNone(migrated_unused_a.department_template_id)
            self.assertEqual(migrated_unused_a.code, "STUNT_RIGGERS_CUSTOM")
            self.assertEqual(migrated_unused_a.description, "Unused stunt rigging department")
            self.assertTrue(migrated_unused_a.is_active)
            self.assertEqual(migrated_unused_a.sort_order, 135)
            self.assertEqual(migrated_unused_a.allocated_amount, Decimal("0.00"))
            self.assertFalse(
                DeptBudget0003.objects.filter(
                    production_id=prod_b.id,
                    name="Stunt Riggers",
                ).exists()
            )

            migrated_inactive_a = DeptBudget0003.objects.get(
                production_id=prod_a.id,
                name="Legacy Standby Unit",
            )
            self.assertFalse(migrated_inactive_a.is_active)
            self.assertEqual(migrated_inactive_a.code, "LEGACY_STANDBY")

            # Existing matching DepartmentBudget preserved: allocation & Budget metadata win
            existing_vfx_qs = DeptBudget0003.objects.filter(
                production_id=prod_a.id,
                name__iexact="Underwater VFX",
            )
            self.assertEqual(existing_vfx_qs.count(), 1)
            preserved_vfx = existing_vfx_qs.first()
            self.assertEqual(preserved_vfx.id, prod_a_existing_custom_budget.id)
            self.assertEqual(preserved_vfx.name, "Underwater VFX")
            self.assertEqual(preserved_vfx.code, "UNDERWATER_VFX")
            self.assertEqual(preserved_vfx.description, "Existing Budget custom dept")
            self.assertTrue(preserved_vfx.is_active)
            self.assertEqual(preserved_vfx.sort_order, 140)
            self.assertEqual(preserved_vfx.allocated_amount, Decimal("275000.00"))

            # Matching DepartmentBudget with blank description backfills description only,
            # while keeping Budget name, code, is_active, sort_order, and allocated_amount
            rain_qs = DeptBudget0003.objects.filter(
                production_id=prod_a.id,
                name__iexact="Special Rain Rig",
            )
            self.assertEqual(rain_qs.count(), 1)
            preserved_rain = rain_qs.first()
            self.assertEqual(preserved_rain.id, prod_a_blank_desc_budget.id)
            self.assertEqual(preserved_rain.name, "Special Rain Rig")
            self.assertEqual(preserved_rain.code, "SPECIAL_RAIN_RIG")
            self.assertEqual(preserved_rain.description, "Backfilled from Schedule custom dept")
            self.assertFalse(preserved_rain.is_active)
            self.assertEqual(preserved_rain.sort_order, 145)
            self.assertEqual(preserved_rain.allocated_amount, Decimal("180000.00"))

            # Independently existing custom DepartmentBudget preserved untouched
            indep_budget = DeptBudget0003.objects.get(
                pk=prod_a_independent_custom_budget.id
            )
            self.assertEqual(indep_budget.allocated_amount, Decimal("125000.00"))

            # Prod A total = Camera + Lighting + Underwater VFX + Special Rain Rig
            #              + Budget-Only Special Dept + Aerial + Stunt + Legacy = 8
            self.assertEqual(DeptBudget0003.objects.filter(production_id=prod_a.id).count(), 8)

            # Test reverse 0003 -> 0002 restores ONLY tracked original Schedule custom
            # departments cleanly with exact original metadata & zero duplicates
            executor.loader.build_graph()
            executor.migrate([("schedules", "0002_seed_subcategory_library")])
            apps_rev = executor.loader.project_state(
                [("schedules", "0002_seed_subcategory_library")]
            ).apps
            RevDeptBudget = apps_rev.get_model("budgets", "DepartmentBudget")
            RevCustomDept = apps_rev.get_model("schedules", "ScheduleCustomDepartment")
            RevDayDept = apps_rev.get_model("schedules", "ScheduleDayDepartment")
            RevShared = apps_rev.get_model("schedules", "ScheduleSharedCost")

            self.assertEqual(
                RevCustomDept.objects.filter(
                    production_id=prod_a.id,
                    name="Stunt Riggers",
                ).count(),
                1,
            )
            restored_matching_vfx = RevCustomDept.objects.get(
                production_id=prod_a.id,
                name__iexact="Underwater VFX",
            )
            self.assertEqual(restored_matching_vfx.code, "UNDERWATER_VFX_DUP")
            self.assertFalse(restored_matching_vfx.is_active)
            self.assertEqual(restored_matching_vfx.sort_order, 999)

            # Independently existing custom DepartmentBudget was NOT restored into
            # ScheduleCustomDepartment and was NOT deleted/modified in Budget
            self.assertFalse(
                RevCustomDept.objects.filter(
                    production_id=prod_a.id,
                    name="Budget-Only Special Dept",
                ).exists()
            )
            rev_indep_budget = RevDeptBudget.objects.get(
                pk=prod_a_independent_custom_budget.id
            )
            self.assertEqual(rev_indep_budget.allocated_amount, Decimal("125000.00"))

            rev_a_cam = RevDayDept.objects.get(pk=dd_a_cam.pk)
            self.assertEqual(rev_a_cam.department_template_id, cam_tmpl.id)
            self.assertIsNone(rev_a_cam.custom_department_id)

            rev_b_custom = RevDayDept.objects.select_related("custom_department").get(
                pk=dd_b_custom.pk
            )
            self.assertIsNone(rev_b_custom.department_template_id)
            self.assertEqual(rev_b_custom.custom_department.production_id, prod_b.id)
            self.assertEqual(rev_b_custom.custom_department.name, "Underwater Unit")

            rev_sc_b = RevShared.objects.select_related("custom_department").get(pk=sc_b.pk)
            self.assertEqual(rev_sc_b.custom_department.name, "Underwater Unit")
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot")]
            )

    def test_fresh_zero_to_latest_schedule_migration(self):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("schedules", None)])
            executor.loader.build_graph()
            executor.migrate(
                [("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot")]
            )

            table_names = set(connection.introspection.table_names())
            self.assertNotIn("schedules_custom_dept_mig_backup", table_names)
            self.assertNotIn("schedules_schedulecustomdepartment", table_names)
            self.assertGreater(ScheduleSubcategoryTemplate.objects.count(), 0)
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot")]
            )

    def test_reverse_compatibility_when_old_0003_applied_and_backup_table_missing(self):
        """
        Simulate a database that already applied the earlier version of 0003
        (where schedules_custom_dept_mig_backup does not exist). Verify upgrading
        to 0006 succeeds as a safe no-op, reversing 0006 -> 0002 restores active
        ScheduleDayDepartment & ScheduleSharedCost relationships safely, and
        re-migrating forward 0002 -> 0006 preserves all Budget & Schedule data.
        """
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("schedules", "0005_alter_shootingday_status")])

            # Drop backup table to simulate a DB that applied an earlier 0003
            with connection.cursor() as cursor:
                cursor.execute("DROP TABLE IF EXISTS schedules_custom_dept_mig_backup;")
            self.assertNotIn(
                "schedules_custom_dept_mig_backup",
                connection.introspection.table_names(),
            )

            # Applying 0006 on an older 0003 DB without backup table succeeds cleanly
            executor.loader.build_graph()
            executor.migrate([("schedules", "0006_cleanup_legacy_custom_dept_backup")])
            self.assertNotIn(
                "schedules_custom_dept_mig_backup",
                connection.introspection.table_names(),
            )

            org = Organization.objects.create(name="Compat Org")
            prod = Production.objects.create(
                organization=org,
                name="Compat Film",
                code="CMP-099",
                status=Production.Status.ACTIVE,
                start_date=date(2026, 7, 1),
                total_budget=Decimal("4000000.00"),
            )
            cam_tmpl, _ = DepartmentTemplate.objects.get_or_create(
                code="CAMERA",
                defaults={"name": "Camera", "sort_order": 10, "is_active": True},
            )
            cam_sub_tmpl, _ = ScheduleSubcategoryTemplate.objects.get_or_create(
                department_template=cam_tmpl,
                code="CAMERA_HIRE",
                defaults={
                    "name": "Camera Hire",
                    "default_unit": "Day",
                    "sort_order": 10,
                    "is_active": True,
                },
            )

            cam_budget = DepartmentBudget.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
                allocated_amount=Decimal("500000.00"),
                is_active=True,
                sort_order=10,
            )
            steadicam_budget = DepartmentBudget.objects.create(
                production=prod,
                department_template=None,
                name="Steadicam Team",
                code="STEADICAM_TEAM",
                allocated_amount=Decimal("150000.00"),
                is_active=True,
                sort_order=120,
            )
            independent_vfx_budget = DepartmentBudget.objects.create(
                production=prod,
                department_template=None,
                name="Independent VFX Unit",
                code="INDEPENDENT_VFX_UNIT",
                description="Budget-only custom unit",
                allocated_amount=Decimal("320000.00"),
                is_active=True,
                sort_order=150,
            )

            sched = Schedule.objects.create(
                production=prod,
                schedule_number=1,
                name="Compat Schedule",
            )
            day1 = ShootingDay.objects.create(schedule=sched, day_number=1)
            dd_cam = ScheduleDayDepartment.objects.create(
                shooting_day=day1,
                department_budget=cam_budget,
                name="Camera",
                code="CAMERA",
            )
            dd_steadicam = ScheduleDayDepartment.objects.create(
                shooting_day=day1,
                department_budget=steadicam_budget,
                name="Steadicam Team",
                code="STEADICAM_TEAM",
            )

            # Create a custom subcategory & shared cost referencing Camera
            from .models import ScheduleSharedCost

            sc_cam = ScheduleSharedCost.objects.create(
                schedule=sched,
                department_budget=cam_budget,
                subcategory_template=cam_sub_tmpl,
                title="Shared Camera Rig",
                total_amount=Decimal("45000.00"),
            )

            # Reverse all the way back to 0002 WITHOUT schedules_custom_dept_mig_backup
            executor.loader.build_graph()
            executor.migrate([("schedules", "0002_seed_subcategory_library")])
            apps_rev = executor.loader.project_state(
                [("schedules", "0002_seed_subcategory_library")]
            ).apps

            RevDeptBudget = apps_rev.get_model("budgets", "DepartmentBudget")
            RevCustomDept = apps_rev.get_model("schedules", "ScheduleCustomDepartment")
            RevDayDept = apps_rev.get_model("schedules", "ScheduleDayDepartment")
            RevShared = apps_rev.get_model("schedules", "ScheduleSharedCost")

            # Surviving day department & shared cost restored cleanly
            rev_dd_cam = RevDayDept.objects.get(pk=dd_cam.pk)
            self.assertEqual(rev_dd_cam.department_template_id, cam_tmpl.id)
            self.assertIsNone(rev_dd_cam.custom_department_id)

            rev_dd_steady = RevDayDept.objects.select_related("custom_department").get(
                pk=dd_steadicam.pk
            )
            self.assertIsNone(rev_dd_steady.department_template_id)
            self.assertEqual(rev_dd_steady.custom_department.production_id, prod.id)
            self.assertEqual(rev_dd_steady.custom_department.name, "Steadicam Team")

            rev_sc = RevShared.objects.get(pk=sc_cam.pk)
            self.assertEqual(rev_sc.department_template_id, cam_tmpl.id)

            # Independent unreferenced custom Budget department NOT duplicated into
            # ScheduleCustomDepartment and NOT deleted/modified in Budget
            self.assertFalse(
                RevCustomDept.objects.filter(
                    production_id=prod.id,
                    name="Independent VFX Unit",
                ).exists()
            )
            self.assertEqual(
                RevDeptBudget.objects.get(pk=cam_budget.pk).allocated_amount,
                Decimal("500000.00"),
            )
            self.assertEqual(
                RevDeptBudget.objects.get(pk=steadicam_budget.pk).allocated_amount,
                Decimal("150000.00"),
            )
            self.assertEqual(
                RevDeptBudget.objects.get(pk=independent_vfx_budget.pk).allocated_amount,
                Decimal("320000.00"),
            )

            # Re-migrate forward 0002 -> 0006 cleanly
            executor.loader.build_graph()
            executor.migrate([("schedules", "0006_cleanup_legacy_custom_dept_backup")])

            dd_cam.refresh_from_db()
            dd_steadicam.refresh_from_db()
            sc_cam.refresh_from_db()
            cam_budget.refresh_from_db()
            steadicam_budget.refresh_from_db()
            independent_vfx_budget.refresh_from_db()

            self.assertEqual(dd_cam.department_budget_id, cam_budget.id)
            self.assertEqual(dd_steadicam.department_budget_id, steadicam_budget.id)
            self.assertEqual(sc_cam.department_budget_id, cam_budget.id)
            self.assertEqual(cam_budget.allocated_amount, Decimal("500000.00"))
            self.assertEqual(steadicam_budget.allocated_amount, Decimal("150000.00"))
            self.assertEqual(independent_vfx_budget.allocated_amount, Decimal("320000.00"))
            self.assertNotIn(
                "schedules_custom_dept_mig_backup",
                connection.introspection.table_names(),
            )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot")]
            )

    def test_migration_0006_drops_existing_backup_table_and_preserves_reverse(self):
        """
        Simulate State 3 (DB with 0003-0005 applied and schedules_custom_dept_mig_backup
        present). Verify 0006 drops the obsolete backup table without altering
        Budget allocations or Schedule rows, and reverse 0006 -> 0002 still works.
        """
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("schedules", None)])
            executor.loader.build_graph()
            executor.migrate([("schedules", "0005_alter_shootingday_status")])

            self.assertIn(
                "schedules_custom_dept_mig_backup",
                connection.introspection.table_names(),
            )

            org = Organization.objects.create(name="State3 Org")
            prod = Production.objects.create(
                organization=org,
                name="State3 Film",
                code="ST3-001",
                status=Production.Status.ACTIVE,
                start_date=date(2026, 8, 1),
                total_budget=Decimal("3000000.00"),
            )
            cam_tmpl, _ = DepartmentTemplate.objects.get_or_create(
                code="CAMERA",
                defaults={"name": "Camera", "sort_order": 10, "is_active": True},
            )
            cam_budget = DepartmentBudget.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
                allocated_amount=Decimal("600000.00"),
                is_active=True,
                sort_order=10,
            )
            rig_budget = DepartmentBudget.objects.create(
                production=prod,
                department_template=None,
                name="Camera Rig Unit",
                code="CAMERA_RIG_UNIT",
                allocated_amount=Decimal("220000.00"),
                is_active=True,
                sort_order=110,
            )
            indep_budget = DepartmentBudget.objects.create(
                production=prod,
                department_template=None,
                name="Independent Custom Unit",
                code="INDEPENDENT_CUSTOM_UNIT",
                allocated_amount=Decimal("90000.00"),
                is_active=True,
                sort_order=150,
            )

            sched = Schedule.objects.create(
                production=prod,
                schedule_number=1,
                name="State3 Schedule",
            )
            day1 = ShootingDay.objects.create(schedule=sched, day_number=1)
            dd_cam = ScheduleDayDepartment.objects.create(
                shooting_day=day1,
                department_budget=cam_budget,
                name="Camera",
                code="CAMERA",
            )
            dd_rig = ScheduleDayDepartment.objects.create(
                shooting_day=day1,
                department_budget=rig_budget,
                name="Camera Rig Unit",
                code="CAMERA_RIG_UNIT",
            )

            from .models import ScheduleCustomSubcategory, ScheduleSharedCost

            rig_csub = ScheduleCustomSubcategory.objects.create(
                production=prod,
                department_budget=rig_budget,
                name="Rig Accessories",
            )
            sc_rig = ScheduleSharedCost.objects.create(
                schedule=sched,
                department_budget=rig_budget,
                custom_subcategory=rig_csub,
                title="Shared Rig Deal",
                total_amount=Decimal("75000.00"),
            )

            # Apply 0006 -> backup table removed cleanly, all Budget & Schedule rows preserved
            executor.loader.build_graph()
            executor.migrate([("schedules", "0006_cleanup_legacy_custom_dept_backup")])
            self.assertNotIn(
                "schedules_custom_dept_mig_backup",
                connection.introspection.table_names(),
            )
            cam_budget.refresh_from_db()
            rig_budget.refresh_from_db()
            indep_budget.refresh_from_db()
            dd_cam.refresh_from_db()
            dd_rig.refresh_from_db()
            sc_rig.refresh_from_db()
            self.assertEqual(cam_budget.allocated_amount, Decimal("600000.00"))
            self.assertEqual(rig_budget.allocated_amount, Decimal("220000.00"))
            self.assertEqual(indep_budget.allocated_amount, Decimal("90000.00"))
            self.assertEqual(dd_cam.department_budget_id, cam_budget.id)
            self.assertEqual(dd_rig.department_budget_id, rig_budget.id)
            self.assertEqual(sc_rig.department_budget_id, rig_budget.id)

            # Verify reverse 0006 -> 0002 succeeds even after backup table was deleted
            executor.loader.build_graph()
            executor.migrate([("schedules", "0002_seed_subcategory_library")])
            apps_rev = executor.loader.project_state(
                [("schedules", "0002_seed_subcategory_library")]
            ).apps
            RevDayDept = apps_rev.get_model("schedules", "ScheduleDayDepartment")
            RevShared = apps_rev.get_model("schedules", "ScheduleSharedCost")
            RevCustomDept = apps_rev.get_model("schedules", "ScheduleCustomDepartment")

            rev_cam = RevDayDept.objects.get(pk=dd_cam.pk)
            self.assertEqual(rev_cam.department_template_id, cam_tmpl.id)
            rev_rig = RevDayDept.objects.select_related("custom_department").get(
                pk=dd_rig.pk
            )
            self.assertEqual(rev_rig.custom_department.name, "Camera Rig Unit")
            rev_sc = RevShared.objects.select_related("custom_department").get(
                pk=sc_rig.pk
            )
            self.assertEqual(rev_sc.custom_department.name, "Camera Rig Unit")
            self.assertEqual(rev_sc.custom_subcategory_name, "Rig Accessories")
            self.assertFalse(
                RevCustomDept.objects.filter(
                    production_id=prod.id,
                    name="Independent Custom Unit",
                ).exists()
            )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [("schedules", "0007_scheduleestimaterevision_estimate_item_id_snapshot")]
            )


class ScheduleComparisonRecoveryTests(ScheduleModuleAPITestBase):
    """
    Regression suite verifying Schedule Comparison original vs revised estimate
    calculations across creations, updates, deletions, identical item names,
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
            {"department_budget_id": self.leo_camera_budget.id},
            format="json",
        ).data
        return sid, d1_id, d2_id, dd1["id"]

    def _get_comparison(self, sid):
        res = self.client.get(self._schedules_url(self.leo.id, f"{sid}/comparison/"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        return res.data

    def _extract_item_id(self, estimate_payload, sub_id, index=-1):
        for sub in estimate_payload["subcategories"]:
            if sub["id"] == sub_id:
                return sub["items"][index]["id"]
        raise AssertionError(f"Subcategory {sub_id} not found in payload")

    def test_test12_created_updated_deleted_and_totals_consistency(self):
        """
        Mirrors the Test 12 scenario:
        - Camera Rental: 30,000 -> updated to 45,000
        - Camera Crew Batta: 5,000 -> deleted
        - Special Rig Rental: 12,000 -> unchanged
        Verifies summary, department, subcategory, shooting day, and line items.
        """
        sid, d1_id, d2_id, dd1_id = self._create_schedule_with_camera_day1()

        # Custom subcategory in Camera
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

        # Verify revision snapshots populated on creation
        create_rev = ScheduleEstimateRevision.objects.get(
            estimate_item_id=batta_id,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
        )
        self.assertEqual(create_rev.estimate_item_id_snapshot, batta_id)

        # Update Camera Rental 30,000 -> 45,000
        upd = self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{rental_id}/"
            ),
            {"fixed_amount": "45000.00", "reason": "Upgraded package"},
            format="json",
        )
        self.assertEqual(upd.status_code, status.HTTP_200_OK)

        # Delete Camera Crew Batta 5,000
        dele = self.client.delete(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{batta_id}/"
            )
        )
        self.assertEqual(dele.status_code, status.HTTP_200_OK)

        # Verify deletion revision kept snapshot ID while FK is NULL
        del_rev = ScheduleEstimateRevision.objects.get(
            estimate_item_id_snapshot=batta_id,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
        )
        self.assertIsNone(del_rev.estimate_item_id)

        comp = self._get_comparison(sid)
        self.assertFalse(comp["has_expense_module"])
        summary = comp["summary"]
        self.assertEqual(Decimal(str(summary["original_estimate"])), Decimal("47000.00"))
        self.assertEqual(Decimal(str(summary["revised_estimate"])), Decimal("57000.00"))
        self.assertIsNone(summary["actual_amount"])
        self.assertIsNone(summary["variance"])
        self.assertEqual(summary["recording_status"], "NOT_RECORDED")
        self.assertFalse(summary["has_ambiguous_history"])
        self.assertEqual(summary["ambiguous_histories"], [])

        # Shooting day totals (Day 1 = 47k / 57k, Day 2 = 0 / 0)
        day1_row = next(d for d in comp["shooting_days"] if d["shooting_day_id"] == d1_id)
        self.assertEqual(Decimal(str(day1_row["original_estimate"])), Decimal("47000.00"))
        self.assertEqual(Decimal(str(day1_row["revised_estimate"])), Decimal("57000.00"))
        self.assertIsNone(day1_row["actual_amount"])
        self.assertIsNone(day1_row["variance"])
        self.assertEqual(day1_row["recording_status"], "NOT_RECORDED")

        # Department & Subcategory totals
        self.assertEqual(len(comp["departments"]), 1)
        cam_dept = comp["departments"][0]
        self.assertEqual(Decimal(str(cam_dept["original_estimate"])), Decimal("47000.00"))
        self.assertEqual(Decimal(str(cam_dept["revised_estimate"])), Decimal("57000.00"))
        self.assertIsNone(cam_dept["actual_amount"])
        self.assertIsNone(cam_dept["variance"])
        self.assertEqual(cam_dept["recording_status"], "NOT_RECORDED")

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
        self.assertEqual(sub.status_code, status.HTTP_201_CREATED)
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
        self.assertEqual(item_res.status_code, status.HTTP_201_CREATED)
        item_id = self._extract_item_id(item_res.data, sub_id)

        # Update 1: 10,000 -> 14,000; Update 2: 14,000 -> 18,000; then Delete
        u1 = self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item_id}/"
            ),
            {"fixed_amount": "14000.00"},
            format="json",
        )
        self.assertEqual(u1.status_code, status.HTTP_200_OK)
        u2 = self.client.patch(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item_id}/"
            ),
            {"fixed_amount": "18000.00"},
            format="json",
        )
        self.assertEqual(u2.status_code, status.HTTP_200_OK)
        d_res = self.client.delete(
            self._schedules_url(
                self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item_id}/"
            )
        )
        self.assertEqual(d_res.status_code, status.HTTP_200_OK)

        comp = self._get_comparison(sid)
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
        self.assertEqual(sub.status_code, status.HTTP_201_CREATED)
        sub_id = sub.data["id"]
        items_url = self._schedules_url(
            self.leo.id,
            f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/{sub_id}/items/",
        )
        r1 = self.client.post(
            items_url,
            {
                "item_name": "Assistant Batta",
                "calculation_mode": "FIXED",
                "fixed_amount": "3000.00",
            },
            format="json",
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        item1_id = self._extract_item_id(r1.data, sub_id, index=-1)

        r2 = self.client.post(
            items_url,
            {
                "item_name": "Assistant Batta",
                "calculation_mode": "FIXED",
                "fixed_amount": "4500.00",
            },
            format="json",
        )
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        item2_id = self._extract_item_id(r2.data, sub_id, index=-1)

        r3 = self.client.post(
            items_url,
            {
                "item_name": "Assistant Batta",
                "calculation_mode": "FIXED",
                "fixed_amount": "2500.00",
            },
            format="json",
        )
        self.assertEqual(r3.status_code, status.HTTP_201_CREATED)
        active_item_id = self._extract_item_id(r3.data, sub_id, index=-1)

        # Update both then delete both; active item stays untouched
        self.assertEqual(
            self.client.patch(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item1_id}/"
                ),
                {"fixed_amount": "3500.00"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item2_id}/"
                ),
                {"fixed_amount": "6000.00"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item1_id}/"
                )
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{item2_id}/"
                )
            ).status_code,
            status.HTTP_200_OK,
        )

        comp = self._get_comparison(sid)
        # 3,000 + 4,500 + 2,500 = 10,000 original; 2,500 revised
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("2500.00"))
        self.assertFalse(comp["summary"]["has_ambiguous_history"])
        items = comp["departments"][0]["subcategories"][0]["items"]
        self.assertEqual(len(items), 3)
        active_entries = [i for i in items if not i.get("is_deleted")]
        self.assertEqual(len(active_entries), 1)
        self.assertEqual(active_entries[0]["id"], active_item_id)

    def test_legacy_deleted_records_with_null_snapshot_multiple_updates_and_distinguishable_duplicates(self):
        """
        Tests legacy pre-0007 revisions where estimate_item=None and
        estimate_item_id_snapshot=None:
        - Single legacy item updated twice (7,000 -> 9,000 -> deleted) recovers 7,000
        - Two identical-name legacy items distinguished by state continuity (notes) recover both
        """
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()
        sched = Schedule.objects.get(pk=sid)
        day1 = ShootingDay.objects.get(pk=d1_id)
        dd1 = ScheduleDayDepartment.objects.get(pk=dd1_id)

        def _state(name, amount, notes="", rev_id_hint=None):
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

        # Legacy chain A: updated before deletion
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

        # Two distinguishable identical-name legacy items (notes="Unit 1" vs "Unit 2")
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
            new_state=_state("Focus Puller", "2000.00", "Unit 1"),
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
            item_name_snapshot="Focus Puller",
            revision_number=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            previous_amount=None,
            new_amount=Decimal("2000.00"),
            previous_state=None,
            new_state=_state("Focus Puller", "2000.00", "Unit 2"),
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
            item_name_snapshot="Focus Puller",
            revision_number=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=Decimal("2000.00"),
            new_amount=None,
            previous_state=_state("Focus Puller", "2000.00", "Unit 1"),
            new_state=None,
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
            item_name_snapshot="Focus Puller",
            revision_number=2,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_DELETED,
            previous_amount=Decimal("2000.00"),
            new_amount=None,
            previous_state=_state("Focus Puller", "2000.00", "Unit 2"),
            new_state=None,
            changed_by=self.owner,
        )

        comp = self._get_comparison(sid)
        # 7,000 + 2,000 + 2,000 = 11,000
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("11000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("0.00"))
        self.assertFalse(comp["summary"]["has_ambiguous_history"])

    def test_ambiguous_legacy_revision_histories_are_excluded_and_reported(self):
        """
        Two truly indistinguishable legacy items (same scope, name, amount, state,
        no snapshot ID) followed by a legacy deletion must be flagged as ambiguous and
        excluded rather than guessed or double-counted.
        """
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

        comp = self._get_comparison(sid)
        self.assertTrue(comp["summary"]["has_ambiguous_history"])
        self.assertGreater(len(comp["summary"]["ambiguous_histories"]), 0)
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("0.00"))

    def test_deleted_items_do_not_inflate_active_denominator_for_recording_status(self):
        sid, d1_id, _, dd1_id = self._create_schedule_with_camera_day1()
        hire_sub = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/"),
            {"subcategory_template_id": self.cam_hire_tmpl.id},
            format="json",
        ).data
        batta_sub = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/"),
            {"subcategory_template_id": self.cam_batta_tmpl.id},
            format="json",
        ).data
        active_resp = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/{hire_sub['id']}/items/",
            ),
            {
                "item_name": "Active Camera",
                "calculation_mode": "FIXED",
                "fixed_amount": "20000.00",
            },
            format="json",
        )
        self.assertEqual(active_resp.status_code, status.HTTP_201_CREATED)
        active_id = self._extract_item_id(active_resp.data, hire_sub["id"])

        deleted_resp = self.client.post(
            self._schedules_url(
                self.leo.id,
                f"{sid}/days/{d1_id}/departments/{dd1_id}/subcategories/{batta_sub['id']}/items/",
            ),
            {
                "item_name": "Removed Batta",
                "calculation_mode": "FIXED",
                "fixed_amount": "5000.00",
            },
            format="json",
        )
        self.assertEqual(deleted_resp.status_code, status.HTTP_201_CREATED)
        deleted_id = self._extract_item_id(deleted_resp.data, batta_sub["id"])

        self.assertEqual(
            self.client.delete(
                self._schedules_url(
                    self.leo.id, f"{sid}/days/{d1_id}/departments/{dd1_id}/items/{deleted_id}/"
                )
            ).status_code,
            status.HTTP_200_OK,
        )

        mock_actuals = {
            "has_expense_module": True,
            "item_actuals": {active_id: Decimal("18000.00")},
            "unplanned_expenses": [],
        }
        with patch(
            "schedules.services.ScheduleActualExpenseAdapter.fetch_schedule_actuals",
            return_value=mock_actuals,
        ):
            comp = self._get_comparison(sid)

        # Because the only active line item has an actual recorded, status must be
        # RECORDED (not PARTIALLY_RECORDED due to the deleted historical item).
        self.assertEqual(comp["summary"]["recording_status"], "RECORDED")
        self.assertEqual(Decimal(str(comp["summary"]["original_estimate"])), Decimal("25000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["revised_estimate"])), Decimal("20000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["actual_amount"])), Decimal("18000.00"))
        self.assertEqual(Decimal(str(comp["summary"]["variance"])), Decimal("-2000.00"))

    def test_shared_cost_creation_update_allocation_change_and_removal_no_double_count(self):
        sid, d1_id, d2_id, _ = self._create_schedule_with_camera_day1()

        # Create shared cost across Day 1 and Day 2 (EQUAL_SPLIT of 10,000 -> 5,000 + 5,000)
        sc = self.client.post(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/"),
            {
                "title": "Camera Crane Package",
                "department_budget_id": self.leo_camera_budget.id,
                "subcategory_template_id": self.cam_hire_tmpl.id,
                "allocation_method": "EQUAL_SPLIT",
                "total_amount": "10000.00",
                "shooting_day_ids": [d1_id, d2_id],
            },
            format="json",
        )
        self.assertEqual(sc.status_code, status.HTTP_201_CREATED)
        sc_id = sc.data["id"]

        comp1 = self._get_comparison(sid)
        self.assertEqual(Decimal(str(comp1["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp1["summary"]["revised_estimate"])), Decimal("10000.00"))

        # Change allocation: drop Day 2, allocate full 14,000 CUSTOM to Day 1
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

        comp2 = self._get_comparison(sid)
        # Day 1 retains original 5,000 -> revised 14,000; Day 2 deleted allocation retains original 5,000 -> revised 0
        self.assertEqual(Decimal(str(comp2["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp2["summary"]["revised_estimate"])), Decimal("14000.00"))
        self.assertFalse(comp2["summary"]["has_ambiguous_history"])

        # Remove shared cost entirely
        rem = self.client.delete(
            self._schedules_url(self.leo.id, f"{sid}/shared-costs/{sc_id}/")
        )
        self.assertEqual(rem.status_code, status.HTTP_204_NO_CONTENT)

        comp3 = self._get_comparison(sid)
        # Original 10,000 preserved across both days; revised drops to 0 without double-counting
        self.assertEqual(Decimal(str(comp3["summary"]["original_estimate"])), Decimal("10000.00"))
        self.assertEqual(Decimal(str(comp3["summary"]["revised_estimate"])), Decimal("0.00"))
        self.assertIsNone(comp3["summary"]["actual_amount"])
        self.assertIsNone(comp3["summary"]["variance"])
        self.assertEqual(comp3["summary"]["recording_status"], "NOT_RECORDED")


class MalformedSnapshotHistoryRecoveryTests(ScheduleModuleAPITestBase):
    """
    Verify that snapshot-based revision recovery validates complete item revision
    chains and marks malformed or inconsistent histories as ambiguous/unrecoverable
    without corrupting valid items, shared costs, or active denominators.
    """

    def _setup_valid_baseline(self):
        """
        Create a schedule with:
        - Active Camera Rental: 20,000.00
        - Shared Cost (Day 1 + Day 2): 10,000.00 (5,000.00 each)
        - Valid deleted snapshot item (8,000.00 -> 11,000.00 -> deleted)
        Baseline totals:
        - original_estimate: 38,000.00
        - revised_estimate: 30,000.00
        """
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
            {"department_budget_id": self.leo_camera_budget.id},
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
        active_cam_id = items_by_name["Valid Active Camera"]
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
                "department_budget_id": self.leo_lighting_budget.id,
                "subcategory_template_id": self.light_hire_tmpl.id,
                "allocation_method": "EQUAL_SPLIT",
                "total_amount": "10000.00",
                "shooting_day_ids": [d1_id, d2_id],
            },
            format="json",
        )
        self.assertEqual(sc_resp.status_code, status.HTTP_201_CREATED)
        active_shared_ids = [
            alloc["estimate_item_id"] for alloc in sc_resp.data["allocations"]
        ]
        all_active_ids = [active_cam_id] + active_shared_ids

        return {
            "schedule": Schedule.objects.get(pk=sid),
            "day1": ShootingDay.objects.get(pk=d1_id),
            "dd1": ScheduleDayDepartment.objects.get(pk=dd1_id),
            "active_ids": all_active_ids,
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
        res = self.client.get(self._schedules_url(self.leo.id, f"{sid}/comparison/"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        comp = res.data

        self.assertFalse(comp["has_expense_module"])
        summary = comp["summary"]
        self.assertTrue(summary["has_ambiguous_history"])
        self.assertGreater(len(summary["ambiguous_histories"]), 0)
        self.assertEqual(Decimal(str(summary["original_estimate"])), Decimal("38000.00"))
        self.assertEqual(Decimal(str(summary["revised_estimate"])), Decimal("30000.00"))
        self.assertIsNone(summary["actual_amount"])
        self.assertIsNone(summary["variance"])
        self.assertEqual(summary["recording_status"], "NOT_RECORDED")

        # Confirm malformed deleted item was not included in department/subcategory items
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

        # Confirm malformed history does not inflate active denominator
        mock_actuals = {
            "has_expense_module": True,
            "item_actuals": {iid: Decimal("10000.00") for iid in ctx["active_ids"]},
            "unplanned_expenses": [],
        }
        with patch(
            "schedules.services.ScheduleActualExpenseAdapter.fetch_schedule_actuals",
            return_value=mock_actuals,
        ):
            comp_rec = self.client.get(
                self._schedules_url(self.leo.id, f"{sid}/comparison/")
            ).data
        self.assertEqual(comp_rec["summary"]["recording_status"], "RECORDED")
        self.assertEqual(
            Decimal(str(comp_rec["summary"]["original_estimate"])),
            Decimal("38000.00"),
        )
        self.assertEqual(
            Decimal(str(comp_rec["summary"]["revised_estimate"])),
            Decimal("30000.00"),
        )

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
        # Gap: revision_number=2 is missing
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
        # Duplicate rev_num=2 on deletion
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
        # Update recorded chronologically before creation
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
        # Deletion claims previous_amount=6500 instead of 7000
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
        # new_amount=5000 conflicts with new_state.estimated_amount=9000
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
        # Deletion erroneously specifies non-null new_amount=5000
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
        """
        Revision chains need not start at revision_number=1 as long as per-item
        continuity (r, r+1, r+2, ...) and full state/amount chaining are valid.
        """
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
            self._schedules_url(self.leo.id, f"{ctx['schedule'].id}/comparison/")
        ).data
        self.assertFalse(comp["summary"]["has_ambiguous_history"])
        self.assertEqual(comp["summary"]["ambiguous_histories"], [])
        self.assertEqual(
            Decimal(str(comp["summary"]["original_estimate"])),
            Decimal("42000.00"),
        )
        self.assertEqual(
            Decimal(str(comp["summary"]["revised_estimate"])),
            Decimal("30000.00"),
        )

    def test_invalid_decimal_precision_rejected(self):
        from .services import _parse_quantized_decimal

        # Valid up-to-2-decimal inputs remain accepted
        self.assertEqual(_parse_quantized_decimal("5000"), Decimal("5000.00"))
        self.assertEqual(_parse_quantized_decimal("5000.0"), Decimal("5000.00"))
        self.assertEqual(_parse_quantized_decimal("5000.00"), Decimal("5000.00"))
        self.assertEqual(_parse_quantized_decimal(5000), Decimal("5000.00"))
        self.assertEqual(_parse_quantized_decimal(5000.0), Decimal("5000.00"))
        # >2 decimal places, invalid strings, booleans, None are rejected
        self.assertIsNone(_parse_quantized_decimal("5000.004"))
        self.assertIsNone(_parse_quantized_decimal(5000.004))
        self.assertIsNone(_parse_quantized_decimal("5000.000"))
        self.assertIsNone(_parse_quantized_decimal(None))
        self.assertIsNone(_parse_quantized_decimal(True))
        self.assertIsNone(_parse_quantized_decimal("not-a-number"))

        ctx = self._setup_valid_baseline()
        bad_state = self._snapshot_state("Corrupt Rig", "5000.004")
        self._create_rev(
            ctx,
            snap_id=90013,
            rev_num=1,
            action_type=ScheduleEstimateRevision.ActionType.ITEM_CREATED,
            prev_amt=None,
            new_amt=Decimal("5000.00"),
            prev_state=None,
            new_state=bad_state,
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
        )
        self._assert_malformed_isolated_and_baseline_intact(ctx)

    def test_inconsistent_day_department_ids_rejected(self):
        ctx = self._setup_valid_baseline()
        lighting_dd1 = ScheduleDayDepartment.objects.get(
            shooting_day=ctx["day1"],
            department_budget=self.leo_lighting_budget,
        )
        self.assertNotEqual(lighting_dd1.id, ctx["dd1"].id)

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
        # Update erroneously attached to a different non-null day_department_id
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

        # Verify chain with matching non-null day_department_ids and an intermediate
        # NULL day_department_id still recovers cleanly (1500.00)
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
            self._schedules_url(self.leo.id, f"{ctx['schedule'].id}/comparison/")
        ).data
        self.assertTrue(comp["summary"]["has_ambiguous_history"])
        self.assertTrue(
            any(
                "department" in entry["reason"].lower()
                for entry in comp["summary"]["ambiguous_histories"]
            )
        )
        # 38,000.00 baseline + 1,500.00 valid nullable-dept item = 39,500.00;
        # CrossDept Rig (5,000.00) is excluded from both departments and schedule totals.
        self.assertEqual(
            Decimal(str(comp["summary"]["original_estimate"])),
            Decimal("39500.00"),
        )
        self.assertEqual(
            Decimal(str(comp["summary"]["revised_estimate"])),
            Decimal("30000.00"),
        )
        dept_map = {d["name"]: d for d in comp["departments"]}
        self.assertEqual(
            Decimal(str(dept_map["Camera"]["original_estimate"])),
            Decimal("29500.00"),
        )
        self.assertEqual(
            Decimal(str(dept_map["Lighting"]["original_estimate"])),
            Decimal("10000.00"),
        )
        all_item_names = [
            it["item_name"]
            for d in comp["departments"]
            for s in d["subcategories"]
            for it in s["items"]
        ]
        self.assertNotIn("CrossDept Rig", all_item_names)
        self.assertIn("Valid Nullable Dept Rig", all_item_names)





