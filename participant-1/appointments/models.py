from django.db import models


class Appointment(models.Model):
    id = models.BigIntegerField(primary_key=True)
    client = models.ForeignKey(
        "catalog.Client", db_column="client_id", on_delete=models.DO_NOTHING
    )
    master = models.ForeignKey(
        "catalog.Master", db_column="master_id", on_delete=models.DO_NOTHING
    )
    service = models.ForeignKey(
        "catalog.Service", db_column="service_id", on_delete=models.DO_NOTHING
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    agreed_price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_min = models.IntegerField()
    status = models.TextField()
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = '"studio"."appointment"'


class AppointmentEvent(models.Model):
    id = models.BigIntegerField(primary_key=True)
    appointment = models.ForeignKey(
        Appointment, db_column="appointment_id", on_delete=models.DO_NOTHING
    )
    actor = models.ForeignKey(
        "accounts.Account", db_column="actor_id", null=True, on_delete=models.DO_NOTHING
    )
    event_type = models.TextField()
    occurred_at = models.DateTimeField()
    reason = models.TextField(null=True)
    old_data = models.JSONField(null=True)
    new_data = models.JSONField()

    class Meta:
        managed = False
        db_table = '"studio"."appointment_event"'


class Review(models.Model):
    id = models.BigIntegerField(primary_key=True)
    appointment = models.OneToOneField(
        Appointment, db_column="appointment_id", on_delete=models.DO_NOTHING
    )
    rating = models.SmallIntegerField()
    comment = models.TextField(null=True)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = '"studio"."review"'
