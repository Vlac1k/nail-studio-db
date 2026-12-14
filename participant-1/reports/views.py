from django.db import connection
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.permissions import IsAdmin
from api.pagination import StandardPagination
from drf_spectacular.utils import extend_schema
from reports.serializers import (
    WeeklyMasterLoadQuerySerializer,
    WeeklyMasterLoadSerializer,
    MaterialForecastQuerySerializer,
    MaterialForecastSerializer,
    RefreshServiceStatsResponseSerializer,
)


def execute_report(query, params):
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


class WeeklyMasterLoadView(generics.GenericAPIView):
    permission_classes = [IsAdmin]
    serializer_class = WeeklyMasterLoadSerializer
    pagination_class = StandardPagination

    def get(self, request):
        params_serializer = WeeklyMasterLoadQuerySerializer(data=request.query_params)
        params_serializer.is_valid(raise_exception=True)
        params = params_serializer.validated_data

        rows = execute_report(
            """
            SELECT *
            FROM studio.report_weekly_master_load(
                %s::date,
                %s::date
            )
            """,
            [
                params.get("week_from"),
                params.get("week_to"),
            ],
        )

        page = self.paginate_queryset(rows)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class MaterialForecastView(generics.GenericAPIView):
    permission_classes = [IsAdmin]
    serializer_class = MaterialForecastSerializer
    pagination_class = StandardPagination

    def get(self, request):
        params_serializer = MaterialForecastQuerySerializer(data=request.query_params)
        params_serializer.is_valid(raise_exception=True)
        params = params_serializer.validated_data

        rows = execute_report(
            """
            SELECT *
            FROM studio.report_material_forecast(
                %s::integer,
                %s::numeric
            )
            """,
            [
                params["lookback_days"],
                params["horizon_days"],
            ],
        )

        page = self.paginate_queryset(rows)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class RefreshServiceStatsView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(
        request=None,
        responses={200: RefreshServiceStatsResponseSerializer},
        summary="Пересчитать статистику услуг",
    )
    def post(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT studio.refresh_service_stats()")

        return Response(
            {"detail": "Статистика услуг обновлена."},
            status=200,
        )
