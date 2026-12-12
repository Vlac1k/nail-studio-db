import json

from django.db import connection
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.response import Response
from accounts.permissions import IsAdminOrReadOnly
from api.db import db_actor
from inventory.models import StockBalance, StockOperation
from inventory.serializers import (
    CreateStockOperationSerializer,
    StockBalanceSerializer,
    StockOperationSerializer,
)


class StockBalanceViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    queryset = StockBalance.objects.select_related("material").all()
    serializer_class = StockBalanceSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["material"]
    ordering_fields = ["material_id", "quantity"]
    ordering = ["material_id"]


class StockOperationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = StockOperation.objects.select_related(
        "appointment", "actor"
    ).prefetch_related("entries__material")
    serializer_class = StockOperationSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = {
        "operation_type": ["exact"],
        "appointment": ["exact"],
        "occurred_at": ["gte", "lte"],
    }
    ordering_fields = ["id", "occurred_at", "operation_type"]
    ordering = ["-occurred_at", "-id"]

    @extend_schema(
        request=CreateStockOperationSerializer,
        responses={201: StockOperationSerializer},
        summary="Создать складскую операцию",
        description=(
            "Поступление или корректировка. Остаток обновляется триггером PostgreSQL "
            "в той же транзакции. Списание по визиту выполняется при его завершении."
        ),
    )
    def create(self, request, *args, **kwargs):
        serializer = CreateStockOperationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        lines = [
            {
                "material_id": line["material"].id,
                "quantity_delta": str(line["quantity_delta"]),
            }
            for line in data["lines"]
        ]

        with db_actor(request) as cursor:
            cursor.execute(
                """
                SELECT post_stock_operation(
                    %s::text, %s::jsonb, NULL::bigint, %s::bigint, %s::text
                )
                """,
                [
                    data["operation_type"],
                    json.dumps(lines, ensure_ascii=False),
                    request.user.id,
                    data.get("note", ""),
                ],
            )
            operation_id = cursor.fetchone()[0]

        operation = get_object_or_404(self.get_queryset(), pk=operation_id)
        return Response(
            StockOperationSerializer(operation).data,
            status=status.HTTP_201_CREATED,
        )
