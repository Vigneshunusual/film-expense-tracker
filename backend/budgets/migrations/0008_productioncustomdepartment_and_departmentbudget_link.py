from collections import defaultdict

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models
from django.db.models import Count


def forward_migrate_custom_departments(apps, schema_editor):
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    DepartmentTemplate = apps.get_model("budgets", "DepartmentTemplate")
    ProductionCustomDepartment = apps.get_model(
        "budgets", "ProductionCustomDepartment"
    )

    duplicate_templates = list(
        DepartmentBudget.objects.filter(department_template__isnull=False)
        .values("production_id", "department_template_id")
        .annotate(row_count=Count("id"))
        .filter(row_count__gt=1)
    )
    if duplicate_templates:
        raise RuntimeError(
            "Cannot apply budgets/0008: duplicate DepartmentBudget rows exist "
            f"for the same (production, department_template): {duplicate_templates}"
        )

    custom_budgets = list(
        DepartmentBudget.objects.filter(
            department_template__isnull=True
        ).order_by("id")
    )

    active_templates_by_name = {
        (tmpl.name or "").strip().lower(): tmpl
        for tmpl in DepartmentTemplate.objects.filter(is_active=True).order_by(
            "id"
        )
    }

    empty_name_rows = []
    names_by_prod = defaultdict(list)
    codes_by_prod = defaultdict(list)
    template_collisions = []

    for row in custom_budgets:
        raw_code = row.code if row.code is not None else ""
        norm_name = (row.name or "").strip().lower()
        norm_code = raw_code.lower()

        if not norm_name:
            empty_name_rows.append(
                f"production_id={row.production_id}, department_budget_id={row.pk}"
            )
        else:
            names_by_prod[(row.production_id, norm_name)].append(
                (row.pk, row.name)
            )
            colliding_tmpl = active_templates_by_name.get(norm_name)
            if colliding_tmpl is not None:
                template_collisions.append(
                    f"department_budget_id={row.pk} "
                    f"(production_id={row.production_id}, name={row.name!r}) "
                    f"collides with DepartmentTemplate #{colliding_tmpl.pk} "
                    f"(name={colliding_tmpl.name!r})"
                )

        codes_by_prod[(row.production_id, norm_code)].append(
            (row.pk, raw_code)
        )

    errors = []
    if empty_name_rows:
        errors.append(
            "empty custom department names: " + "; ".join(empty_name_rows)
        )
    dup_names = [
        f"production_id={prod_id}, name={norm_name!r}, "
        f"department_budget_ids={[pk for pk, _ in entries]}"
        for (prod_id, norm_name), entries in sorted(names_by_prod.items())
        if len(entries) > 1
    ]
    if dup_names:
        errors.append("duplicate custom department names: " + "; ".join(dup_names))

    dup_codes = [
        f"production_id={prod_id}, code={norm_code!r}, "
        f"department_budget_ids={[pk for pk, _ in entries]}"
        for (prod_id, norm_code), entries in sorted(codes_by_prod.items())
        if len(entries) > 1
    ]
    if dup_codes:
        errors.append(
            "duplicate custom department codes (including blank codes): "
            + "; ".join(dup_codes)
        )

    if template_collisions:
        errors.append(
            "active DepartmentTemplate name collisions: "
            + "; ".join(template_collisions)
        )

    if errors:
        raise RuntimeError(
            "Cannot apply budgets/0008 cleanly: " + " | ".join(errors)
        )

    for row in custom_budgets:
        raw_code = row.code if row.code is not None else ""
        custom = ProductionCustomDepartment.objects.create(
            production_id=row.production_id,
            name=(row.name or "").strip(),
            code=raw_code,
            description=(row.description or "").strip(),
            is_active=row.is_active,
            sort_order=row.sort_order,
        )
        ProductionCustomDepartment.objects.filter(pk=custom.pk).update(
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        DepartmentBudget.objects.filter(pk=row.pk).update(
            custom_department_id=custom.pk
        )


def reverse_migrate_custom_departments(apps, schema_editor):
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    ProductionCustomDepartment = apps.get_model(
        "budgets", "ProductionCustomDepartment"
    )

    allocated_custom_ids = set(
        DepartmentBudget.objects.filter(
            custom_department__isnull=False
        ).values_list("custom_department_id", flat=True)
    )
    unallocated_custom_ids = list(
        ProductionCustomDepartment.objects.exclude(
            id__in=allocated_custom_ids
        ).values_list("id", flat=True)
    )
    if unallocated_custom_ids:
        raise RuntimeError(
            "Cannot reverse budgets/0008 safely: unallocated "
            f"ProductionCustomDepartment records exist without a DepartmentBudget "
            f"(ids={unallocated_custom_ids}) and cannot be represented in the "
            "previous architecture."
        )

    linked_rows = list(
        DepartmentBudget.objects.filter(
            custom_department__isnull=False
        )
        .select_related("custom_department")
        .order_by("id")
    )
    divergent_status_details = [
        {
            "production_id": row.production_id,
            "custom_department_id": row.custom_department_id,
            "department_budget_id": row.id,
            "custom_is_active": row.custom_department.is_active,
            "budget_is_active": row.is_active,
        }
        for row in linked_rows
        if row.custom_department.is_active != row.is_active
    ]
    if divergent_status_details:
        raise RuntimeError(
            "Cannot reverse budgets/0008 safely: linked "
            "ProductionCustomDepartment and DepartmentBudget records have "
            "divergent is_active statuses that cannot be represented in a "
            f"single DepartmentBudget.is_active field ({divergent_status_details})."
        )

    for row in linked_rows:
        custom = row.custom_department
        DepartmentBudget.objects.filter(pk=row.pk).update(
            name=(custom.name or "").strip(),
            code=custom.code if custom.code is not None else "",
            custom_department_id=None,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0007_unique_dept_budget_name_ci"),
        (
            "productions",
            "0009_production_production_total_budget_non_negative",
        ),
    ]

    operations = [
        migrations.CreateModel(
            name="ProductionCustomDepartment",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=150)),
                ("code", models.CharField(blank=True, max_length=100)),
                ("description", models.TextField(blank=True, default="")),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "production",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="custom_departments",
                        to="productions.production",
                    ),
                ),
            ],
            options={
                "ordering": ["sort_order", "name"],
            },
        ),
        migrations.AddIndex(
            model_name="productioncustomdepartment",
            index=models.Index(
                fields=["production", "is_active", "sort_order", "name"],
                name="prod_cust_dept_list_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.UniqueConstraint(
                models.F("production"),
                django.db.models.functions.text.Lower(
                    django.db.models.functions.text.Trim("name")
                ),
                name="unique_prod_custom_dept_name_ci",
            ),
        ),
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.UniqueConstraint(
                models.F("production"),
                django.db.models.functions.text.Lower("code"),
                name="unique_prod_custom_dept_code_ci",
            ),
        ),
        migrations.AddField(
            model_name="departmentbudget",
            name="custom_department",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="department_budgets",
                to="budgets.productioncustomdepartment",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="unique_active_dept_budget_template",
        ),
        migrations.RunPython(
            forward_migrate_custom_departments,
            reverse_migrate_custom_departments,
        ),
        migrations.AddConstraint(
            model_name="departmentbudget",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        department_template__isnull=False,
                        custom_department__isnull=True,
                    )
                    | models.Q(
                        department_template__isnull=True,
                        custom_department__isnull=False,
                    )
                ),
                name="dept_budget_single_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="departmentbudget",
            constraint=models.UniqueConstraint(
                fields=["production", "department_template"],
                condition=models.Q(department_template__isnull=False),
                name="unique_dept_budget_template_per_prod",
            ),
        ),
        migrations.AddConstraint(
            model_name="departmentbudget",
            constraint=models.UniqueConstraint(
                fields=["production", "custom_department"],
                condition=models.Q(custom_department__isnull=False),
                name="unique_dept_budget_custom_per_prod",
            ),
        ),
    ]
