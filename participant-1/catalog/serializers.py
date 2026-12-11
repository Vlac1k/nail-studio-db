from django.db import connection
from rest_framework import serializers

from catalog.models import (
    Client,
    Master,
    MasterService,
    Material,
    Service,
    ServicePrice,
)


class ClientSerializer(serializers.ModelSerializer):
    phone = serializers.RegexField(
        r"^\+[1-9][0-9]{7,14}$",
        error_messages={"invalid": "Телефон в формате +79991234567."},
    )

    class Meta:
        model = Client
        fields = ["id", "full_name", "phone"]


class MasterSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)

    class Meta:
        model = Master
        fields = ["id", "full_name", "is_active"]


class ServiceSerializer(serializers.ModelSerializer):
    duration_min = serializers.IntegerField(min_value=1, max_value=480)
    is_active = serializers.BooleanField(default=True)

    class Meta:
        model = Service
        fields = ["id", "name", "duration_min", "is_active"]


class MaterialSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)

    class Meta:
        model = Material
        fields = ["id", "name", "unit", "is_active"]


class ServicePriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServicePrice
        fields = ["id", "service", "price", "valid_from", "valid_to"]
        read_only_fields = fields


class SetPriceSerializer(serializers.Serializer):
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all())
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    valid_from = serializers.DateTimeField(
        help_text="С какого момента действует новая цена (ISO 8601)."
    )


class MasterServiceSerializer(serializers.Serializer):
    master = serializers.PrimaryKeyRelatedField(queryset=Master.objects.all())
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all())

    def create(self, validated_data):
        master_id = validated_data["master"].id
        service_id = validated_data["service"].id
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO studio.master_service (master_id, service_id) VALUES (%s, %s)",
                [master_id, service_id],
            )
        return MasterService(master_id=master_id, service_id=service_id)

    def to_representation(self, instance):
        return {"master": instance.master_id, "service": instance.service_id}
