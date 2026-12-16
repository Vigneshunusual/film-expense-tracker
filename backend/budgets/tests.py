from datetime import date
from decimal import Decimal
from threading import Barrier, Thread
from types import SimpleNamespace

from django.contrib.admin.sites import AdminSite
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError
from django.test import RequestFactory, TestCase, TransactionTestCase
from rest_framework.exceptions import ValidationError as DRFValidationError

from accounts.models import Organization
from productions.models import Production

from .admin import DepartmentBudgetAdmin, ProductionCustomDepartmentAdmin

from .models import (
    DepartmentBudget,
    DepartmentTemplate,
    ProductionCustomDepartment,
    build_unique_budget_code,
    generate_budget_code,
)
from .services import (
    MAX_ALLOCATED_AMOUNT,
    NOT_CONFIGURED_MESSAGE,
    ZERO,
    _is_code_uniqueness_error,
    _save_with_code_retry,
    _to_non_negative_decimal,
    add_or_create_department_budget,
    bulk_update_production_budgets,
    create_production_custom_department,
    deactivate_production_custom_department,
    get_production_allocated_total,
    get_production_budget_overview,
    list_production_custom_departments,
    list_production_department_budgets,
    restore_department_budget,
    restore_production_custom_department,
    soft_delete_department_budget,
    update_production_custom_department,
    validate_production_total_budget_update,
)


class BuiltInLibrarySeedTests(TestCase):
    def test_seed_migration_preserves_builtin_department_templates(self):
        self.assertGreaterEqual(DepartmentTemplate.objects.count(), 19)
        camera = DepartmentTemplate.objects.filter(code="CAMERA").first()
        self.assertIsNotNone(camera)
        self.assertEqual(camera.name, "Camera")

        lighting = DepartmentTemplate.objects.filter(code="LIGHTING").first()
        self.assertIsNotNone(lighting)
        self.assertEqual(lighting.name, "Lighting")

    def test_template_code_stays_immutable_when_name_edited(self):
        camera = DepartmentTemplate.objects.get(code="CAMERA")
        camera.name = "Camera Unit"
        camera.save()
        camera.refresh_from_db()
        self.assertEqual(camera.name, "Camera Unit")
        self.assertEqual(camera.code, "CAMERA")

    def test_template_case_insensitive_uniqueness_constraints(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentTemplate.objects.create(name="camera", code="CAM_DUP")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentTemplate.objects.create(name="Cam Alt", code="camera")


class BudgetModelAndCodeGenerationTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="OGC Productions")
        self.movie_a = Production.objects.create(
            organization=self.org,
            name="Movie A",
            code="MOV-A",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("5000000.00"),
        )
        self.movie_b = Production.objects.create(
            organization=self.org,
            name="Movie B",
            code="MOV-B",
            status=Production.Status.PLANNED,
            start_date=date(2026, 6, 1),
            total_budget=Decimal("3000000.00"),
        )
        self.camera_tmpl = DepartmentTemplate.objects.get(code="CAMERA")
        self.lighting_tmpl = DepartmentTemplate.objects.get(code="LIGHTING")

    def test_code_generation_formats_fallback_and_length_cap(self):
        self.assertEqual(generate_budget_code("Drone Unit"), "DRONE_UNIT")
        self.assertEqual(generate_budget_code("Hair & Makeup"), "HAIR_MAKEUP")
        self.assertEqual(generate_budget_code("   ", fallback="DEPT"), "DEPT")
        self.assertEqual(len(generate_budget_code("A" * 150, max_length=90)), 90)

        ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit",
            code="DRONE_UNIT",
        )
        ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit Alpha",
            code="DRONE_UNIT_2",
        )
        next_code = build_unique_budget_code(
            "Drone Unit",
            ProductionCustomDepartment.objects.filter(production=self.movie_a),
            fallback="DEPARTMENT",
        )
        self.assertEqual(next_code, "DRONE_UNIT_3")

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
        return DepartmentBudget.objects.create(
            production=production,
            custom_department=identity,
            allocated_amount=allocated_amount,
            is_active=is_active,
            sort_order=(
                sort_order if sort_order is not None else template.sort_order
            ),
        )

    def test_department_budget_direct_allocation_and_constraints(self):
        cam = self._create_builtin_budget(
            self.movie_a,
            self.camera_tmpl,
        )
        self.assertEqual(cam.name, "Camera")
        self.assertEqual(cam.code, "CAMERA")
        self.assertEqual(cam.department_template_id, self.camera_tmpl.id)
        self.assertEqual(cam.allocated_amount, Decimal("0.00"))

        cam.allocated_amount = Decimal("500000.75")
        cam.full_clean()
        cam.save()
        cam.refresh_from_db()
        self.assertEqual(cam.allocated_amount, Decimal("500000.75"))

        light_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            department_template=self.lighting_tmpl,
        )
        bad_neg = DepartmentBudget(
            production=self.movie_a,
            custom_department=light_cd,
            allocated_amount=Decimal("-1.00"),
        )
        with self.assertRaises(DjangoValidationError):
            bad_neg.full_clean()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentBudget.objects.create(
                    production=self.movie_a,
                    custom_department=light_cd,
                    allocated_amount=Decimal("-0.01"),
                )

        # Unified identity CheckConstraint: built-in requires template + blank name/code;
        # custom (template=NULL) requires non-whitespace custom name.
        with self.assertRaises(DjangoValidationError):
            ProductionCustomDepartment(
                production=self.movie_a,
                department_template=None,
                name="   ",
            ).full_clean()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.create(
                    production=self.movie_a,
                    department_template=None,
                    name="",
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.create(
                    production=self.movie_a,
                    department_template=None,
                    name="   ",
                )
        # Built-in link with non-empty name fails DB constraint unless normalized.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.bulk_create(
                    [
                        ProductionCustomDepartment(
                            production=self.movie_a,
                            department_template=self.lighting_tmpl,
                            name="Camera Duplicate",
                            code="CAM_DUP",
                        )
                    ]
                )
        # Duplicate built-in link per (production, template) rejected.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.create(
                    production=self.movie_a,
                    department_template=self.camera_tmpl,
                )

        drone_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit",
        )
        # DepartmentBudget without custom_department rejected on clean() and DB NOT NULL.
        missing_ident = DepartmentBudget(production=self.movie_a)
        with self.assertRaises(DjangoValidationError):
            missing_ident.full_clean()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentBudget.objects.create(production=self.movie_a)

        # Duplicate custom code per production (case-insensitive) rejected by DB constraint.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.create(
                    production=self.movie_a,
                    name="Another Drone Name",
                    code="drone_unit",
                )

        # Cross-production custom_department rejected on clean() AND DB composite FK.
        foreign_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_b,
            name="Foreign Rig",
        )
        cross_prod_budget = DepartmentBudget(
            production=self.movie_a,
            custom_department=foreign_cd,
            allocated_amount=Decimal("1000.00"),
        )
        with self.assertRaises(DjangoValidationError):
            cross_prod_budget.full_clean()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentBudget.objects.create(
                    production=self.movie_a,
                    custom_department=foreign_cd,
                    allocated_amount=Decimal("1000.00"),
                )

        # Updating an existing DepartmentBudget to point to another production's
        # custom_department OR moving ProductionCustomDepartment.production when referenced fails.
        own_budget = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=drone_cd,
            allocated_amount=Decimal("5000.00"),
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentBudget.objects.filter(pk=own_budget.pk).update(
                    custom_department=foreign_cd
                )

        drone_cd.production = self.movie_b
        with self.assertRaises(DjangoValidationError):
            drone_cd.full_clean()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductionCustomDepartment.objects.filter(pk=drone_cd.pk).update(
                    production=self.movie_b
                )

    def test_admin_same_production_safeguards(self):
        drone_a = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit",
        )
        drone_b = ProductionCustomDepartment.objects.create(
            production=self.movie_b,
            name="Rig Unit",
        )
        budget_a = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=drone_a,
            allocated_amount=Decimal("5000.00"),
        )

        site = AdminSite()
        rf = RequestFactory()
        budget_admin = DepartmentBudgetAdmin(DepartmentBudget, site)
        custom_admin = ProductionCustomDepartmentAdmin(
            ProductionCustomDepartment, site
        )

        req = rf.get(f"/admin/budgets/departmentbudget/{budget_a.pk}/change/")
        req.resolver_match = SimpleNamespace(kwargs={"object_id": str(budget_a.pk)})

        self.assertIn("production", budget_admin.get_readonly_fields(req, obj=budget_a))
        self.assertIn("production", custom_admin.get_readonly_fields(req, obj=drone_a))

        db_field = DepartmentBudget._meta.get_field("custom_department")
        formfield = budget_admin.formfield_for_foreignkey(db_field, req)
        allowed_ids = set(formfield.queryset.values_list("id", flat=True))
        self.assertEqual(allowed_ids, {drone_a.id})
        self.assertNotIn(drone_b.id, allowed_ids)

        bad_obj = DepartmentBudget(
            production=self.movie_a,
            custom_department=drone_b,
            allocated_amount=Decimal("1000.00"),
        )
        with self.assertRaises(DjangoValidationError):
            budget_admin.save_model(req, bad_obj, None, False)

    def test_custom_department_isolated_per_production(self):
        custom_cd = ProductionCustomDepartment.objects.create(
            production=self.movie_a,
            name="Drone Unit",
        )
        self.assertEqual(custom_cd.code, "DRONE_UNIT")
        self.assertFalse(
            DepartmentTemplate.objects.filter(name__iexact="Drone Unit").exists()
        )
        self.assertFalse(
            ProductionCustomDepartment.objects.filter(
                production=self.movie_b,
                name__iexact="Drone Unit",
            ).exists()
        )
        custom = DepartmentBudget.objects.create(
            production=self.movie_a,
            custom_department=custom_cd,
            allocated_amount=Decimal("250000.00"),
        )
        self.assertIsNone(custom.department_template_id)
        self.assertEqual(custom.custom_department_id, custom_cd.id)

    def test_protected_foreign_keys_and_inactive_exclusion(self):
        cam = self._create_builtin_budget(
            self.movie_a,
            self.camera_tmpl,
            allocated_amount=Decimal("400000.00"),
        )
        self._create_builtin_budget(
            self.movie_a,
            self.lighting_tmpl,
            allocated_amount=Decimal("200000.00"),
            is_active=False,
        )

        self.assertEqual(
            get_production_allocated_total(self.movie_a.id),
            Decimal("400000.00"),
        )

        with self.assertRaises(ProtectedError):
            self.camera_tmpl.delete()

        with self.assertRaises(ProtectedError):
            self.movie_a.delete()

        cam.refresh_from_db()
        self.assertTrue(cam.is_active)


