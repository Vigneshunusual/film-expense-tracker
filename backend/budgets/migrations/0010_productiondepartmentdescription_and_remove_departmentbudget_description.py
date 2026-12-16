from django.db import migrations, models
import django.db.models.deletion


def forward_migrate_descriptions(apps, schema_editor):
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    ProductionCustomDepartment = apps.get_model(
        "budgets", "ProductionCustomDepartment"
    )
    ProductionDepartmentDescription = apps.get_model(
        "budgets", "ProductionDepartmentDescription"
    )

    for row in (
        DepartmentBudget.objects.select_related(
            "department_template", "custom_department"
        )
        .order_by("id")
    ):
        cleaned = (row.description or "").strip()
        if not cleaned:
            continue

        if row.department_template_id is not None:
            ProductionDepartmentDescription.objects.update_or_create(
                production_id=row.production_id,
                department_template_id=row.department_template_id,
                defaults={"description": cleaned},
            )
        elif row.custom_department_id is not None and row.custom_department:
            existing_custom_desc = (row.custom_department.description or "").strip()
            if not existing_custom_desc:
                ProductionCustomDepartment.objects.filter(
                    pk=row.custom_department_id
                ).update(description=cleaned)


def reverse_migrate_descriptions(apps, schema_editor):
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    ProductionDepartmentDescription = apps.get_model(
        "budgets", "ProductionDepartmentDescription"
    )

    unallocated_override_ids = []
    for override in ProductionDepartmentDescription.objects.order_by("id"):
        cleaned = (override.description or "").strip()
        budget_row = DepartmentBudget.objects.filter(
            production_id=override.production_id,
            department_template_id=override.department_template_id,
        ).first()
        if budget_row is None:
            if cleaned:
                unallocated_override_ids.append(
                    {
                        "id": override.id,
                        "production_id": override.production_id,
                        "department_template_id": override.department_template_id,
                    }
                )
            continue
        DepartmentBudget.objects.filter(pk=budget_row.pk).update(
            description=cleaned
        )

    if unallocated_override_ids:
        raise RuntimeError(
            "Cannot reverse budgets/0010 safely: non-empty "
            "ProductionDepartmentDescription overrides exist without a linked "
            f"DepartmentBudget ({unallocated_override_ids})."
        )

    for budget_row in (
        DepartmentBudget.objects.filter(custom_department__isnull=False)
        .select_related("custom_department")
        .order_by("id")
    ):
        custom_desc = (budget_row.custom_department.description or "").strip()
        if custom_desc:
            DepartmentBudget.objects.filter(pk=budget_row.pk).update(
                description=custom_desc
            )


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0009_departmentbudget_custom_same_production_fk"),
        (
            "productions",
            "0009_production_production_total_budget_non_negative",
        ),
    ]

    operations = [
        migrations.CreateModel(
            name="ProductionDepartmentDescription",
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
                ("description", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "department_template",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="production_descriptions",
                        to="budgets.departmenttemplate",
                    ),
                ),
                (
                    "production",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="builtin_department_descriptions",
                        to="productions.production",
                    ),
                ),
            ],
            options={
                "ordering": ["production", "department_template_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="productiondepartmentdescription",
            constraint=models.UniqueConstraint(
                fields=("production", "department_template"),
                name="unique_prod_builtin_dept_desc",
            ),
        ),
        migrations.RunPython(
            forward_migrate_descriptions,
            reverse_migrate_descriptions,
        ),
        migrations.RemoveField(
            model_name="departmentbudget",
            name="description",
        ),
    ]
