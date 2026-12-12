from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [("studio_db", "0008_participant2_audit")]
    operations = [
        migrations.RunSQL(
            read_sql("0009_reports.sql"),
            reverse_sql=read_sql("0009_reports_rollback.sql"),
        )
    ]