class BudgetServiceV1Tests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Cinema Guild")
        self.other_org = Organization.objects.create(name="Other Guild")

        self.movie_active = Production.objects.create(
            organization=self.org,
            name="Vikram",
            code="VIK-01",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("5000000.00"),
        )
        self.movie_planned = Production.objects.create(
            organization=self.org,
            name="Planned Film",
            code="PLN-01",
            status=Production.Status.PLANNED,
            start_date=date(2026, 6, 1),
            total_budget=Decimal("1000000.00"),
        )
        self.movie_unconfigured = Production.objects.create(
            organization=self.org,
            name="Unconfigured Film",
            code="UNC-01",
            status=Production.Status.PLANNED,
            start_date=date(2026, 7, 1),
            total_budget=None,
        )
        self.movie_completed = Production.objects.create(
            organization=self.org,
            name="Completed Film",
            code="CMP-01",
            status=Production.Status.COMPLETED,
            start_date=date(2026, 1, 1),
            total_budget=Decimal("2000000.00"),
        )
        self.movie_archived = Production.objects.create(
            organization=self.org,
            name="Archived Film",
            code="ARC-01",
            status=Production.Status.ARCHIVED,
            start_date=date(2026, 1, 1),
            total_budget=Decimal("2000000.00"),
        )
        self.other_movie = Production.objects.create(
            organization=self.other_org,
            name="Other Film",
            code="OTH-01",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("2000000.00"),
        )

        self.camera_tmpl = DepartmentTemplate.objects.get(code="CAMERA")
        self.food_tmpl = DepartmentTemplate.objects.get(code="FOOD")
        self.lighting_tmpl = DepartmentTemplate.objects.get(code="LIGHTING")

    def test_decimal_validation_rules(self):
        self.assertEqual(_to_non_negative_decimal(None), ZERO)
        self.assertEqual(_to_non_negative_decimal(""), ZERO)
        self.assertEqual(_to_non_negative_decimal("125000.5"), Decimal("125000.50"))
        self.assertEqual(
            _to_non_negative_decimal(MAX_ALLOCATED_AMOUNT),
            MAX_ALLOCATED_AMOUNT,
        )

        for bad_val in (
            "-0.01",
            "abc",
            "NaN",
            "Infinity",
            "10.123",
            str(MAX_ALLOCATED_AMOUNT + Decimal("0.01")),
        ):
            with self.assertRaises(DRFValidationError):
                _to_non_negative_decimal(bad_val)

    def test_code_retry_helper_narrow_filtering(self):
        class FakePgError(Exception):
            def __init__(self, pgcode, constraint_name):
                super().__init__("fake pg error")
                self.pgcode = pgcode
                self.diag = SimpleNamespace(constraint_name=constraint_name)

        matching_exc = IntegrityError("dup")
        matching_exc.__cause__ = FakePgError(
            "23505",
            "unique_prod_custom_dept_code_ci",
        )
        self.assertTrue(
            _is_code_uniqueness_error(
                matching_exc, "unique_prod_custom_dept_code_ci"
            )
        )

        other_exc = IntegrityError("dup")
        other_exc.__cause__ = FakePgError(
            "23505",
            "unique_prod_custom_dept_name_ci",
        )
        self.assertFalse(
            _is_code_uniqueness_error(
                other_exc, "unique_prod_custom_dept_code_ci"
            )
        )

        attempts = {"count": 0}

        def _flaky_save():
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise matching_exc
            return "ok"

        self.assertEqual(
            _save_with_code_retry(
                _flaky_save, "unique_prod_custom_dept_code_ci"
            ),
            "ok",
        )

    def test_add_or_create_department_and_null_budget_selection(self):
        # Built-in selection creates zero DepartmentBudget rows.
        cam, created = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
            reuse_existing_active=True,
            return_created=True,
        )
        self.assertFalse(created)
        self.assertIsNone(cam["department_budget_id"])
        self.assertFalse(cam["has_budget_allocation"])
        self.assertIsNone(cam["allocated_amount"])
        self.assertEqual(cam["department_key"], f"DT:{self.camera_tmpl.id}")
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_unconfigured
            ).count(),
            0,
        )

        # Custom creation creates ONLY ProductionCustomDepartment (zero DepartmentBudget).
        custom, custom_created = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            name="Drone Unit",
            return_created=True,
        )
        self.assertTrue(custom_created)
        self.assertIsNone(custom["department_template_id"])
        self.assertIsNotNone(custom["custom_department_id"])
        self.assertIsNone(custom["department_budget_id"])
        self.assertFalse(custom["has_budget_allocation"])
        self.assertIsNone(custom["allocated_amount"])
        self.assertEqual(
            ProductionCustomDepartment.objects.filter(
                production=self.movie_unconfigured
            ).count(),
            1,
        )
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_unconfigured
            ).count(),
            0,
        )

        # Selecting the existing active custom department also creates zero DepartmentBudget rows.
        selected_custom, sel_created = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            custom_department_id=custom["custom_department_id"],
            return_created=True,
        )
        self.assertFalse(sel_created)
        self.assertEqual(
            selected_custom["custom_department_id"],
            custom["custom_department_id"],
        )
        self.assertIsNone(selected_custom["department_budget_id"])

        # Case-insensitive duplicate active name (against built-in or custom) is rejected.
        with self.assertRaises(DRFValidationError):
            add_or_create_department_budget(
                self.movie_unconfigured.id,
                self.org,
                name="camera",
            )
        with self.assertRaises(DRFValidationError):
            add_or_create_department_budget(
                self.movie_unconfigured.id,
                self.org,
                name="  drone unit ",
            )

    def test_bulk_update_atomicity_duplicate_guard_and_null_budget_rules(self):
        drone = create_production_custom_department(
            self.movie_active.id,
            self.org,
            name="Drone Unit",
        )
        other_cd = create_production_custom_department(
            self.other_movie.id,
            self.other_org,
            name="Other Custom",
        )
        other_dept = DepartmentBudget.objects.create(
            production=self.other_movie,
            custom_department_id=other_cd["custom_department_id"],
            allocated_amount=Decimal("5000.00"),
        )

        # New zero-value allocation is rejected when no DepartmentBudget exists yet.
        with self.assertRaises(DRFValidationError) as zero_exc:
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "0.00",
                    }
                ],
            )
        self.assertIn("ZERO_ALLOCATION_NOT_ALLOWED", str(zero_exc.exception))

        # Foreign production DepartmentBudget ID and foreign custom_department_id rejected.
        with self.assertRaises(DRFValidationError):
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {"id": other_dept.id, "allocated_amount": "10000.00"},
                ],
            )
        with self.assertRaises(DRFValidationError):
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {
                        "custom_department_id": other_cd["custom_department_id"],
                        "allocated_amount": "10000.00",
                    },
                ],
            )

        # Valid bulk save creating built-in + custom + untouched template DepartmentBudgets.
        overview = bulk_update_production_budgets(
            self.movie_active.id,
            self.org,
            departments=[
                {
                    "department_template_id": self.camera_tmpl.id,
                    "allocated_amount": "500000.00",
                },
                {
                    "custom_department_id": drone["custom_department_id"],
                    "allocated_amount": "100000.00",
                },
                {
                    "department_template_id": self.food_tmpl.id,
                    "allocated_amount": "400000.00",
                },
            ],
        )
        self.assertEqual(
            overview["summary"]["total_allocated"], Decimal("1000000.00")
        )
        self.assertEqual(overview["summary"]["unallocated"], Decimal("4000000.00"))
        self.assertEqual(overview["summary"]["department_count"], 3)
        self.assertEqual(overview["summary"]["allocation_status"], "UNDER_ALLOCATED")
        self.assertEqual(
            ProductionCustomDepartment.objects.filter(
                production=self.movie_active,
                department_template__isnull=True,
            ).count(),
            1,
        )

        cam = DepartmentBudget.objects.get(
            production=self.movie_active,
            custom_department__department_template=self.camera_tmpl,
        )
        drone_budget = DepartmentBudget.objects.get(
            production=self.movie_active,
            custom_department_id=drone["custom_department_id"],
        )

        # Cross-reference duplicates must fail in BOTH orders (for both built-in & custom).
        with self.assertRaises(DRFValidationError):
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {"id": cam.id, "allocated_amount": "100000.00"},
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "200000.00",
                    },
                ],
            )
        with self.assertRaises(DRFValidationError):
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {
                        "custom_department_id": drone["custom_department_id"],
                        "allocated_amount": "200000.00",
                    },
                    {"id": drone_budget.id, "allocated_amount": "100000.00"},
                ],
            )

        # Updating custom allocation via custom_department_id reuses the exact same DepartmentBudget row.
        reused = bulk_update_production_budgets(
            self.movie_active.id,
            self.org,
            departments=[
                {
                    "custom_department_id": drone["custom_department_id"],
                    "allocated_amount": "150000.00",
                }
            ],
        )
        self.assertEqual(
            reused["summary"]["total_allocated"], Decimal("1050000.00")
        )
        drone_budget.refresh_from_db()
        self.assertEqual(drone_budget.allocated_amount, Decimal("150000.00"))
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie_active,
                custom_department_id=drone["custom_department_id"],
            ).count(),
            1,
        )

        # Existing active allocation can be zeroed cleanly.
        bulk_update_production_budgets(
            self.movie_active.id,
            self.org,
            departments=[{"id": drone_budget.id, "allocated_amount": "0.00"}],
        )
        drone_budget.refresh_from_db()
        self.assertEqual(drone_budget.allocated_amount, ZERO)

        # Over-budget save must roll back cleanly (no partial updates).
        with self.assertRaises(DRFValidationError):
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {"id": cam.id, "allocated_amount": "100000.00"},
                    {
                        "department_template_id": self.lighting_tmpl.id,
                        "allocated_amount": "4600000.00",
                    },
                ],
            )

        cam.refresh_from_db()
        self.assertEqual(cam.allocated_amount, Decimal("500000.00"))
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.movie_active,
                custom_department__department_template=self.lighting_tmpl,
            ).exists()
        )

        # NULL total_budget: new 0.00 rejected, existing active record zeroing works, positive rejected.
        unconf_cam_identity = ProductionCustomDepartment.objects.create(
            production=self.movie_unconfigured,
            department_template=self.camera_tmpl,
        )
        unconf_cam = DepartmentBudget.objects.create(
            production=self.movie_unconfigured,
            custom_department=unconf_cam_identity,
            allocated_amount=ZERO,
        )
        zero_overview = bulk_update_production_budgets(
            self.movie_unconfigured.id,
            self.org,
            departments=[{"id": unconf_cam.id, "allocated_amount": "0.00"}],
        )
        self.assertEqual(zero_overview["summary"]["total_allocated"], ZERO)

        with self.assertRaises(DRFValidationError) as exc_ctx:
            bulk_update_production_budgets(
                self.movie_unconfigured.id,
                self.org,
                departments=[
                    {
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "100.00",
                    }
                ],
            )
        self.assertIn(NOT_CONFIGURED_MESSAGE, str(exc_ctx.exception))

    def test_inactive_custom_department_vs_inactive_allocation_separation(self):
        # Create custom dept Software without creating DepartmentBudget.
        software = create_production_custom_department(
            self.movie_active.id,
            self.org,
            name="Software",
            description="Editing licenses",
        )
        cd_id = software["custom_department_id"]

        # Positive allocation creates single DepartmentBudget.
        bulk_update_production_budgets(
            self.movie_active.id,
            self.org,
            departments=[
                {"custom_department_id": cd_id, "allocated_amount": "50000.00"}
            ],
        )
        db_row = DepartmentBudget.objects.get(
            production=self.movie_active, custom_department_id=cd_id
        )

        # Zero-allocation safeguard: custom identity with active non-zero allocation cannot be deactivated.
        with self.assertRaises(DRFValidationError) as non_zero_exc:
            deactivate_production_custom_department(
                self.movie_active.id,
                cd_id,
                self.org,
            )
        self.assertIn("NON_ZERO_ALLOCATION", str(non_zero_exc.exception))
        cd_obj = ProductionCustomDepartment.objects.get(pk=cd_id)
        db_row.refresh_from_db()
        self.assertTrue(cd_obj.is_active)
        self.assertTrue(db_row.is_active)
        self.assertEqual(db_row.allocated_amount, Decimal("50000.00"))

        # Even if linked allocation is inactive in historical data, non-zero amount still blocks deactivation.
        DepartmentBudget.objects.filter(pk=db_row.pk).update(is_active=False)
        with self.assertRaises(DRFValidationError) as inactive_non_zero_exc:
            deactivate_production_custom_department(
                self.movie_active.id,
                cd_id,
                self.org,
            )
        self.assertIn("NON_ZERO_ALLOCATION", str(inactive_non_zero_exc.exception))
        cd_obj.refresh_from_db()
        db_row.refresh_from_db()
        self.assertTrue(cd_obj.is_active)
        self.assertFalse(db_row.is_active)
        self.assertEqual(db_row.allocated_amount, Decimal("50000.00"))
        DepartmentBudget.objects.filter(pk=db_row.pk).update(is_active=True)

        # Simulate historical pre-existing state (inactive custom identity + active ₹50,000 allocation):
        # preserves DepartmentBudget.is_active & allocated_amount intact while blocking edits.
        ProductionCustomDepartment.objects.filter(pk=cd_id).update(
            is_active=False
        )
        db_row.refresh_from_db()
        self.assertTrue(db_row.is_active)
        self.assertEqual(db_row.allocated_amount, Decimal("50000.00"))

        # Inactive custom department rejects increase, reduction, zeroing, or new allocation by id OR custom_department_id.
        for bad_amt in ("75000.00", "25000.00", "0.00"):
            for item_payload in (
                {"custom_department_id": cd_id, "allocated_amount": bad_amt},
                {"id": db_row.id, "allocated_amount": bad_amt},
            ):
                with self.assertRaises(DRFValidationError) as exc:
                    bulk_update_production_budgets(
                        self.movie_active.id,
                        self.org,
                        departments=[item_payload],
                    )
                self.assertIn("INACTIVE_CUSTOM_DEPARTMENT", str(exc.exception))

        db_row.refresh_from_db()
        self.assertEqual(db_row.allocated_amount, Decimal("50000.00"))

        # Explicit restore restores identity without altering allocated_amount.
        restored = restore_production_custom_department(
            self.movie_active.id,
            cd_id,
            self.org,
        )
        self.assertTrue(restored["is_active"])
        self.assertEqual(restored["allocated_amount"], Decimal("50000.00"))

        # Zero existing allocation -> custom deactivation succeeds without deleting DepartmentBudget.
        bulk_update_production_budgets(
            self.movie_active.id,
            self.org,
            departments=[{"custom_department_id": cd_id, "allocated_amount": "0.00"}],
        )
        deactivated_zero = deactivate_production_custom_department(
            self.movie_active.id,
            cd_id,
            self.org,
        )
        self.assertFalse(deactivated_zero["is_active"])
        db_row.refresh_from_db()
        self.assertTrue(db_row.is_active)
        self.assertEqual(db_row.allocated_amount, Decimal("0.00"))
        restore_production_custom_department(self.movie_active.id, cd_id, self.org)

        # Zero existing allocation -> soft-delete DepartmentBudget -> keep custom dept active.
        soft_delete_department_budget(self.movie_active.id, db_row.id, self.org)
        cd_obj = ProductionCustomDepartment.objects.get(pk=cd_id)
        db_row.refresh_from_db()
        self.assertTrue(cd_obj.is_active)
        self.assertFalse(db_row.is_active)

        # Deactivating custom dept while DepartmentBudget is inactive, then restoring custom dept,
        # must NOT silently reactivate DepartmentBudget.
        deactivate_production_custom_department(self.movie_active.id, cd_id, self.org)
        with self.assertRaises(DRFValidationError):
            restore_department_budget(self.movie_active.id, db_row.id, self.org)
        restore_production_custom_department(self.movie_active.id, cd_id, self.org)
        db_row.refresh_from_db()
        self.assertFalse(db_row.is_active)

        # Explicit Budget allocation restore reactivates DepartmentBudget.
        restore_department_budget(self.movie_active.id, db_row.id, self.org)
        db_row.refresh_from_db()
        self.assertTrue(db_row.is_active)

    def test_completed_and_archived_readonly_and_overview_filters(self):
        for ro_movie in (self.movie_completed, self.movie_archived):
            overview = get_production_budget_overview(ro_movie.id, self.org)
            self.assertTrue(overview["summary"]["is_read_only"])

            with self.assertRaises(DRFValidationError):
                add_or_create_department_budget(
                    ro_movie.id,
                    self.org,
                    department_template_id=self.camera_tmpl.id,
                )

            with self.assertRaises(DRFValidationError):
                bulk_update_production_budgets(
                    ro_movie.id,
                    self.org,
                    departments=[
                        {
                            "department_template_id": self.camera_tmpl.id,
                            "allocated_amount": "1000.00",
                        }
                    ],
                )

        # Overview search + allocation filter.
        bulk_update_production_budgets(
            self.movie_planned.id,
            self.org,
            departments=[
                {
                    "department_template_id": self.camera_tmpl.id,
                    "allocated_amount": "1000000.00",
                }
            ],
        )
        full_ov = get_production_budget_overview(self.movie_planned.id, self.org)
        self.assertEqual(full_ov["summary"]["allocation_status"], "FULLY_ALLOCATED")
        self.assertFalse(full_ov["summary"]["is_read_only"])

        allocated_only = get_production_budget_overview(
            self.movie_planned.id,
            self.org,
            allocation_filter="allocated",
        )
        self.assertEqual(len(allocated_only["departments"]), 1)
        self.assertEqual(allocated_only["departments"][0]["code"], "CAMERA")

        camera_search = get_production_budget_overview(
            self.movie_planned.id,
            self.org,
            search="cam",
        )
        self.assertTrue(
            all(
                "cam" in d["name"].lower() or "cam" in d["code"].lower()
                for d in camera_search["departments"]
            )
        )

    def test_validate_production_total_budget_update(self):
        bulk_update_production_budgets(
            self.movie_planned.id,
            self.org,
            departments=[
                {
                    "department_template_id": self.camera_tmpl.id,
                    "allocated_amount": "400000.00",
                }
            ],
        )
        validate_production_total_budget_update(
            self.movie_planned,
            Decimal("400000.00"),
        )
        with self.assertRaises(DRFValidationError):
            validate_production_total_budget_update(
                self.movie_planned,
                Decimal("399999.99"),
            )
        with self.assertRaises(DRFValidationError):
            validate_production_total_budget_update(self.movie_planned, None)


