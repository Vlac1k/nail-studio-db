from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [("studio_db", "0007_participant2_views")]
    operations = [
        migrations.RunSQL(
            read_sql("0008_triggers_audit.sql"),
            reverse_sql=read_sql("0008_triggers_audit_rollback.sql"),
        )
    ]
