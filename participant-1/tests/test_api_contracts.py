from types import SimpleNamespace
from accounts.permissions import IsAdmin, IsAdminOrReadOnly
from appointments.permissions import IsAdminOnly, IsAdminOrOwnMaster
from appointments.serializers import (
    AppointmentSerializer,
    CancelAppointmentSerializer,
    ClientHistorySerializer,
    NewAppointmentClientSerializer,
)
from appointments.review_serializers import ReviewReadSerializer
from api.exception_handler import SQLSTATE_MAP


def request_for(role=None, authenticated=True):
    user = SimpleNamespace(
        role=role,
        is_authenticated=authenticated,
        master_id=17 if role == "master" else None,
    )
    return SimpleNamespace(user=user, method="GET")


def test_master_api_does_not_expose_client_phone():
    """Телефон клиента доступен только в административном API клиентов."""
    for serializer_class in (
        AppointmentSerializer,
        ClientHistorySerializer,
        ReviewReadSerializer,
    ):
        assert "phone" not in serializer_class().fields


def test_appointment_response_is_read_only():
    serializer = AppointmentSerializer()
    assert all(field.read_only for field in serializer.fields.values())


def test_admin_or_read_only_permission_is_role_based():
    permission = IsAdminOrReadOnly()

    admin = request_for("admin")
    master = request_for("master")
    anonymous = request_for(None, authenticated=False)

    assert permission.has_permission(admin, None)
    assert permission.has_permission(master, None)
    assert not permission.has_permission(anonymous, None)

    admin.method = "POST"
    master.method = "POST"
    assert permission.has_permission(admin, None)
    assert not permission.has_permission(master, None)


def test_admin_only_permission_rejects_master():
    permission = IsAdminOnly()
    assert permission.has_permission(request_for("admin"), None)
    assert not permission.has_permission(request_for("master"), None)
    assert not permission.has_permission(request_for(None, False), None)


def test_admin_can_access_any_appointment_but_master_only_own():
    permission = IsAdminOrOwnMaster()
    own = SimpleNamespace(master_id=17)
    another = SimpleNamespace(master_id=18)

    admin = request_for("admin")
    master = request_for("master")

    assert permission.has_object_permission(admin, None, own)
    assert permission.has_object_permission(admin, None, another)
    assert permission.has_object_permission(master, None, own)
    assert not permission.has_object_permission(master, None, another)


def test_new_client_phone_is_validated_in_e164_like_format():
    valid = NewAppointmentClientSerializer(
        data={"full_name": "Тестовый клиент", "phone": "+79991234567"}
    )
    assert valid.is_valid(), valid.errors

    invalid = NewAppointmentClientSerializer(
        data={"full_name": "Тестовый клиент", "phone": "8 (999) 123-45-67"}
    )
    assert not invalid.is_valid()
    assert "phone" in invalid.errors


def test_cancel_reason_is_trimmed_and_cannot_be_empty():
    valid = CancelAppointmentSerializer(data={"reason": "  Клиент попросил  "})
    assert valid.is_valid(), valid.errors
    assert valid.validated_data["reason"] == "Клиент попросил"

    invalid = CancelAppointmentSerializer(data={"reason": "   "})
    assert not invalid.is_valid()


def test_database_error_contract_contains_all_known_business_codes():
    expected = {
        "23P01": (409, "Время уже занято."),
        "U0001": (422, "Время вне рабочего интервала мастера."),
        "U0002": (422, "Услуга не назначена мастеру."),
        "U0003": (409, "Недопустимое изменение записи или статуса."),
        "U0004": (422, "Недостаточно материала на складе."),
        "U0005": (403, "Журнал склада нельзя изменять."),
        "U0006": (422, "Нет действующей цены услуги на это время."),
    }
    for code, mapping in expected.items():
        assert SQLSTATE_MAP[code] == mapping


def test_client_collection_is_admin_only():
    assert IsAdmin().has_permission(request_for("admin"), None)
    assert not IsAdmin().has_permission(request_for("master"), None)
