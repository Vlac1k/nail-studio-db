from django.db import models


class WorkInterval(models.Model):
    id = models.BigIntegerField(primary_key=True)
    master = models.ForeignKey(
        "catalog.Master", db_column="master_id", on_delete=models.DO_NOTHING
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = '"studio"."work_interval"'
