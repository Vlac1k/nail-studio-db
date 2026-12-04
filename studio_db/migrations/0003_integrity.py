from django.db import migrations

from ._sql import read_sql


class Migration(migrations.Migration):
    dependencies = [('studio_db', '0002_price_history')]
    operations = [migrations.RunSQL(read_sql("0003.sql"))]
