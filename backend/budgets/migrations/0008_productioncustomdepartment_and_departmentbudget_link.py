import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models
from django.db.models import Count


def forward_migrate_custom_departments(apps, schema_editor):
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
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

    seen_names = set()
    seen_codes = set()
    for row in custom_budgets:
        norm_name = (row.name or "").strip().lower()
        norm_code = (row.code or "").strip().lower()
        if not norm_name:
            raise RuntimeError(
                f"Cannot apply budgets/0008: DepartmentBudget #{row.pk} has empty name."
            )
        if (row.production_id, norm_name) in seen_names:
            raise RuntimeError(
                f"Cannot apply budgets/0008: duplicate custom department name "
                f"'{row.name}' in production #{row.production_id}."
            )
        if norm_code and (row.production_id, norm_code) in seen_codes:
            raise RuntimeError(
                f"Cannot apply budgets/0008: duplicate custom department code "
                f"'{row.code}' in production #{row.production_id}."
            )
        seen_names.add((row.production_id, norm_name))
        if norm_code:
            seen_codes.add((row.production_id, norm_code))

    for row in custom_budgets:
        custom = ProductionCustomDepartment.objects.create(
            production_id=row.production_id,
            name=(row.name or "").strip(),
            code=(row.code or "").strip().upper(),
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

    for row in DepartmentBudget.objects.filter(
        custom_department__isnull=False
    ).select_related("custom_department"):
        custom = row.custom_department
        DepartmentBudget.objects.filter(pk=row.pk).update(
            name=(custom.name or "").strip(),
            code=(custom.code or "").strip().upper(),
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
