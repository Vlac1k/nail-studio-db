from django.db import models


class StockBalance(models.Model):
    material = models.OneToOneField(
        "catalog.Material",
        db_column="material_id",
        primary_key=True,
        on_delete=models.DO_NOTHING,
        related_name="stock_balance",
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=3)

    class Meta:
        managed = False
        db_table = '"studio"."stock_balance"'


class StockOperation(models.Model):
    id = models.BigAutoField(primary_key=True)
    operation_type = models.TextField()
    appointment = models.OneToOneField(
        "appointments.Appointment",
        db_column="appointment_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    actor = models.ForeignKey(
        "accounts.Account",
        db_column="actor_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    occurred_at = models.DateTimeField()
    note = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = '"studio"."stock_operation"'


class StockEntry(models.Model):
    id = models.BigAutoField(primary_key=True)
    operation = models.ForeignKey(
        StockOperation,
        db_column="operation_id",
        on_delete=models.DO_NOTHING,
        related_name="entries",
    )
    material = models.ForeignKey(
        "catalog.Material",
        db_column="material_id",
        on_delete=models.DO_NOTHING,
    )
    quantity_delta = models.DecimalField(max_digits=12, decimal_places=3)

    class Meta:
        managed = False
        db_table = '"studio"."stock_entry"'
