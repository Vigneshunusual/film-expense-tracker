from django.db import migrations, models
from django.db.models.functions import Lower, Trim


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0006_departmentbudget_description"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="unique_active_dept_budget_name",
        ),
        migrations.AddConstraint(
            model_name="departmentbudget",
            constraint=models.UniqueConstraint(
                models.F("production"),
                Lower(Trim("name")),
                name="unique_dept_budget_name_ci",
            ),
        ),
    ]