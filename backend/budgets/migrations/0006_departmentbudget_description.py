from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0005_remove_subcategory_models"),
    ]

    operations = [
        migrations.AddField(
            model_name="departmentbudget",
            name="description",
            field=models.TextField(blank=True, default=""),
        ),
    ]