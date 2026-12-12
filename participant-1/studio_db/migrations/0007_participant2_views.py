from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [("studio_db", "0006_appointments_api")]
    operations = [
        migrations.RunSQL(
            read_sql("0007_views.sql"),
            reverse_sql=read_sql("0007_views_rollback.sql"),
        )
    ]
