from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0004_backfill_department_allocations"),
    ]

    operations = [
        migrations.DeleteModel(
            name="SubcategoryBudget",
        ),
        migrations.DeleteModel(
            name="DepartmentSubcategoryTemplate",
        ),
    ]