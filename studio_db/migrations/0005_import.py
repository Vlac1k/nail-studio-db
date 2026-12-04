from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [('studio_db', '0004_indexes')]
    operations = [migrations.RunSQL(read_sql("0005.sql"))]
