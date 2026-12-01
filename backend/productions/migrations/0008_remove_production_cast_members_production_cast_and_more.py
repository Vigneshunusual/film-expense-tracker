
from django.db import migrations, models


def copy_existing_cast_and_crew(apps, schema_editor):
    Production = apps.get_model("productions", "Production")
    ProductionPerson = apps.get_model("productions", "ProductionPerson")

    database = schema_editor.connection.alias

    for production in Production.objects.using(database).all().iterator():
        cast_names = []
        crew_names = []

        # Preserve names from the old cast_members field.
        legacy_cast = getattr(production, "cast_members", "") or ""

        for name in legacy_cast.replace("\n", ",").split(","):
            name = name.strip()
            if name and name.casefold() not in {
                item.casefold() for item in cast_names
            }:
                cast_names.append(name)

        # Preserve names from ProductionPerson.
        people = ProductionPerson.objects.using(database).filter(
            production_id=production.pk
        ).order_by("category", "role", "name")

        for person in people:
            name = (person.name or "").strip()

            if not name:
                continue

            target = cast_names if person.category == "CAST" else crew_names

            if name.casefold() not in {
                item.casefold() for item in target
            }:
                target.append(name)

        production.cast = ", ".join(cast_names)
        production.crew = ", ".join(crew_names)

        production.save(
            using=database,
            update_fields=["cast", "crew"]
        )


class Migration(migrations.Migration):

    dependencies = [
        ("productions", "0007_alter_production_total_budget"),
    ]

    operations = [
        migrations.AddField(
            model_name="production",
            name="cast",
            field=models.TextField(
                blank=True,
                help_text="Cast names separated by commas."
            ),
        ),
        migrations.AddField(
            model_name="production",
            name="crew",
            field=models.TextField(
                blank=True,
                help_text="Crew names separated by commas."
            ),
        ),
        migrations.RunPython(
            copy_existing_cast_and_crew,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.RemoveField(
            model_name="production",
            name="cast_members",
        ),
        migrations.DeleteModel(
            name="ProductionPerson",
        ),
    ]