class BudgetConcurrencyTests(TransactionTestCase):
    serialized_rollback = True

    def setUp(self):
        self.org = Organization.objects.create(name="Concurrent Studios")
        self.movie = Production.objects.create(
            organization=self.org,
            name="Concurrent Film",
            code="CNC-01",
            status=Production.Status.ACTIVE,
            start_date=date(2026, 5, 1),
            total_budget=Decimal("5000000.00"),
        )
        self.camera_tmpl, _ = DepartmentTemplate.objects.get_or_create(
            code="CAMERA",
            defaults={"name": "Camera", "sort_order": 10},
        )
        self.food_tmpl, _ = DepartmentTemplate.objects.get_or_create(
            code="FOOD",
            defaults={"name": "Food", "sort_order": 50},
        )

    def test_concurrent_over_budget_bulk_saves_cannot_exceed_total_budget(self):
        barrier = Barrier(2)
        results = []

        def _worker(tmpl_id):
            try:
                barrier.wait(timeout=5)
                bulk_update_production_budgets(
                    self.movie.id,
                    self.org,
                    departments=[
                        {
                            "department_template_id": tmpl_id,
                            "allocated_amount": "3500000.00",
                        }
                    ],
                )
                results.append("ok")
            except DRFValidationError:
                results.append("rejected")
            finally:
                connections.close_all()

        t1 = Thread(target=_worker, args=(self.camera_tmpl.id,))
        t2 = Thread(target=_worker, args=(self.food_tmpl.id,))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        self.assertEqual(sorted(results), ["ok", "rejected"])
        self.assertEqual(
            get_production_allocated_total(self.movie.id),
            Decimal("3500000.00"),
        )

    def test_concurrent_builtin_department_selection_creates_single_row(self):
        barrier = Barrier(2)
        returned_budget_ids = []
        errors = []

        def _alloc_worker():
            try:
                barrier.wait(timeout=5)
                overview = bulk_update_production_budgets(
                    self.movie.id,
                    self.org,
                    departments=[
                        {
                            "department_template_id": self.camera_tmpl.id,
                            "allocated_amount": "100000.00",
                        }
                    ],
                )
                cam_entry = next(
                    d
                    for d in overview["departments"]
                    if d["department_template_id"] == self.camera_tmpl.id
                )
                returned_budget_ids.append(cam_entry["department_budget_id"])
            except Exception as exc:  # pragma: no cover - surfaced below
                errors.append(exc)
            finally:
                connections.close_all()

        t1 = Thread(target=_alloc_worker)
        t2 = Thread(target=_alloc_worker)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        self.assertEqual(errors, [])
        self.assertEqual(len(returned_budget_ids), 2)
        self.assertEqual(returned_budget_ids[0], returned_budget_ids[1])
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie,
                custom_department__department_template=self.camera_tmpl,
            ).count(),
            1,
        )


