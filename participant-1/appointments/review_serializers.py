from django.utils import timezone
from rest_framework import serializers

from appointments.models import Review
from appointments.models import Appointment


class ReviewReadSerializer(serializers.ModelSerializer):
    master_id = serializers.IntegerField(source="appointment.master_id", read_only=True)
    client_name = serializers.CharField(
        source="appointment.client.full_name", read_only=True
    )
    service_name = serializers.CharField(
        source="appointment.service.name", read_only=True
    )

    class Meta:
        model = Review
        fields = [
            "id",
            "appointment",
            "master_id",
            "client_name",
            "service_name",
            "rating",
            "comment",
            "created_at",
        ]
        read_only_fields = fields


class ReviewCreateSerializer(serializers.ModelSerializer):
    appointment = serializers.PrimaryKeyRelatedField(
        queryset=Appointment.objects.filter(status="completed")
    )
    rating = serializers.IntegerField(min_value=1, max_value=5)

    class Meta:
        model = Review
        fields = ["appointment", "rating", "comment"]
        extra_kwargs = {"comment": {"required": False, "allow_null": True}}

    def create(self, validated_data):
        return Review.objects.create(created_at=timezone.now(), **validated_data)


class ReviewUpdateSerializer(serializers.ModelSerializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        extra_kwargs = {"comment": {"required": False, "allow_null": True}}
