from django.db import connection
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin
from api.db import db_actor
from appointments.models import Appointment
from appointments.permissions import IsAdminOrOwnMaster, IsAdminOnly
from appointments.serializers import (
    ClientHistorySerializer,
    AppointmentSerializer,
    CancelAppointmentSerializer,
    CreateAppointmentSerializer,
    FreeSlotsQuerySerializer,
    FreeSlotsResponseSerializer,
    RescheduleAppointmentSerializer,
)

APPOINTMENT_RELATED = ("client", "master", "service")


def visible_appointments(user):
    queryset = Appointment.objects.select_related(*APPOINTMENT_RELATED).all()

    if not getattr(user, "is_authenticated", False):
        return queryset.none()

    if user.role == "master":
        queryset = queryset.filter(master_id=user.master_id)

    return queryset


class AppointmentListView(generics.ListAPIView):
    queryset = Appointment.objects.none()
    serializer_class = AppointmentSerializer
    permission_classes = [IsAdminOrOwnMaster]
    filterset_fields = {
        "client": ["exact"],
        "master": ["exact"],
        "service": ["exact"],
        "status": ["exact"],
        "starts_at": ["gte", "lte"],
    }
    ordering_fields = ["id", "starts_at", "ends_at", "agreed_price"]
    ordering = ["-starts_at", "-id"]

    def get_queryset(self):
        return visible_appointments(self.request.user)


class AppointmentDetailView(generics.RetrieveAPIView):
    serializer_class = AppointmentSerializer
    permission_classes = [IsAdminOrOwnMaster]
    lookup_url_kwarg = "appointment_id"

    def get_queryset(self):
        return visible_appointments(self.request.user)


