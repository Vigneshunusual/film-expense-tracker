from django.db import migrations, models
from django.db.models import F


def validate_same_production_custom_links(apps, schema_editor):
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    mismatched = list(
        DepartmentBudget.objects.filter(custom_department__isnull=False)
        .exclude(production_id=F("custom_department__production_id"))
        .values_list(
            "id",
            "production_id",
            "custom_department_id",
            "custom_department__production_id",
        )
    )
    if mismatched:
        raise RuntimeError(
            "Cannot apply budgets/0009: DepartmentBudget rows reference a "
            "ProductionCustomDepartment from another production: "
            f"{mismatched}"
        )


def add_same_production_fk(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        """
        ALTER TABLE budgets_departmentbudget
        ADD CONSTRAINT dept_budget_custom_same_prod_fk
        FOREIGN KEY (production_id, custom_department_id)
        REFERENCES budgets_productioncustomdepartment (production_id, id)
        NOT DEFERRABLE;
        """
    )


def drop_same_production_fk(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        """
        ALTER TABLE budgets_departmentbudget
        DROP CONSTRAINT IF EXISTS dept_budget_custom_same_prod_fk;
        """
    )


class Migration(migrations.Migration):

    dependencies = [
        (
            "budgets",
            "0008_productioncustomdepartment_and_departmentbudget_link",
        ),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.UniqueConstraint(
                fields=["production", "id"],
                name="unique_prod_custom_dept_id_prod",
            ),
        ),
        migrations.RunPython(
            validate_same_production_custom_links,
            migrations.RunPython.noop,
        ),
        migrations.RunPython(
            add_same_production_fk,
            drop_same_production_fk,
        ),
    ]
