from rest_framework import serializers
from appointments.models import Appointment, Review
from catalog.models import Client, Master, Service
from drf_spectacular.utils import extend_schema_field


class AppointmentSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.full_name", read_only=True)
    master_name = serializers.CharField(source="master.full_name", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "client",
            "client_name",
            "master",
            "master_name",
            "service",
            "service_name",
            "starts_at",
            "ends_at",
            "agreed_price",
            "duration_min",
            "status",
            "created_at",
        ]
        read_only_fields = fields


class NewAppointmentClientSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=300, trim_whitespace=True)
    phone = serializers.RegexField(
        r"^\+[1-9][0-9]{7,14}$",
        error_messages={"invalid": "Телефон в формате +79991234567."},
    )


class CreateAppointmentSerializer(serializers.Serializer):
    client = serializers.PrimaryKeyRelatedField(
        queryset=Client.objects.all(), required=False
    )
    new_client = NewAppointmentClientSerializer(required=False)
    master = serializers.PrimaryKeyRelatedField(
        queryset=Master.objects.filter(is_active=True)
    )
    service = serializers.PrimaryKeyRelatedField(
        queryset=Service.objects.filter(is_active=True)
    )
    starts_at = serializers.DateTimeField()

    def validate(self, attrs):
        has_existing = attrs.get("client") is not None
        has_new = attrs.get("new_client") is not None
        if has_existing == has_new:
            raise serializers.ValidationError(
                "Укажите ровно одно поле: client или new_client."
            )
        return attrs


class RescheduleAppointmentSerializer(serializers.Serializer):
    master = serializers.PrimaryKeyRelatedField(
        queryset=Master.objects.filter(is_active=True)
    )
    starts_at = serializers.DateTimeField()


class CancelAppointmentSerializer(serializers.Serializer):
    reason = serializers.CharField(
        min_length=1,
        max_length=1000,
        trim_whitespace=True,
    )


class FreeSlotsQuerySerializer(serializers.Serializer):
    master = serializers.PrimaryKeyRelatedField(
        queryset=Master.objects.filter(is_active=True)
    )
    service = serializers.PrimaryKeyRelatedField(
        queryset=Service.objects.filter(is_active=True)
    )
    date = serializers.DateField()


class FreeSlotSerializer(serializers.Serializer):
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()


class FreeSlotsResponseSerializer(serializers.Serializer):
    results = FreeSlotSerializer(many=True)


class ClientHistorySerializer(AppointmentSerializer):
    review_rating = serializers.SerializerMethodField()
    review_comment = serializers.SerializerMethodField()

    class Meta(AppointmentSerializer.Meta):
        fields = AppointmentSerializer.Meta.fields + ["review_rating", "review_comment"]

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_review_rating(self, obj):
        try:
            return obj.review.rating
        except Review.DoesNotExist:
            return None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_review_comment(self, obj):
        try:
            return obj.review.comment
        except Review.DoesNotExist:
            return None
