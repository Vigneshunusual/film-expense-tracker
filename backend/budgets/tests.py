from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from rest_framework.exceptions import ValidationError as DRFValidationError

from accounts.models import Organization
from productions.models import Production

from .models import (
    DepartmentBudget,
    DepartmentSubcategoryTemplate,
    DepartmentTemplate,
    SubcategoryBudget,
    build_unique_budget_code,
    generate_budget_code,
)
from .services import (
    MAX_ALLOCATED_AMOUNT,
    NOT_CONFIGURED_MESSAGE,
    _is_code_uniqueness_error,
    _save_with_code_retry,
    _to_non_negative_decimal,
    add_or_create_department_budget,
    add_subcategory_budget,
    get_production_budget_overview,
    restore_department_budget,
    restore_subcategory_budget,
    save_department_subcategories,
    soft_remove_department_budget,
    soft_remove_subcategory_budget,
    update_department_budget,
    update_subcategory_budget,
    validate_production_total_budget_update,
)


class BuiltInLibrarySeedTests(TestCase):
    def test_seed_migration_populated_departments_and_subcategories(self):
        self.assertGreaterEqual(DepartmentTemplate.objects.count(), 19)
        camera = DepartmentTemplate.objects.filter(code="CAMERA").first()
        self.assertIsNotNone(camera)
        self.assertEqual(camera.name, "Camera")

        camera_sub_codes = set(
            DepartmentSubcategoryTemplate.objects.filter(
                department_template=camera
            ).values_list("code", flat=True)
        )
        self.assertIn("CAMERA_CAMERA_HIRE", camera_sub_codes)
        self.assertIn("CAMERA_CAMERA_BATTA", camera_sub_codes)
        self.assertIn("CAMERA_MAINTENANCE", camera_sub_codes)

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
            start_date=date(2026, 5, 1),
            total_budget=Decimal("5000000.00"),
        )
        self.movie_b = Production.objects.create(
            organization=self.org,
            name="Movie B",
            code="MOV-B",
            start_date=date(2026, 6, 1),
            total_budget=Decimal("3000000.00"),
        )
        self.camera_tmpl = DepartmentTemplate.objects.get(code="CAMERA")
        self.lighting_tmpl = DepartmentTemplate.objects.get(code="LIGHTING")
        self.camera_hire_tmpl = DepartmentSubcategoryTemplate.objects.get(
            department_template=self.camera_tmpl,
            code="CAMERA_CAMERA_HIRE",
        )

    def test_code_generation_formats_fallback_and_length_cap(self):
        self.assertEqual(generate_budget_code("Camera"), "CAMERA")
        self.assertEqual(
            generate_budget_code("VFX Department"), "VFX_DEPARTMENT"
        )
        self.assertEqual(
            generate_budget_code("Drone Camera Hire"), "DRONE_CAMERA_HIRE"
        )
        self.assertEqual(generate_budget_code("Hair & Makeup"), "HAIR_MAKEUP")
        self.assertEqual(
            generate_budget_code("---!!!---", fallback="DEPARTMENT"),
            "DEPARTMENT",
        )
        self.assertEqual(
            generate_budget_code("", fallback="SUBCATEGORY"),
            "SUBCATEGORY",
        )

        max_name = "X" * 150
        base_code = build_unique_budget_code(
            max_name,
            DepartmentBudget.objects.none(),
            fallback="DEPARTMENT",
        )
        self.assertLessEqual(len(base_code), 100)

    def test_code_collision_suffixes_respect_inactive_rows(self):
        first = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="VFX Department",
        )
        self.assertEqual(first.code, "VFX_DEPARTMENT")

        # Soft-remove first row; a second row generating the same base slug
        # must still get _2 instead of colliding on unique_dept_budget_code_ci.
        first.is_active = False
        first.save()

        second = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="VFX-Department",
        )
        self.assertEqual(second.code, "VFX_DEPARTMENT_2")

        third = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="VFX / Department",
        )
        self.assertEqual(third.code, "VFX_DEPARTMENT_3")

    def test_custom_codes_stay_stable_across_renames(self):
        dept = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="VFX Department",
        )
        self.assertEqual(dept.code, "VFX_DEPARTMENT")

        dept.name = "Visual Effects Unit"
        dept.save()
        dept.refresh_from_db()
        self.assertEqual(dept.name, "Visual Effects Unit")
        self.assertEqual(dept.code, "VFX_DEPARTMENT")

        sub = SubcategoryBudget.objects.create(
            department_budget=dept,
            name="Drone Camera Hire",
            allocated_amount=Decimal("25000.00"),
        )
        self.assertEqual(sub.code, "DRONE_CAMERA_HIRE")

        sub.name = "Heavy Drone Rental"
        sub.save()
        sub.refresh_from_db()
        self.assertEqual(sub.name, "Heavy Drone Rental")
        self.assertEqual(sub.code, "DRONE_CAMERA_HIRE")

    def test_department_allocated_amount_sums_only_active_subcategories(self):
        cam = DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=self.camera_tmpl,
            name=self.camera_tmpl.name,
        )
        self.assertEqual(cam.code, "CAMERA")

        SubcategoryBudget.objects.create(
            department_budget=cam,
            subcategory_template=self.camera_hire_tmpl,
            name=self.camera_hire_tmpl.name,
            allocated_amount=Decimal("100000.00"),
        )
        SubcategoryBudget.objects.create(
            department_budget=cam,
            name="Camera Batta",
            allocated_amount=Decimal("20000.00"),
        )
        SubcategoryBudget.objects.create(
            department_budget=cam,
            name="Maintenance",
            allocated_amount=Decimal("10000.00"),
        )
        SubcategoryBudget.objects.create(
            department_budget=cam,
            name="Old Removed Item",
            allocated_amount=Decimal("99000.00"),
            is_active=False,
        )

        self.assertEqual(cam.allocated_amount, Decimal("130000.00"))

    def test_subcategory_clean_enforces_builtin_parent_rules(self):
        custom_dept = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="Custom Unit",
        )
        invalid_under_custom = SubcategoryBudget(
            department_budget=custom_dept,
            subcategory_template=self.camera_hire_tmpl,
            name=self.camera_hire_tmpl.name,
        )
        with self.assertRaises(DjangoValidationError):
            invalid_under_custom.full_clean()

        lighting_dept = DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=self.lighting_tmpl,
            name=self.lighting_tmpl.name,
        )
        mismatched = SubcategoryBudget(
            department_budget=lighting_dept,
            subcategory_template=self.camera_hire_tmpl,
            name=self.camera_hire_tmpl.name,
        )
        with self.assertRaises(DjangoValidationError):
            mismatched.full_clean()

    def test_negative_allocation_rejected_by_clean_and_db_constraint(self):
        custom_dept = DepartmentBudget.objects.create(
            production=self.movie_a,
            name="Custom Unit",
        )
        sub = SubcategoryBudget(
            department_budget=custom_dept,
            name="Invalid Negative",
            allocated_amount=Decimal("-1.00"),
        )
        with self.assertRaises(DjangoValidationError):
            sub.full_clean()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SubcategoryBudget.objects.create(
                    department_budget=custom_dept,
                    name="Invalid Negative DB",
                    allocated_amount=Decimal("-1.00"),
                )

    def test_protect_prevents_deleting_referenced_production_or_template(self):
        DepartmentBudget.objects.create(
            production=self.movie_a,
            department_template=self.camera_tmpl,
            name=self.camera_tmpl.name,
        )
        with self.assertRaises(ProtectedError):
            self.movie_a.delete()
        with self.assertRaises(ProtectedError):
            self.camera_tmpl.delete()


class BudgetServiceFinancialAndRetryTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Studio Alpha")
        self.movie_unconfigured = Production.objects.create(
            organization=self.org,
            name="Unconfigured Movie",
            code="UNCONF-1",
            start_date=date(2026, 4, 1),
            total_budget=None,
        )
        self.movie_a = Production.objects.create(
            organization=self.org,
            name="Movie A",
            code="MOV-A",
            start_date=date(2026, 5, 1),
            total_budget=Decimal("500000.00"),
        )
        self.movie_b = Production.objects.create(
            organization=self.org,
            name="Movie B",
            code="MOV-B",
            start_date=date(2026, 6, 1),
            total_budget=Decimal("500000.00"),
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

    def test_zero_setup_allowed_but_nonzero_allocation_blocked_when_unconfigured(self):
        cam = add_or_create_department_budget(
            self.movie_unconfigured.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
        )
        zero_sub = add_subcategory_budget(
            self.movie_unconfigured.id,
            cam.id,
            self.org,
            subcategory_template_id=self.camera_hire_tmpl.id,
            allocated_amount=Decimal("0.00"),
        )
        self.assertEqual(zero_sub.allocated_amount, Decimal("0.00"))

        with self.assertRaises(DRFValidationError) as ctx:
            add_subcategory_budget(
                self.movie_unconfigured.id,
                cam.id,
                self.org,
                name="Drone Rental",
                allocated_amount=Decimal("1000.00"),
            )
        self.assertEqual(ctx.exception.get_codes()["allocated_amount"], ["NOT_CONFIGURED"])
        self.assertIn(NOT_CONFIGURED_MESSAGE, str(ctx.exception.detail))

    def test_allocations_cannot_exceed_production_budget_across_departments(self):
        cam = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
        )
        food = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            department_template_id=self.food_tmpl.id,
        )
        add_subcategory_budget(
            self.movie_a.id,
            cam.id,
            self.org,
            subcategory_template_id=self.camera_hire_tmpl.id,
            allocated_amount=Decimal("300000.00"),
        )
        add_subcategory_budget(
            self.movie_a.id,
            food.id,
            self.org,
            name="Catering",
            allocated_amount=Decimal("200000.00"),
        )

        overview = get_production_budget_overview(self.movie_a.id, self.org)
        self.assertEqual(overview["summary"]["total_allocated"], Decimal("500000.00"))
        self.assertEqual(overview["summary"]["unallocated"], Decimal("0.00"))

        with self.assertRaises(DRFValidationError) as ctx:
            add_subcategory_budget(
                self.movie_a.id,
                cam.id,
                self.org,
                name="Extra Lens",
                allocated_amount=Decimal("1.00"),
            )
        self.assertEqual(ctx.exception.get_codes()["allocated_amount"], ["BUDGET_EXCEEDED"])

    def test_decimal_maximum_precision_and_scale_validation(self):
        self.assertEqual(
            _to_non_negative_decimal(MAX_ALLOCATED_AMOUNT),
            Decimal("9999999999999999.99"),
        )

        for bad_val in ("10000000000000000.00", "1e25"):
            with self.assertRaises(DRFValidationError) as ctx:
                _to_non_negative_decimal(bad_val)
            self.assertEqual(
                ctx.exception.get_codes()["allocated_amount"],
                ["AMOUNT_TOO_LARGE"],
            )

        with self.assertRaises(DRFValidationError) as ctx:
            _to_non_negative_decimal("100.123")
        self.assertEqual(
            ctx.exception.get_codes()["allocated_amount"],
            ["INVALID_DECIMAL_PRECISION"],
        )

    def test_builtin_renames_blocked_everywhere_custom_renames_allowed(self):
        cam = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
        )
        hire = add_subcategory_budget(
            self.movie_a.id,
            cam.id,
            self.org,
            subcategory_template_id=self.camera_hire_tmpl.id,
            allocated_amount=Decimal("50000.00"),
        )

        with self.assertRaises(DRFValidationError) as dept_ctx:
            update_department_budget(
                self.movie_a.id,
                cam.id,
                self.org,
                name="Camera Department Renamed",
            )
        self.assertEqual(
            dept_ctx.exception.get_codes()["name"],
            ["BUILTIN_DEPARTMENT_RENAME_FORBIDDEN"],
        )

        with self.assertRaises(DRFValidationError) as sub_ctx:
            update_subcategory_budget(
                self.movie_a.id,
                cam.id,
                hire.id,
                self.org,
                name="Camera Rental Renamed",
            )
        self.assertEqual(
            sub_ctx.exception.get_codes()["name"],
            ["BUILTIN_SUBCATEGORY_RENAME_FORBIDDEN"],
        )

        with self.assertRaises(DRFValidationError) as batch_ctx:
            save_department_subcategories(
                self.movie_a.id,
                cam.id,
                self.org,
                items=[
                    {
                        "id": hire.id,
                        "name": "Tampered Camera Hire",
                        "allocated_amount": Decimal("60000.00"),
                    }
                ],
            )
        self.assertEqual(
            batch_ctx.exception.get_codes()["name"],
            ["BUILTIN_SUBCATEGORY_RENAME_FORBIDDEN"],
        )

        # Sending the exact unchanged built-in name in a batch works cleanly.
        detail = save_department_subcategories(
            self.movie_a.id,
            cam.id,
            self.org,
            items=[
                {
                    "id": hire.id,
                    "name": hire.name,
                    "allocated_amount": Decimal("60000.00"),
                }
            ],
        )
        self.assertEqual(detail["department"].total_allocated, Decimal("60000.00"))

    def test_batch_save_handles_swap_and_mixed_items_atomically(self):
        custom_dept = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            name="Drone Unit",
        )
        sub_a = add_subcategory_budget(
            self.movie_a.id,
            custom_dept.id,
            self.org,
            name="Alpha",
            allocated_amount=Decimal("10000.00"),
        )
        sub_b = add_subcategory_budget(
            self.movie_a.id,
            custom_dept.id,
            self.org,
            name="Beta",
            allocated_amount=Decimal("20000.00"),
        )

        # Simultaneous A <-> B name swap must succeed without intermediate error
        # and preserve each row's original generated code.
        save_department_subcategories(
            self.movie_a.id,
            custom_dept.id,
            self.org,
            name="Aerial Drone Unit",
            items=[
                {
                    "id": sub_a.id,
                    "name": "Beta",
                    "allocated_amount": Decimal("15000.00"),
                },
                {
                    "id": sub_b.id,
                    "name": "Alpha",
                    "allocated_amount": Decimal("25000.00"),
                },
                {
                    "name": "Battery Pack",
                    "allocated_amount": Decimal("5000.00"),
                },
            ],
        )
        sub_a.refresh_from_db()
        sub_b.refresh_from_db()
        custom_dept.refresh_from_db()
        self.assertEqual(custom_dept.name, "Aerial Drone Unit")
        self.assertEqual(custom_dept.code, "DRONE_UNIT")
        self.assertEqual(sub_a.name, "Beta")
        self.assertEqual(sub_a.code, "ALPHA")
        self.assertEqual(sub_b.name, "Alpha")
        self.assertEqual(sub_b.code, "BETA")
        self.assertEqual(custom_dept.allocated_amount, Decimal("45000.00"))

        # Mixed built-in batch on Camera: create built-in template + custom item
        # in one call, and verify over-budget rolls back ALL items cleanly.
        cam = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
        )
        cam_detail = save_department_subcategories(
            self.movie_a.id,
            cam.id,
            self.org,
            items=[
                {
                    "subcategory_template_id": self.camera_hire_tmpl.id,
                    "allocated_amount": Decimal("100000.00"),
                },
                {
                    "subcategory_template_id": self.camera_batta_tmpl.id,
                    "allocated_amount": Decimal("20000.00"),
                },
                {
                    "name": "Filter Kit",
                    "allocated_amount": Decimal("10000.00"),
                },
            ],
        )
        self.assertEqual(
            cam_detail["department"].total_allocated, Decimal("130000.00")
        )

        # Over-budget batch must leave previous 130000.00 untouched.
        with self.assertRaises(DRFValidationError):
            save_department_subcategories(
                self.movie_a.id,
                cam.id,
                self.org,
                items=[
                    {
                        "subcategory_template_id": self.camera_hire_tmpl.id,
                        "allocated_amount": Decimal("490000.00"),
                    },
                    {
                        "name": "Should Rollback",
                        "allocated_amount": Decimal("1000.00"),
                    },
                ],
            )
        self.assertFalse(
            SubcategoryBudget.objects.filter(
                department_budget=cam,
                name="Should Rollback",
            ).exists()
        )
        cam.refresh_from_db()
        self.assertEqual(cam.allocated_amount, Decimal("130000.00"))

    def test_custom_departments_are_isolated_per_production(self):
        add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            name="Underwater Unit",
        )
        overview_a = get_production_budget_overview(self.movie_a.id, self.org)
        overview_b = get_production_budget_overview(self.movie_b.id, self.org)

        names_a = {d["name"] for d in overview_a["departments"]}
        names_b = {d["name"] for d in overview_b["departments"]}
        self.assertIn("Underwater Unit", names_a)
        self.assertNotIn("Underwater Unit", names_b)
        self.assertFalse(
            DepartmentTemplate.objects.filter(
                name__iexact="Underwater Unit"
            ).exists()
        )

    def test_soft_remove_and_restore_rules(self):
        dept = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            name="Stunt Unit",
        )
        sub = add_subcategory_budget(
            self.movie_a.id,
            dept.id,
            self.org,
            name="Harness Hire",
            allocated_amount=Decimal("25000.00"),
        )

        with self.assertRaises(DRFValidationError):
            soft_remove_subcategory_budget(
                self.movie_a.id, dept.id, sub.id, self.org
            )
        with self.assertRaises(DRFValidationError):
            soft_remove_department_budget(self.movie_a.id, dept.id, self.org)

        update_subcategory_budget(
            self.movie_a.id,
            dept.id,
            sub.id,
            self.org,
            allocated_amount=Decimal("0.00"),
        )
        soft_remove_subcategory_budget(
            self.movie_a.id, dept.id, sub.id, self.org
        )
        soft_remove_department_budget(self.movie_a.id, dept.id, self.org)

        restored_dept = restore_department_budget(
            self.movie_a.id, dept.id, self.org
        )
        self.assertTrue(restored_dept.is_active)
        self.assertEqual(restored_dept.code, "STUNT_UNIT")

        restored_sub = restore_subcategory_budget(
            self.movie_a.id, dept.id, sub.id, self.org
        )
        self.assertTrue(restored_sub.is_active)
        self.assertEqual(restored_sub.code, "HARNESS_HIRE")

    def test_is_code_uniqueness_error_strict_matching_and_savepoint_retry(self):
        class FakePGError(Exception):
            def __init__(self, pgcode, constraint_name=None):
                super().__init__(constraint_name or pgcode)
                self.pgcode = pgcode
                self.diag = (
                    SimpleNamespace(constraint_name=constraint_name)
                    if constraint_name is not None
                    else None
                )

        valid_dept_code_err = IntegrityError("unique_dept_budget_code_ci")
        valid_dept_code_err.__cause__ = FakePGError(
            "23505",
            "unique_dept_budget_code_ci",
        )
        self.assertTrue(
            _is_code_uniqueness_error(
                valid_dept_code_err,
                "unique_dept_budget_code_ci",
            )
        )

        other_unique_err = IntegrityError("unique_active_dept_budget_name")
        other_unique_err.__cause__ = FakePGError(
            "23505",
            "unique_active_dept_budget_name",
        )
        self.assertFalse(
            _is_code_uniqueness_error(
                other_unique_err,
                "unique_dept_budget_code_ci",
            )
        )

        no_diag_err = IntegrityError("unique_dept_budget_code_ci")
        no_diag_err.__cause__ = FakePGError("23505", None)
        self.assertFalse(
            _is_code_uniqueness_error(
                no_diag_err,
                "unique_dept_budget_code_ci",
            )
        )

        check_err = IntegrityError("unique_dept_budget_code_ci")
        check_err.__cause__ = FakePGError(
            "23514",
            "unique_dept_budget_code_ci",
        )
        self.assertFalse(
            _is_code_uniqueness_error(
                check_err,
                "unique_dept_budget_code_ci",
            )
        )

        attempts = {"count": 0}

        def flaky_insert():
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise valid_dept_code_err
            return "created-ok"

        result = _save_with_code_retry(
            flaky_insert,
            constraint_name="unique_dept_budget_code_ci",
        )
        self.assertEqual(result, "created-ok")
        self.assertEqual(attempts["count"], 2)

        with self.assertRaises(ValueError):
            _save_with_code_retry(
                lambda: None,
                constraint_name="unique_active_dept_budget_name",
            )

    def test_validate_production_total_budget_update_guard(self):
        cam = add_or_create_department_budget(
            self.movie_a.id,
            self.org,
            department_template_id=self.camera_tmpl.id,
        )
        sub = add_subcategory_budget(
            self.movie_a.id,
            cam.id,
            self.org,
            subcategory_template_id=self.camera_hire_tmpl.id,
            allocated_amount=Decimal("200000.00"),
        )

        # Equal to allocated passes.
        validate_production_total_budget_update(
            self.movie_a, Decimal("200000.00")
        )

        # Lower than allocated or None rejected.
        with self.assertRaises(DRFValidationError):
            validate_production_total_budget_update(
                self.movie_a, Decimal("199999.99")
            )
        with self.assertRaises(DRFValidationError):
            validate_production_total_budget_update(self.movie_a, None)

        # Once zeroed out, clearing total_budget to None succeeds.
        update_subcategory_budget(
            self.movie_a.id,
            cam.id,
            sub.id,
            self.org,
            allocated_amount=Decimal("0.00"),
        )
        validate_production_total_budget_update(self.movie_a, None)