from django.db import models


class Client(models.Model):
    id = models.BigAutoField(primary_key=True)
    full_name = models.TextField()
    phone = models.TextField()

    class Meta:
        managed = False
        db_table = '"studio"."client"'


class Master(models.Model):
    id = models.BigAutoField(primary_key=True)
    full_name = models.TextField()
    is_active = models.BooleanField()

    class Meta:
        managed = False
        db_table = '"studio"."master"'


class Service(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.TextField()
    duration_min = models.IntegerField()
    is_active = models.BooleanField()

    class Meta:
        managed = False
        db_table = '"studio"."service"'


class ServicePrice(models.Model):
    id = models.BigIntegerField(primary_key=True)
    service = models.ForeignKey(
        Service, db_column="service_id", on_delete=models.DO_NOTHING
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = '"studio"."service_price"'


class MasterService(models.Model):
    master = models.ForeignKey(
        Master, db_column="master_id", on_delete=models.DO_NOTHING
    )
    service = models.ForeignKey(
        Service, db_column="service_id", on_delete=models.DO_NOTHING
    )
    pk = models.CompositePrimaryKey("master", "service")

    class Meta:
        managed = False
        db_table = '"studio"."master_service"'


class Material(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.TextField()
    unit = models.TextField()
    is_active = models.BooleanField()

    class Meta:
        managed = False
        db_table = '"studio"."material"'


class ServiceMaterial(models.Model):
    service = models.ForeignKey(
        Service, db_column="service_id", on_delete=models.DO_NOTHING
    )
    material = models.ForeignKey(
        Material, db_column="material_id", on_delete=models.DO_NOTHING
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    pk = models.CompositePrimaryKey("service", "material")

    class Meta:
        managed = False
        db_table = '"studio"."service_material"'
