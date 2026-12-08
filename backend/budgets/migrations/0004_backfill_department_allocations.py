from decimal import Decimal

from django.db import migrations
from django.db.models import Sum


def backfill_department_allocations(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    SubcategoryBudget = apps.get_model("budgets", "SubcategoryBudget")

    for dept in DepartmentBudget.objects.using(db_alias).all().iterator():
        total = SubcategoryBudget.objects.using(db_alias).filter(
            department_budget_id=dept.pk,
            is_active=True,
        ).aggregate(
            total=Sum("allocated_amount", default=Decimal("0.00"))
        )[
            "total"
        ]
        if total is None:
            total = Decimal("0.00")

        if dept.allocated_amount != total:
            DepartmentBudget.objects.using(db_alias).filter(pk=dept.pk).update(
                allocated_amount=total
            )


def reverse_backfill_department_allocations(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")
    DepartmentBudget.objects.using(db_alias).update(
        allocated_amount=Decimal("0.00")
    )


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0003_departmentbudget_allocated_amount_and_more"),
    ]

    operations = [
        migrations.RunPython(
            backfill_department_allocations,
            reverse_backfill_department_allocations,
        ),
    ]