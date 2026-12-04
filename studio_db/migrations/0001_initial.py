from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = []
    operations = [migrations.RunSQL(read_sql("0001.sql"))]
