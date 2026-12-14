from django.db import models


class Account(models.Model):
    id = models.BigIntegerField(primary_key=True)
    username = models.TextField(unique=True)
    password_hash = models.TextField()
    role = models.TextField()
    master = models.OneToOneField(
        "catalog.Master",
        db_column="master_id",
        null=True,
        on_delete=models.DO_NOTHING,
        related_name="account",
    )
    is_active = models.BooleanField()

    class Meta:
        managed = False
        db_table = '"studio"."account"'
