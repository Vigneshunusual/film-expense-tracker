from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("schedules", "0005_alter_shootingday_status"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP TABLE IF EXISTS schedules_custom_dept_mig_backup;",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
