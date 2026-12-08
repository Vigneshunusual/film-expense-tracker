from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0002_seed_department_library"),
    ]

    operations = [
        migrations.AddField(
            model_name="departmentbudget",
            name="allocated_amount",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
            ),
        ),
        migrations.AddConstraint(
            model_name="departmentbudget",
            constraint=models.CheckConstraint(
                condition=models.Q(("allocated_amount__gte", 0)),
                name="dept_budget_allocated_non_negative",
            ),
        ),
    ]