from datetime import date
from decimal import Decimal
from threading import Barrier, Thread
from types import SimpleNamespace

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError
from django.test import TestCase, TransactionTestCase
from rest_framework.exceptions import ValidationError as DRFValidationError

from accounts.models import Organization
from productions.models import Production

from .models import (
    DepartmentBudget,
    DepartmentTemplate,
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
    get_production_allocated_total,
    get_production_budget_overview,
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

        DepartmentBudget.objects.create(
            production=self.movie_a,
            name="Drone Unit",
            code="DRONE_UNIT",
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            name="Drone Unit Alpha",
            code="DRONE_UNIT_2",
        )
        next_code = build_unique_budget_code(
            "Drone Unit",
            DepartmentBudget.objects.filter(production=self.movie_a),
            fallback="DEPARTMENT",
        )
        self.assertEqual(next_code, "DRONE_UNIT_3")

    def test_department_budget_direct_allocation_and_constraints(self):
        cam = DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=self.camera_tmpl,
            name="Camera",
        )
        self.assertEqual(cam.code, "CAMERA")
        self.assertEqual(cam.allocated_amount, Decimal("0.00"))

        cam.allocated_amount = Decimal("500000.75")
        cam.full_clean()
        cam.save()
        cam.refresh_from_db()
        self.assertEqual(cam.allocated_amount, Decimal("500000.75"))

        bad_neg = DepartmentBudget(
            production=self.movie_a,
            name="Negative Test",
            allocated_amount=Decimal("-1.00"),
        )
        with self.assertRaises(DjangoValidationError):
            bad_neg.full_clean()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DepartmentBudget.objects.create(
                    production=self.movie_a,
                    name="DB Negative Check",
                    allocated_amount=Decimal("-0.01"),
                )

    def test_custom_department_isolated_per_production(self):
        custom = DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=None,
            name="Drone Unit",
            allocated_amount=Decimal("250000.00"),
        )
        self.assertEqual(custom.code, "DRONE_UNIT")
        self.assertFalse(
            DepartmentTemplate.objects.filter(name__iexact="Drone Unit").exists()
        )
        self.assertFalse(
            DepartmentBudget.objects.filter(
                production=self.movie_b,
                name__iexact="Drone Unit",
            ).exists()
        )

    def test_protected_foreign_keys_and_inactive_exclusion(self):
        cam = DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=self.camera_tmpl,
            name="Camera",
            allocated_amount=Decimal("400000.00"),
        )
        DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=self.lighting_tmpl,
            name="Lighting",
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
            "unique_dept_budget_code_ci",
        )
        self.assertTrue(
            _is_code_uniqueness_error(matching_exc, "unique_dept_budget_code_ci")
        )

        other_exc = IntegrityError("dup")
        other_exc.__cause__ = FakePgError(
            "23505",
            "unique_active_dept_budget_name",
        )
        self.assertFalse(
            _is_code_uniqueness_error(other_exc, "unique_dept_budget_code_ci")
        )

        attempts = {"count": 0}

        def _flaky_save():
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise matching_exc
            return "ok"

        self.assertEqual(
            _save_with_code_retry(_flaky_save, "unique_dept_budget_code_ci"),
            "ok",
        )

    def test_add_or_create_department_and_null_budget_selection(self):
        cam, created = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
            reuse_existing_active=True,
            return_created=True,
        )
        self.assertTrue(created)
        self.assertEqual(cam.allocated_amount, ZERO)

        same_cam, created_again = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
            reuse_existing_active=True,
            return_created=True,
        )
        self.assertFalse(created_again)
        self.assertEqual(same_cam.id, cam.id)

        custom, custom_created = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            name="Drone Unit",
            return_created=True,
        )
        self.assertTrue(custom_created)
        self.assertIsNone(custom.department_template_id)
        self.assertEqual(custom.allocated_amount, ZERO)

        # Case-insensitive duplicate active name is rejected.
        with self.assertRaises(DRFValidationError):
            add_or_create_department_budget(
                self.movie_unconfigured.id,
                self.org,
                name="camera",
            )

    def test_bulk_update_atomicity_duplicate_guard_and_null_budget_rules(self):
        cam = add_or_create_department_budget(
            self.movie_active.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
        )
        drone = add_or_create_department_budget(
            self.movie_active.id,
            self.org,
            name="Drone Unit",
        )
        other_dept = add_or_create_department_budget(
            self.other_movie.id,
            self.other_org,
            name="Other Custom",
        )

        # Cross-reference duplicates must fail in BOTH orders.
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
                        "department_template_id": self.camera_tmpl.id,
                        "allocated_amount": "200000.00",
                    },
                    {"id": cam.id, "allocated_amount": "100000.00"},
                ],
            )

        # Foreign production department ID must be rejected.
        with self.assertRaises(DRFValidationError):
            bulk_update_production_budgets(
                self.movie_active.id,
                self.org,
                departments=[
                    {"id": other_dept.id, "allocated_amount": "10000.00"},
                ],
            )

        # Valid bulk save updating existing custom + existing builtin + untouched template.
        overview = bulk_update_production_budgets(
            self.movie_active.id,
            self.org,
            departments=[
                {"id": cam.id, "allocated_amount": "500000.00"},
                {"id": drone.id, "allocated_amount": "100000.00"},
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
                department_template=self.lighting_tmpl,
            ).exists()
        )

        # NULL total_budget: saving 0.00 is permitted, positive allocation is rejected.
        unconf_cam = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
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
                departments=[{"id": unconf_cam.id, "allocated_amount": "100.00"}],
            )
        self.assertIn(NOT_CONFIGURED_MESSAGE, str(exc_ctx.exception))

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
        returned_ids = []

        def _select_worker():
            try:
                barrier.wait(timeout=5)
                dept = add_or_create_department_budget(
                    self.movie.id,
                    self.org,
                    department_template_id=self.camera_tmpl.id,
                    reuse_existing_active=True,
                )
                returned_ids.append(dept.id)
            finally:
                connections.close_all()

        t1 = Thread(target=_select_worker)
        t2 = Thread(target=_select_worker)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        self.assertEqual(len(returned_ids), 2)
        self.assertEqual(returned_ids[0], returned_ids[1])
        self.assertEqual(
            DepartmentBudget.objects.filter(
                production=self.movie,
                department_template=self.camera_tmpl,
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
            executor.migrate([("budgets", "0005_remove_subcategory_models")])