from django.db import migrations
from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [("studio_db", "0009_participant2_reports")]
    operations = [
        migrations.RunSQL(
            read_sql("0010_refresh_concurrently.sql"),
            reverse_sql=read_sql("0010_refresh_concurrently_rollback.sql"),
        )
    ]