class AppointmentCollectionView(AppointmentListView):
    """GET - список, POST - создание записи по адресу /api/appointments/."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdminOnly()]
        return super().get_permissions()

    @extend_schema(
        request=CreateAppointmentSerializer,
        responses={201: AppointmentSerializer},
        summary="Создать запись клиента",
        description=(
            "Создание записи и события created выполняются одной SQL-функцией "
            "в одной транзакции. Цена и длительность фиксируются на момент создания."
        ),
    )
    def post(self, request, *args, **kwargs):
        serializer = CreateAppointmentSerializer(data=request.data)

        serializer = CreateAppointmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with db_actor(request) as cursor:
            if data.get("client") is not None:
                client_id = data["client"].id
            else:
                new_client = data["new_client"]
                cursor.execute(
                    """
                    INSERT INTO studio.client(full_name, phone)
                    VALUES (%s, %s)
                    RETURNING id
                    """,
                    [new_client["full_name"], new_client["phone"]],
                )
                client_id = cursor.fetchone()[0]

            cursor.execute(
                """
                SELECT create_appointment(
                    %s::bigint, %s::bigint, %s::bigint,
                    %s::timestamptz, %s::bigint
                )
                """,
                [
                    client_id,
                    data["master"].id,
                    data["service"].id,
                    data["starts_at"],
                    request.user.id,
                ],
            )
            appointment_id = cursor.fetchone()[0]

        appointment = get_object_or_404(
            Appointment.objects.select_related(*APPOINTMENT_RELATED),
            pk=appointment_id,
        )
        return Response(
            AppointmentSerializer(appointment).data,
            status=status.HTTP_201_CREATED,
        )


class AppointmentActionView(APIView):
    permission_classes = [IsAdminOrOwnMaster]
    lookup_url_kwarg = "appointment_id"

    def get_appointment(self, request, appointment_id):
        appointment = get_object_or_404(
            visible_appointments(request.user),
            pk=appointment_id,
        )
        self.check_object_permissions(request, appointment)
        return appointment

    @staticmethod
    def response_for(appointment, http_status=status.HTTP_200_OK):
        appointment.refresh_from_db()
        appointment = Appointment.objects.select_related(*APPOINTMENT_RELATED).get(
            pk=appointment.pk
        )
        return Response(AppointmentSerializer(appointment).data, status=http_status)


class RescheduleAppointmentView(AppointmentActionView):
    permission_classes = [IsAdminOnly]

    @extend_schema(
        request=RescheduleAppointmentSerializer,
        responses={200: AppointmentSerializer},
        summary="Перенести запись",
    )
    def post(self, request, appointment_id):
        self.get_appointment(request, appointment_id)
        serializer = RescheduleAppointmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with db_actor(request) as cursor:
            cursor.execute(
                """
                SELECT reschedule_appointment(
                    %s::bigint, %s::bigint, %s::timestamptz, %s::bigint
                )
                """,
                [
                    appointment_id,
                    data["master"].id,
                    data["starts_at"],
                    request.user.id,
                ],
            )

        appointment = get_object_or_404(Appointment, pk=appointment_id)
        return self.response_for(appointment)


class CancelAppointmentView(AppointmentActionView):
    permission_classes = [IsAdminOnly]

    @extend_schema(
        request=CancelAppointmentSerializer,
        responses={200: AppointmentSerializer},
        summary="Отменить запись",
    )
    def post(self, request, appointment_id):
        self.get_appointment(request, appointment_id)
        serializer = CancelAppointmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with db_actor(request) as cursor:
            cursor.execute(
                """
                SELECT cancel_appointment(
                    %s::bigint, %s::text, %s::bigint
                )
                """,
                [appointment_id, serializer.validated_data["reason"], request.user.id],
            )

        appointment = get_object_or_404(Appointment, pk=appointment_id)
        return self.response_for(appointment)


class CompleteAppointmentView(AppointmentActionView):
    @extend_schema(
        request=None,
        responses={200: AppointmentSerializer},
        summary="Завершить посещение и списать материалы",
    )
    def post(self, request, appointment_id):
        self.get_appointment(request, appointment_id)

        with db_actor(request) as cursor:
            cursor.execute(
                "SELECT complete_appointment(%s::bigint, %s::bigint)",
                [appointment_id, request.user.id],
            )

        appointment = get_object_or_404(Appointment, pk=appointment_id)
        return self.response_for(appointment)


class NoShowAppointmentView(AppointmentActionView):
    @extend_schema(
        request=None,
        responses={200: AppointmentSerializer},
        summary="Отметить неявку клиента",
    )
    def post(self, request, appointment_id):
        self.get_appointment(request, appointment_id)

        with db_actor(request) as cursor:
            cursor.execute(
                "SELECT mark_no_show(%s::bigint, %s::bigint)",
                [appointment_id, request.user.id],
            )

        appointment = get_object_or_404(Appointment, pk=appointment_id)
        return self.response_for(appointment)


class FreeSlotsView(APIView):
    permission_classes = [IsAdminOrOwnMaster]

    @extend_schema(
        parameters=[FreeSlotsQuerySerializer],
        responses={200: FreeSlotsResponseSerializer},
        summary="Получить свободные окна мастера на дату",
    )
    def get(self, request):
        serializer = FreeSlotsQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if (
            request.user.role == "master"
            and data["master"].id != request.user.master_id
        ):
            raise PermissionDenied(
                "Мастер может просматривать только свои свободные окна."
            )

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT starts_at, ends_at
                FROM get_free_slots(%s::bigint, %s::bigint, %s::date)
                ORDER BY starts_at
                """,
                [data["master"].id, data["service"].id, data["date"]],
            )
            slots = [
                {"starts_at": row[0], "ends_at": row[1]} for row in cursor.fetchall()
            ]

        return Response({"results": slots})


class ClientHistoryView(generics.ListAPIView):
    queryset = Appointment.objects.none()
    serializer_class = ClientHistorySerializer
    permission_classes = [IsAdminOrOwnMaster]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()

        from catalog.models import Client

        client_id = self.kwargs["client_id"]
        get_object_or_404(Client, pk=client_id)

        queryset = Appointment.objects.filter(client_id=client_id).select_related(
            "client", "master", "service", "review"
        )

        if self.request.user.role == "master":
            queryset = queryset.filter(master_id=self.request.user.master_id)

        return queryset.order_by("-starts_at", "-id")