class BudgetMigrationBackfillTests(TransactionTestCase):
    serialized_rollback = True

    def test_migrations_0003_to_0005_backfill_active_allocations_and_preserve_templates(
        self,
    ):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("budgets", "0001_initial")])
            executor.loader.build_graph()
            executor.migrate([("budgets", "0002_seed_department_library")])
            old_apps = executor.loader.project_state(
                [("budgets", "0002_seed_department_library")]
            ).apps

            OldOrg = old_apps.get_model("accounts", "Organization")
            OldProd = old_apps.get_model("productions", "Production")
            OldDeptTmpl = old_apps.get_model("budgets", "DepartmentTemplate")
            OldSubTmpl = old_apps.get_model(
                "budgets", "DepartmentSubcategoryTemplate"
            )
            OldDeptBudget = old_apps.get_model("budgets", "DepartmentBudget")
            OldSubBudget = old_apps.get_model("budgets", "SubcategoryBudget")

            org = OldOrg.objects.create(name="Backfill Org")
            prod = OldProd.objects.create(
                organization=org,
                name="Backfill Film",
                code="BKF-01",
                status="ACTIVE",
                start_date=date(2026, 5, 1),
                total_budget=Decimal("5000000.00"),
            )
            cam_tmpl = OldDeptTmpl.objects.get(code="CAMERA")
            food_tmpl = OldDeptTmpl.objects.get(code="FOOD")
            cam_sub = OldSubTmpl.objects.filter(
                department_template=cam_tmpl
            ).first()

            cam_budget = OldDeptBudget.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
                is_active=True,
                sort_order=10,
            )
            food_budget = OldDeptBudget.objects.create(
                production=prod,
                department_template=food_tmpl,
                name="Food",
                code="FOOD",
                is_active=True,
                sort_order=50,
            )
            OldSubBudget.objects.create(
                department_budget=cam_budget,
                subcategory_template=cam_sub,
                name="Camera Hire",
                code="CAMERA_HIRE",
                allocated_amount=Decimal("100000.00"),
                is_active=True,
                sort_order=10,
            )
            OldSubBudget.objects.create(
                department_budget=cam_budget,
                subcategory_template=None,
                name="Camera Batta",
                code="CAMERA_BATTA",
                allocated_amount=Decimal("50000.25"),
                is_active=True,
                sort_order=20,
            )
            OldSubBudget.objects.create(
                department_budget=cam_budget,
                subcategory_template=None,
                name="Inactive Legacy Sub",
                code="INACTIVE_SUB",
                allocated_amount=Decimal("999999.00"),
                is_active=False,
                sort_order=30,
            )

            executor.loader.build_graph()
            executor.migrate([("budgets", "0005_remove_subcategory_models")])

            new_apps = executor.loader.project_state(
                [("budgets", "0005_remove_subcategory_models")]
            ).apps
            NewDeptBudget = new_apps.get_model("budgets", "DepartmentBudget")
            NewDeptTmpl = new_apps.get_model("budgets", "DepartmentTemplate")

            migrated_cam = NewDeptBudget.objects.get(pk=cam_budget.pk)
            migrated_food = NewDeptBudget.objects.get(pk=food_budget.pk)
            self.assertEqual(migrated_cam.allocated_amount, Decimal("150000.25"))
            self.assertEqual(migrated_food.allocated_amount, Decimal("0.00"))
            self.assertGreaterEqual(NewDeptTmpl.objects.count(), 19)
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0008_backfills_custom_departments_preserves_pks_and_guards_reverse(
        self,
    ):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
            executor.loader.build_graph()
            apps_0007 = executor.loader.project_state(
                [("budgets", "0007_unique_dept_budget_name_ci")]
            ).apps

            Org0007 = apps_0007.get_model("accounts", "Organization")
            Prod0007 = apps_0007.get_model("productions", "Production")
            Tmpl0007 = apps_0007.get_model("budgets", "DepartmentTemplate")
            Budget0007 = apps_0007.get_model("budgets", "DepartmentBudget")

            org = Org0007.objects.create(name="Mig 0008 Org")
            prod = Prod0007.objects.create(
                organization=org,
                name="Mig 0008 Film",
                code="M08-01",
                status="ACTIVE",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("1000000.00"),
            )
            cam_tmpl = Tmpl0007.objects.get(code="CAMERA")

            cam_row = Budget0007.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name="Camera",
                code="CAMERA",
                allocated_amount=Decimal("200000.00"),
                is_active=True,
                sort_order=10,
            )
            drone_row = Budget0007.objects.create(
                production=prod,
                department_template=None,
                name="Drone Unit",
                code="DRONE_UNIT",
                description="Aerial rig",
                allocated_amount=Decimal("50000.00"),
                is_active=True,
                sort_order=200,
            )
            zero_custom = Budget0007.objects.create(
                production=prod,
                department_template=None,
                name="Zero Legacy Custom",
                code="ZERO_LEGACY_CUSTOM",
                allocated_amount=Decimal("0.00"),
                is_active=False,
                sort_order=210,
            )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
            apps_0008 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            ).apps
            Custom0008 = apps_0008.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0008 = apps_0008.get_model("budgets", "DepartmentBudget")

            # Existing PKs, allocations (including 0.00), and custom identity links preserved.
            m_cam = Budget0008.objects.get(pk=cam_row.pk)
            m_drone = Budget0008.objects.get(pk=drone_row.pk)
            m_zero = Budget0008.objects.get(pk=zero_custom.pk)

            self.assertEqual(m_cam.allocated_amount, Decimal("200000.00"))
            self.assertEqual(m_drone.allocated_amount, Decimal("50000.00"))
            self.assertEqual(m_zero.allocated_amount, Decimal("0.00"))
            self.assertFalse(m_zero.is_active)

            self.assertIsNotNone(m_drone.custom_department_id)
            self.assertIsNotNone(m_zero.custom_department_id)
            cd_drone = Custom0008.objects.get(pk=m_drone.custom_department_id)
            self.assertEqual(cd_drone.name, "Drone Unit")
            self.assertEqual(cd_drone.code, "DRONE_UNIT")
            self.assertEqual(cd_drone.description, "Aerial rig")
            self.assertTrue(cd_drone.is_active)

            # Reverse succeeds cleanly when every custom dept has a linked DepartmentBudget.
            executor.loader.build_graph()
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])

            # Migrate forward again, add an unallocated custom department, and verify reverse refuses.
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
            Custom0008.objects.create(
                production_id=prod.id,
                name="Software Unallocated",
                code="SOFTWARE_UNALLOCATED",
                is_active=True,
                sort_order=220,
            )
            executor.loader.build_graph()
            with self.assertRaises(RuntimeError):
                executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0008_allows_single_blank_and_space_and_preserves_codes_verbatim(
        self,
    ):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
            executor.loader.build_graph()
            apps_0007 = executor.loader.project_state(
                [("budgets", "0007_unique_dept_budget_name_ci")]
            ).apps

            Org0007 = apps_0007.get_model("accounts", "Organization")
            Prod0007 = apps_0007.get_model("productions", "Production")
            Budget0007 = apps_0007.get_model("budgets", "DepartmentBudget")

            org = Org0007.objects.create(name="Blank Code Org")
            prod1 = Prod0007.objects.create(
                organization=org,
                name="Blank Code Film 1",
                code="BCF-01",
                status="ACTIVE",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("1000000.00"),
            )
            prod2 = Prod0007.objects.create(
                organization=org,
                name="Verbatim Code Film 2",
                code="BCF-02",
                status="ACTIVE",
                start_date=date(2026, 6, 2),
                total_budget=Decimal("1000000.00"),
            )

            single_blank = Budget0007.objects.create(
                production=prod1,
                department_template=None,
                name="Single Blank Custom",
                code="",
                allocated_amount=Decimal("10000.00"),
            )
            single_space = Budget0007.objects.create(
                production=prod1,
                department_template=None,
                name="Single Space Custom",
                code=" ",
                allocated_amount=Decimal("15000.00"),
            )
            mixed_row = Budget0007.objects.create(
                production=prod2,
                department_template=None,
                name="Mixed Case Custom",
                code="  Mixed_Legacy_Code  ",
                allocated_amount=Decimal("20000.00"),
            )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
            apps_0008 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            ).apps
            Custom0008 = apps_0008.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0008 = apps_0008.get_model("budgets", "DepartmentBudget")

            b_blank = Budget0008.objects.get(pk=single_blank.pk)
            b_space = Budget0008.objects.get(pk=single_space.pk)
            b_mixed = Budget0008.objects.get(pk=mixed_row.pk)
            cd_blank = Custom0008.objects.get(pk=b_blank.custom_department_id)
            cd_space = Custom0008.objects.get(pk=b_space.custom_department_id)
            cd_mixed = Custom0008.objects.get(pk=b_mixed.custom_department_id)

            self.assertEqual(cd_blank.code, "")
            self.assertEqual(cd_space.code, " ")
            self.assertEqual(cd_mixed.code, "  Mixed_Legacy_Code  ")

            # Reverse round-trip preserves exact verbatim codes on DepartmentBudget.
            executor.loader.build_graph()
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
            Budget0007AfterRev = executor.loader.project_state(
                [("budgets", "0007_unique_dept_budget_name_ci")]
            ).apps.get_model("budgets", "DepartmentBudget")
            self.assertEqual(
                Budget0007AfterRev.objects.get(pk=mixed_row.pk).code,
                "  Mixed_Legacy_Code  ",
            )
            self.assertEqual(
                Budget0007AfterRev.objects.get(pk=single_space.pk).code,
                " ",
            )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0008_real_db_rejects_duplicate_blank_codes_with_exact_ids(
        self,
    ):
        executor = MigrationExecutor(connection)
        constraint_removed = False
        code_constraint = None
        Budget0007 = None
        created_budget_ids = []
        try:
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
            executor.loader.build_graph()
            apps_0007 = executor.loader.project_state(
                [("budgets", "0007_unique_dept_budget_name_ci")]
            ).apps

            Org0007 = apps_0007.get_model("accounts", "Organization")
            Prod0007 = apps_0007.get_model("productions", "Production")
            Budget0007 = apps_0007.get_model("budgets", "DepartmentBudget")

            org = Org0007.objects.create(name="Dup Blank DB Org")
            prod = Prod0007.objects.create(
                organization=org,
                name="Dup Blank DB Film",
                code="DBDF-01",
                status="ACTIVE",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("1000000.00"),
            )

            # Simulate an unindexed legacy database containing two blank codes in one production.
            code_constraint = next(
                c
                for c in Budget0007._meta.constraints
                if c.name == "unique_dept_budget_code_ci"
            )
            with connection.schema_editor() as schema_editor:
                schema_editor.remove_constraint(Budget0007, code_constraint)
            constraint_removed = True

            blank_1 = Budget0007.objects.create(
                production=prod,
                department_template=None,
                name="Legacy Custom One",
                code="",
                allocated_amount=Decimal("10000.00"),
            )
            created_budget_ids.append(blank_1.pk)

            blank_2 = Budget0007.objects.create(
                production=prod,
                department_template=None,
                name="Legacy Custom Two",
                code="",
                allocated_amount=Decimal("20000.00"),
            )
            created_budget_ids.append(blank_2.pk)

            executor.loader.build_graph()
            with self.assertRaises(RuntimeError) as ctx:
                executor.migrate(
                    [
                        (
                            "budgets",
                            "0008_productioncustomdepartment_and_departmentbudget_link",
                        )
                    ]
                )
            msg = str(ctx.exception)
            self.assertIn(f"production_id={prod.id}", msg)
            self.assertIn(f"[{blank_1.id}, {blank_2.id}]", msg)
        finally:
            if Budget0007 is not None and created_budget_ids:
                Budget0007.objects.filter(pk__in=created_budget_ids).delete()
            if (
                constraint_removed
                and Budget0007 is not None
                and code_constraint is not None
            ):
                with connection.schema_editor() as schema_editor:
                    schema_editor.add_constraint(Budget0007, code_constraint)
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0008_rejects_builtin_custom_name_collisions_with_ids_and_names(
        self,
    ):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
            executor.loader.build_graph()
            apps_0007 = executor.loader.project_state(
                [("budgets", "0007_unique_dept_budget_name_ci")]
            ).apps

            Org0007 = apps_0007.get_model("accounts", "Organization")
            Prod0007 = apps_0007.get_model("productions", "Production")
            Tmpl0007 = apps_0007.get_model("budgets", "DepartmentTemplate")
            Budget0007 = apps_0007.get_model("budgets", "DepartmentBudget")

            org = Org0007.objects.create(name="Collision Org")
            prod = Prod0007.objects.create(
                organization=org,
                name="Collision Film",
                code="COL-01",
                status="ACTIVE",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("1000000.00"),
            )
            cam_tmpl = Tmpl0007.objects.get(code="CAMERA")

            colliding = Budget0007.objects.create(
                production=prod,
                department_template=None,
                name="  camera  ",
                code="LEGACY_CAM_CUSTOM",
                allocated_amount=Decimal("30000.00"),
            )

            executor.loader.build_graph()
            with self.assertRaises(RuntimeError) as ctx:
                executor.migrate(
                    [
                        (
                            "budgets",
                            "0008_productioncustomdepartment_and_departmentbudget_link",
                        )
                    ]
                )
            msg = str(ctx.exception)
            self.assertIn(f"department_budget_id={colliding.id}", msg)
            self.assertIn("  camera  ", msg)
            self.assertIn(f"DepartmentTemplate #{cam_tmpl.id}", msg)
            self.assertIn(cam_tmpl.name, msg)

            # Record was neither renamed nor deleted.
            kept = Budget0007.objects.get(pk=colliding.pk)
            self.assertEqual(kept.name, "  camera  ")
            self.assertEqual(kept.allocated_amount, Decimal("30000.00"))
            Budget0007.objects.filter(pk=colliding.pk).delete()
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0009_enforces_same_production_fk_and_reverses_cleanly(
        self,
    ):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
            executor.loader.build_graph()
            apps_0008 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            ).apps
            Org0008 = apps_0008.get_model("accounts", "Organization")
            Prod0008 = apps_0008.get_model("productions", "Production")
            Custom0008 = apps_0008.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0008 = apps_0008.get_model("budgets", "DepartmentBudget")

            org = Org0008.objects.create(name="Mig 0009 Org")
            prod_a = Prod0008.objects.create(
                organization=org,
                name="Mig 0009 Film A",
                code="M09-A",
                status="ACTIVE",
                start_date=date(2026, 6, 1),
                total_budget=Decimal("1000000.00"),
            )
            prod_b = Prod0008.objects.create(
                organization=org,
                name="Mig 0009 Film B",
                code="M09-B",
                status="ACTIVE",
                start_date=date(2026, 6, 2),
                total_budget=Decimal("1000000.00"),
            )
            cd_b = Custom0008.objects.create(
                production=prod_b,
                name="Foreign Rig",
                code="FOREIGN_RIG",
            )
            bad_row = Budget0008.objects.create(
                production=prod_a,
                custom_department=cd_b,
                name="Foreign Rig",
                code="FOREIGN_RIG",
                allocated_amount=Decimal("5000.00"),
            )

            # Applying 0009 fails clearly when mismatched data exists.
            executor.loader.build_graph()
            with self.assertRaises(RuntimeError):
                executor.migrate(
                    [
                        (
                            "budgets",
                            "0009_departmentbudget_custom_same_production_fk",
                        )
                    ]
                )

            # Fix the invalid link, migrate cleanly to 0009, verify DB FK blocks mismatch, and reverse cleanly.
            Budget0008.objects.filter(pk=bad_row.pk).delete()
            cd_a = Custom0008.objects.create(
                production=prod_a,
                name="Valid Rig",
                code="VALID_RIG",
            )
            Budget0008.objects.create(
                production=prod_a,
                custom_department=cd_a,
                name="Valid Rig",
                code="VALID_RIG",
                allocated_amount=Decimal("5000.00"),
            )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0009_departmentbudget_custom_same_production_fk",
                    )
                ]
            )
            apps_0009 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0009_departmentbudget_custom_same_production_fk",
                    )
                ]
            ).apps
            Budget0009 = apps_0009.get_model("budgets", "DepartmentBudget")

            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    Budget0009.objects.create(
                        production_id=prod_a.id,
                        custom_department_id=cd_b.id,
                        name="Cross Prod Block",
                        code="CROSS_PROD_BLOCK",
                        allocated_amount=Decimal("1000.00"),
                    )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0008_reverse_guards_divergent_active_status_and_allows_matching(
        self,
    ):
        executor = MigrationExecutor(connection)

        try:
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
            apps_0008 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            ).apps

            Organization0008 = apps_0008.get_model("accounts", "Organization")
            Production0008 = apps_0008.get_model("productions", "Production")
            Custom0008 = apps_0008.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0008 = apps_0008.get_model("budgets", "DepartmentBudget")

            org = Organization0008.objects.create(name="Mig 0008 Rev Guard Org")
            prod = Production0008.objects.create(
                organization=org,
                name="Mig 0008 Rev Guard Film",
                code="M08-REV-G",
                status="ACTIVE",
                start_date=date(2026, 7, 1),
                total_budget=Decimal("1000000.00"),
            )

            # Matching active pair (True/True) and matching inactive pair (False/False)
            cd_active = Custom0008.objects.create(
                production=prod,
                name="Matching Active Rig",
                code="MATCH_ACTIVE",
                is_active=True,
                sort_order=200,
            )
            db_active = Budget0008.objects.create(
                production=prod,
                custom_department=cd_active,
                name="Matching Active Rig",
                code="MATCH_ACTIVE",
                allocated_amount=Decimal("25000.00"),
                is_active=True,
                sort_order=200,
            )
            cd_inactive = Custom0008.objects.create(
                production=prod,
                name="Matching Inactive Rig",
                code="MATCH_INACTIVE",
                is_active=False,
                sort_order=210,
            )
            db_inactive = Budget0008.objects.create(
                production=prod,
                custom_department=cd_inactive,
                name="Matching Inactive Rig",
                code="MATCH_INACTIVE",
                allocated_amount=Decimal("15000.00"),
                is_active=False,
                sort_order=210,
            )

            # Matching statuses reverse cleanly to 0007 preserving both is_active states.
            executor.loader.build_graph()
            executor.migrate([("budgets", "0007_unique_dept_budget_name_ci")])
            apps_0007 = executor.loader.project_state(
                [("budgets", "0007_unique_dept_budget_name_ci")]
            ).apps
            Budget0007 = apps_0007.get_model("budgets", "DepartmentBudget")
            rev_active = Budget0007.objects.get(pk=db_active.pk)
            rev_inactive = Budget0007.objects.get(pk=db_inactive.pk)
            self.assertTrue(rev_active.is_active)
            self.assertFalse(rev_inactive.is_active)

            # Migrate forward to 0008 again to test divergent active statuses.
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            )
            apps_0008_again = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0008_productioncustomdepartment_and_departmentbudget_link",
                    )
                ]
            ).apps
            Custom0008Again = apps_0008_again.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0008Again = apps_0008_again.get_model(
                "budgets", "DepartmentBudget"
            )

            # Case A: custom is_active=False, linked DepartmentBudget is_active=True
            cd_div_a = Custom0008Again.objects.get(
                production_id=prod.id, name="Matching Active Rig"
            )
            db_div_a = Budget0008Again.objects.get(pk=db_active.pk)
            Custom0008Again.objects.filter(pk=cd_div_a.pk).update(
                is_active=False
            )

            executor.loader.build_graph()
            with self.assertRaises(RuntimeError) as ctx_a:
                executor.migrate(
                    [("budgets", "0007_unique_dept_budget_name_ci")]
                )
            msg_a = str(ctx_a.exception)
            self.assertIn(str(prod.id), msg_a)
            self.assertIn(str(cd_div_a.pk), msg_a)
            self.assertIn(str(db_div_a.pk), msg_a)
            cd_div_a.refresh_from_db()
            db_div_a.refresh_from_db()
            self.assertFalse(cd_div_a.is_active)
            self.assertTrue(db_div_a.is_active)

            # Align Case A back and test Case B: custom is_active=True, DepartmentBudget is_active=False
            Custom0008Again.objects.filter(pk=cd_div_a.pk).update(is_active=True)
            cd_div_b = Custom0008Again.objects.get(
                production_id=prod.id, name="Matching Inactive Rig"
            )
            db_div_b = Budget0008Again.objects.get(pk=db_inactive.pk)
            Custom0008Again.objects.filter(pk=cd_div_b.pk).update(is_active=True)

            executor.loader.build_graph()
            with self.assertRaises(RuntimeError) as ctx_b:
                executor.migrate(
                    [("budgets", "0007_unique_dept_budget_name_ci")]
                )
            msg_b = str(ctx_b.exception)
            self.assertIn(str(prod.id), msg_b)
            self.assertIn(str(cd_div_b.pk), msg_b)
            self.assertIn(str(db_div_b.pk), msg_b)
            cd_div_b.refresh_from_db()
            db_div_b.refresh_from_db()
            self.assertTrue(cd_div_b.is_active)
            self.assertFalse(db_div_b.is_active)
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0010_migrates_descriptions_removes_budget_field_and_guards_reverse(
        self,
    ):
        executor = MigrationExecutor(connection)

        try:
            executor.migrate(
                [
                    (
                        "budgets",
                        "0009_departmentbudget_custom_same_production_fk",
                    )
                ]
            )
            apps_0009 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0009_departmentbudget_custom_same_production_fk",
                    )
                ]
            ).apps

            Organization0009 = apps_0009.get_model("accounts", "Organization")
            Production0009 = apps_0009.get_model("productions", "Production")
            Template0009 = apps_0009.get_model("budgets", "DepartmentTemplate")
            Custom0009 = apps_0009.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0009 = apps_0009.get_model("budgets", "DepartmentBudget")

            org = Organization0009.objects.create(name="Mig 0010 Org")
            prod = Production0009.objects.create(
                organization=org,
                name="Mig 0010 Film",
                code="M10-FILM",
                status="ACTIVE",
                start_date=date(2026, 8, 1),
                total_budget=Decimal("1000000.00"),
            )
            cam_tmpl = Template0009.objects.get(code="CAMERA")
            cam_budget = Budget0009.objects.create(
                production=prod,
                department_template=cam_tmpl,
                name=cam_tmpl.name,
                code=cam_tmpl.code,
                description="  Legacy Camera Budget Override  ",
                allocated_amount=Decimal("100000.00"),
            )
            cd_blank = Custom0009.objects.create(
                production=prod,
                name="Legacy Blank Custom",
                code="LEGACY_BLANK_CUSTOM",
                description="",
            )
            Budget0009.objects.create(
                production=prod,
                custom_department=cd_blank,
                name="Legacy Blank Custom",
                code="LEGACY_BLANK_CUSTOM",
                description="Recovered from budget row",
                allocated_amount=Decimal("25000.00"),
            )
            cd_existing = Custom0009.objects.create(
                production=prod,
                name="Canonical Custom",
                code="CANONICAL_CUSTOM",
                description="Canonical custom description",
            )
            Budget0009.objects.create(
                production=prod,
                custom_department=cd_existing,
                name="Canonical Custom",
                code="CANONICAL_CUSTOM",
                description="Older budget description",
                allocated_amount=Decimal("30000.00"),
            )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    )
                ]
            )
            apps_0010 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    )
                ]
            ).apps

            Desc0010 = apps_0010.get_model(
                "budgets", "ProductionDepartmentDescription"
            )
            Custom0010 = apps_0010.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0010 = apps_0010.get_model("budgets", "DepartmentBudget")

            self.assertNotIn(
                "description",
                [f.name for f in Budget0010._meta.fields],
            )
            migrated_override = Desc0010.objects.get(
                production_id=prod.id,
                department_template_id=cam_tmpl.id,
            )
            self.assertEqual(
                migrated_override.description,
                "Legacy Camera Budget Override",
            )
            self.assertEqual(
                Custom0010.objects.get(pk=cd_blank.pk).description,
                "Recovered from budget row",
            )
            self.assertEqual(
                Custom0010.objects.get(pk=cd_existing.pk).description,
                "Canonical custom description",
            )

            # Non-empty unallocated ProductionDepartmentDescription blocks reverse cleanly.
            food_tmpl = Template0009.objects.get(code="FOOD")
            unalloc_desc = Desc0010.objects.create(
                production_id=prod.id,
                department_template_id=food_tmpl.id,
                description="Unallocated food override",
            )
            executor.loader.build_graph()
            with self.assertRaises(RuntimeError) as rev_err:
                executor.migrate(
                    [
                        (
                            "budgets",
                            "0009_departmentbudget_custom_same_production_fk",
                        )
                    ]
                )
            self.assertIn(str(unalloc_desc.id), str(rev_err.exception))

            # Remove unallocated override -> reverse restores descriptions onto DepartmentBudget.
            Desc0010.objects.filter(pk=unalloc_desc.pk).delete()
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0009_departmentbudget_custom_same_production_fk",
                    )
                ]
            )
            apps_rev = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0009_departmentbudget_custom_same_production_fk",
                    )
                ]
            ).apps
            BudgetRev = apps_rev.get_model("budgets", "DepartmentBudget")
            self.assertEqual(
                BudgetRev.objects.get(pk=cam_budget.pk).description,
                "Legacy Camera Budget Override",
            )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0011_consolidates_into_three_models_preserving_data_and_schedule(
        self,
    ):
        executor = MigrationExecutor(connection)

        try:
            executor.migrate(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )
            apps_0010 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            ).apps

            Org0010 = apps_0010.get_model("accounts", "Organization")
            Prod0010 = apps_0010.get_model("productions", "Production")
            Tmpl0010 = apps_0010.get_model("budgets", "DepartmentTemplate")
            Custom0010 = apps_0010.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Desc0010 = apps_0010.get_model(
                "budgets", "ProductionDepartmentDescription"
            )
            Budget0010 = apps_0010.get_model("budgets", "DepartmentBudget")

            Sched0010 = apps_0010.get_model("schedules", "Schedule")
            Day0010 = apps_0010.get_model("schedules", "ShootingDay")
            DayDept0010 = apps_0010.get_model(
                "schedules", "ScheduleDayDepartment"
            )
            CustSub0010 = apps_0010.get_model(
                "schedules", "ScheduleCustomSubcategory"
            )
            Shared0010 = apps_0010.get_model("schedules", "ScheduleSharedCost")

            org = Org0010.objects.create(name="Mig 0011 Org")
            prod_a = Prod0010.objects.create(
                organization=org,
                name="Mig 0011 Film A",
                code="M11-A",
                status="ACTIVE",
                start_date=date(2026, 9, 1),
                total_budget=Decimal("5000000.00"),
            )
            prod_b = Prod0010.objects.create(
                organization=org,
                name="Mig 0011 Film B",
                code="M11-B",
                status="ACTIVE",
                start_date=date(2026, 9, 10),
                total_budget=Decimal("2000000.00"),
            )
            cam_tmpl = Tmpl0010.objects.get(code="CAMERA")
            food_tmpl = Tmpl0010.objects.get(code="FOOD")
            light_tmpl = Tmpl0010.objects.get(code="LIGHTING")

            cam_budget = Budget0010.objects.create(
                production=prod_a,
                department_template=cam_tmpl,
                name=cam_tmpl.name,
                code=cam_tmpl.code,
                allocated_amount=Decimal("150000.00"),
                is_active=True,
                sort_order=10,
            )
            Desc0010.objects.create(
                production=prod_a,
                department_template=cam_tmpl,
                description="Prod A camera rig override",
            )
            food_desc = Desc0010.objects.create(
                production=prod_a,
                department_template=food_tmpl,
                description="Prod A catering override",
            )
            light_budget = Budget0010.objects.create(
                production=prod_a,
                department_template=light_tmpl,
                name=light_tmpl.name,
                code=light_tmpl.code,
                allocated_amount=Decimal("75000.00"),
                is_active=False,
                sort_order=20,
            )
            drone_cd = Custom0010.objects.create(
                production=prod_a,
                name="Drone Unit",
                code="DRONE_UNIT",
                description="Aerial drone team",
                is_active=True,
                sort_order=200,
            )
            drone_budget = Budget0010.objects.create(
                production=prod_a,
                custom_department=drone_cd,
                name="Drone Unit",
                code="DRONE_UNIT",
                allocated_amount=Decimal("80000.00"),
                is_active=True,
                sort_order=200,
            )
            steadicam_cd = Custom0010.objects.create(
                production=prod_a,
                name="Steadicam Unit",
                code="STEADICAM_UNIT",
                description="Stabilizer gear",
                is_active=True,
                sort_order=210,
            )
            other_cd = Custom0010.objects.create(
                production=prod_b,
                name="Prod B VFX",
                code="PROD_B_VFX",
                description="Prod B only",
                is_active=True,
            )

            sched = Sched0010.objects.create(
                production=prod_a,
                schedule_number=1,
                name="Schedule 1",
            )
            day = Day0010.objects.create(schedule=sched, day_number=1)
            dd_cam = DayDept0010.objects.create(
                shooting_day=day,
                department_budget=cam_budget,
                name="Camera",
                code="CAMERA",
            )
            dd_drone = DayDept0010.objects.create(
                shooting_day=day,
                department_budget=drone_budget,
                name="Drone Unit",
                code="DRONE_UNIT",
            )
            csub = CustSub0010.objects.create(
                production=prod_a,
                department_budget=cam_budget,
                name="Special Camera Rig",
                code="SPECIAL_CAMERA_RIG",
            )
            sc = Shared0010.objects.create(
                schedule=sched,
                department_budget=cam_budget,
                custom_subcategory=csub,
                title="Shared Package",
                total_amount=Decimal("25000.00"),
            )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )
            apps_0011 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            ).apps

            Custom0011 = apps_0011.get_model(
                "budgets", "ProductionCustomDepartment"
            )
            Budget0011 = apps_0011.get_model("budgets", "DepartmentBudget")
            DayDept0011 = apps_0011.get_model(
                "schedules", "ScheduleDayDepartment"
            )
            CustSub0011 = apps_0011.get_model(
                "schedules", "ScheduleCustomSubcategory"
            )
            Shared0011 = apps_0011.get_model("schedules", "ScheduleSharedCost")

            self.assertNotIn(
                "budgets_productiondepartmentdescription",
                connection.introspection.table_names(),
            )
            budget_fields = {f.name for f in Budget0011._meta.fields}
            self.assertNotIn("department_template", budget_fields)
            self.assertNotIn("name", budget_fields)
            self.assertNotIn("code", budget_fields)
            self.assertNotIn("description", budget_fields)

            cam_pcd = Custom0011.objects.get(
                production_id=prod_a.id,
                department_template_id=cam_tmpl.id,
            )
            self.assertEqual(cam_pcd.name, "")
            self.assertEqual(cam_pcd.code, "")
            self.assertEqual(cam_pcd.description, "Prod A camera rig override")

            food_pcd = Custom0011.objects.get(
                production_id=prod_a.id,
                department_template_id=food_tmpl.id,
            )
            self.assertEqual(food_pcd.description, "Prod A catering override")
            self.assertEqual(food_pcd.created_at, food_desc.created_at)

            light_pcd = Custom0011.objects.get(
                production_id=prod_a.id,
                department_template_id=light_tmpl.id,
            )
            self.assertEqual(light_pcd.description, "")

            m_cam = Budget0011.objects.get(pk=cam_budget.pk)
            self.assertEqual(m_cam.custom_department_id, cam_pcd.pk)
            self.assertEqual(m_cam.allocated_amount, Decimal("150000.00"))
            self.assertTrue(m_cam.is_active)

            m_light = Budget0011.objects.get(pk=light_budget.pk)
            self.assertEqual(m_light.custom_department_id, light_pcd.pk)
            self.assertEqual(m_light.allocated_amount, Decimal("75000.00"))
            self.assertFalse(m_light.is_active)

            m_drone = Budget0011.objects.get(pk=drone_budget.pk)
            self.assertEqual(m_drone.custom_department_id, drone_cd.pk)
            self.assertEqual(m_drone.allocated_amount, Decimal("80000.00"))

            self.assertEqual(
                Custom0011.objects.get(pk=steadicam_cd.pk).description,
                "Stabilizer gear",
            )
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    Budget0011.objects.create(
                        production_id=prod_a.id,
                        custom_department_id=other_cd.pk,
                        allocated_amount=Decimal("100.00"),
                    )

            self.assertEqual(
                DayDept0011.objects.get(pk=dd_cam.pk).department_budget_id,
                cam_budget.pk,
            )
            self.assertEqual(
                DayDept0011.objects.get(pk=dd_drone.pk).department_budget_id,
                drone_budget.pk,
            )
            self.assertEqual(
                CustSub0011.objects.get(pk=csub.pk).department_budget_id,
                cam_budget.pk,
            )
            self.assertEqual(
                Shared0011.objects.get(pk=sc.pk).department_budget_id,
                cam_budget.pk,
            )

            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )
            apps_rev = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    )
                ]
            ).apps
            DescRev = apps_rev.get_model(
                "budgets", "ProductionDepartmentDescription"
            )
            BudgetRev = apps_rev.get_model("budgets", "DepartmentBudget")
            rev_cam_desc = DescRev.objects.get(
                production_id=prod_a.id,
                department_template_id=cam_tmpl.id,
            )
            self.assertEqual(
                rev_cam_desc.description, "Prod A camera rig override"
            )
            rev_food_desc = DescRev.objects.get(
                production_id=prod_a.id,
                department_template_id=food_tmpl.id,
            )
            self.assertEqual(
                rev_food_desc.description, "Prod A catering override"
            )
            rev_cam_budget = BudgetRev.objects.get(pk=cam_budget.pk)
            self.assertEqual(rev_cam_budget.department_template_id, cam_tmpl.id)
            self.assertEqual(rev_cam_budget.name, cam_tmpl.name)
            self.assertEqual(
                BudgetRev.objects.get(pk=drone_budget.pk).custom_department_id,
                drone_cd.pk,
            )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )

    def test_migration_0011_rejects_duplicate_names_and_reports_ids(self):
        executor = MigrationExecutor(connection)

        try:
            executor.migrate(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )
            apps_0010 = executor.loader.project_state(
                [
                    (
                        "budgets",
                        "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
                    )
                ]
            ).apps

            Org0010 = apps_0010.get_model("accounts", "Organization")
            Prod0010 = apps_0010.get_model("productions", "Production")
            Custom0010 = apps_0010.get_model(
                "budgets", "ProductionCustomDepartment"
            )

            org = Org0010.objects.create(name="Conflict 0011 Org")
            prod = Prod0010.objects.create(
                organization=org,
                name="Conflict Film",
                code="CNF-11",
                status="ACTIVE",
                start_date=date(2026, 9, 1),
                total_budget=Decimal("1000000.00"),
            )

            with connection.cursor() as cursor:
                cursor.execute(
                    "DROP INDEX IF EXISTS unique_prod_custom_dept_name_ci;"
                )
            c1 = Custom0010.objects.create(
                production=prod,
                name="Camera",
                code="CAMERA_DUP_1",
            )
            c2 = Custom0010.objects.create(
                production=prod,
                name="  camera ",
                code="CAMERA_DUP_2",
            )

            executor.loader.build_graph()
            with self.assertRaises(RuntimeError) as ctx:
                executor.migrate(
                    [
                        (
                            "budgets",
                            "0011_consolidate_production_department_descriptions",
                        )
                    ]
                )
            msg = str(ctx.exception)
            self.assertIn(str(c1.pk), msg)
            self.assertIn(str(c2.pk), msg)
            self.assertIn(str(prod.pk), msg)

            Custom0010.objects.filter(pk__in=[c1.pk, c2.pk]).delete()
            with connection.cursor() as cursor:
                cursor.execute(
                    "CREATE UNIQUE INDEX unique_prod_custom_dept_name_ci "
                    "ON budgets_productioncustomdepartment (production_id, (LOWER(TRIM(name))));"
                )
        finally:
            executor.loader.build_graph()
            executor.migrate(
                [
                    (
                        "budgets",
                        "0011_consolidate_production_department_descriptions",
                    ),
                    (
                        "schedules",
                        "0007_scheduleestimaterevision_estimate_item_id_snapshot",
                    ),
                ]
            )