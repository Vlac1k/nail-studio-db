from django.db import migrations
from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [("studio_db", "0005_import")]
    operations = [migrations.RunSQL(read_sql("0006_appointment_api.sql"))]
