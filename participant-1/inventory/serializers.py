from rest_framework import serializers
from catalog.models import Material
from inventory.models import StockBalance, StockEntry, StockOperation


class StockBalanceSerializer(serializers.ModelSerializer):
    material_name = serializers.CharField(source="material.name", read_only=True)
    unit = serializers.CharField(source="material.unit", read_only=True)

    class Meta:
        model = StockBalance
        fields = ["material", "material_name", "unit", "quantity"]
        read_only_fields = fields


class StockEntrySerializer(serializers.ModelSerializer):
    material_name = serializers.CharField(source="material.name", read_only=True)

    class Meta:
        model = StockEntry
        fields = ["id", "material", "material_name", "quantity_delta"]
        read_only_fields = fields


class StockOperationSerializer(serializers.ModelSerializer):
    entries = StockEntrySerializer(many=True, read_only=True)

    class Meta:
        model = StockOperation
        fields = [
            "id",
            "operation_type",
            "appointment",
            "actor",
            "occurred_at",
            "note",
            "entries",
        ]
        read_only_fields = fields


class StockOperationLineInputSerializer(serializers.Serializer):
    material_id = serializers.PrimaryKeyRelatedField(
        source="material",
        queryset=Material.objects.filter(is_active=True),
    )
    quantity_delta = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
    )

    def validate_quantity_delta(self, value):
        if value == 0:
            raise serializers.ValidationError(
                "Количество движения не должно быть нулевым."
            )
        return value


class CreateStockOperationSerializer(serializers.Serializer):
    operation_type = serializers.ChoiceField(choices=["receipt", "adjustment"])
    lines = StockOperationLineInputSerializer(many=True, allow_empty=False)
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["operation_type"] == "receipt":
            if any(line["quantity_delta"] <= 0 for line in attrs["lines"]):
                raise serializers.ValidationError(
                    {
                        "lines": "Для поступления все значения quantity_delta должны быть положительными."
                    }
                )
        return attrs
