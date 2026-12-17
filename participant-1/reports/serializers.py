from rest_framework import serializers


class WeeklyMasterLoadQuerySerializer(serializers.Serializer):
    week_from = serializers.DateField(required=False)
    week_to = serializers.DateField(required=False)

    def validate(self, attrs):
        week_from = attrs.get("week_from")
        week_to = attrs.get("week_to")

        if week_from and week_to and week_from >= week_to:
            raise serializers.ValidationError("week_to должна быть позже week_from.")

        return attrs


class WeeklyMasterLoadSerializer(serializers.Serializer):
    master_id = serializers.IntegerField()
    master_name = serializers.CharField()
    week_start = serializers.DateField()
    load_count = serializers.IntegerField()
    load_minutes = serializers.IntegerField()
    prev_load = serializers.IntegerField(allow_null=True)
    delta = serializers.IntegerField(allow_null=True)
    is_drop = serializers.BooleanField()


class MaterialForecastQuerySerializer(serializers.Serializer):
    lookback_days = serializers.IntegerField(
        required=False, default=30, min_value=1, max_value=3650
    )
    horizon_days = serializers.DecimalField(
        required=False,
        default=14,
        max_digits=8,
        decimal_places=2,
        min_value=0,
    )


class MaterialForecastSerializer(serializers.Serializer):
    material_id = serializers.IntegerField()
    material_name = serializers.CharField()
    stock = serializers.DecimalField(max_digits=20, decimal_places=6)
    avg_daily = serializers.DecimalField(max_digits=20, decimal_places=6)
    days_left = serializers.DecimalField(max_digits=20, decimal_places=6)


class RefreshServiceStatsResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
