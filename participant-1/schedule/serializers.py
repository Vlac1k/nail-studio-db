from rest_framework import serializers

from schedule.models import WorkInterval


class WorkIntervalSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkInterval
        fields = ["id", "master", "starts_at", "ends_at"]

    def validate(self, attrs):
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and starts >= ends:
            raise serializers.ValidationError("Начало должно быть раньше окончания.")
        return attrs
