from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin, IsAdminOrReadOnly
from api.db import db_actor
from api.viewsets import NoDeleteModelViewSet
from catalog.models import (
    Client,
    Master,
    MasterService,
    Material,
    Service,
    ServicePrice,
)
from catalog.serializers import (
    ClientSerializer,
    MasterSerializer,
    MasterServiceSerializer,
    MaterialSerializer,
    ServicePriceSerializer,
    ServiceSerializer,
    SetPriceSerializer,
)


class ClientViewSet(NoDeleteModelViewSet):
    queryset = Client.objects.all()
    serializer_class = ClientSerializer
    permission_classes = [IsAdmin]
    filterset_fields = {"full_name": ["icontains"], "phone": ["exact"]}
    ordering_fields = ["id", "full_name"]
    ordering = ["id"]


class MasterViewSet(NoDeleteModelViewSet):
    queryset = Master.objects.all()
    serializer_class = MasterSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = {"full_name": ["icontains"], "is_active": ["exact"]}
    ordering_fields = ["id", "full_name"]
    ordering = ["id"]


class ServiceViewSet(NoDeleteModelViewSet):
    queryset = Service.objects.all()
    serializer_class = ServiceSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = {
        "name": ["icontains"],
        "is_active": ["exact"],
        "duration_min": ["gte", "lte"],
    }
    ordering_fields = ["id", "name", "duration_min"]
    ordering = ["id"]


class MaterialViewSet(NoDeleteModelViewSet):
    queryset = Material.objects.all()
    serializer_class = MaterialSerializer
    permission_classes = [IsAdmin]
    filterset_fields = {"name": ["icontains"], "is_active": ["exact"]}
    ordering_fields = ["id", "name"]
    ordering = ["id"]


class ServicePriceViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = ServicePrice.objects.all()
    serializer_class = ServicePriceSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = {"service": ["exact"], "valid_from": ["gte", "lte"]}
    ordering_fields = ["id", "valid_from", "price"]
    ordering = ["service_id", "-valid_from"]

    @extend_schema(
        request=SetPriceSerializer,
        responses={201: ServicePriceSerializer},
        summary="Установить новую цену услуги",
    )
    def create(self, request, *args, **kwargs):
        serializer = SetPriceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with db_actor(request) as cursor:
            cursor.execute(
                "SELECT set_service_price(%s::bigint, %s::numeric, %s::timestamptz)",
                [data["service"].id, data["price"], data["valid_from"]],
            )
            new_id = cursor.fetchone()[0]
        instance = ServicePrice.objects.get(pk=new_id)
        return Response(ServicePriceSerializer(instance).data, status=201)


class MasterServiceViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    queryset = MasterService.objects.all()
    serializer_class = MasterServiceSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["master", "service"]
    ordering_fields = ["master_id", "service_id"]
    ordering = ["master_id", "service_id"]


class MasterServiceDeleteView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(responses={204: None}, summary="Снять услугу с мастера")
    def delete(self, request, master_id, service_id):
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM studio.master_service WHERE master_id = %s AND service_id = %s",
                [master_id, service_id],
            )
            if cursor.rowcount == 0:
                raise NotFound("Такого назначения нет.")
        return Response(status=204)
