from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [('studio_db', '0003_integrity')]
    operations = [migrations.RunSQL(read_sql("0004.sql"))]
