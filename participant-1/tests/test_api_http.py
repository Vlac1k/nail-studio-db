import uuid
import pytest
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.contrib.auth.hashers import make_password
from rest_framework.test import APIClient
from accounts.authentication import AccountUser
from accounts.models import Account

MOSCOW = ZoneInfo("Europe/Moscow")


def _make_account(connection, role, master_id=None):
    username = f"test-{role}-{uuid.uuid4().hex[:8]}"
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO studio.account(username, password_hash, role, master_id, is_active) "
            "VALUES (%s, %s, %s, %s, true) RETURNING id",
            [username, make_password("Test-password-1"), role, master_id],
        )
        account_id = cursor.fetchone()[0]
    return username, Account.objects.get(pk=account_id)


@pytest.fixture
def demo_master_id(api_db):
    with api_db.cursor() as cursor:
        cursor.execute("SELECT id FROM master WHERE full_name = 'demo · Мастер 0001'")
        return cursor.fetchone()[0]


@pytest.fixture
def demo_service_id(api_db):
    with api_db.cursor() as cursor:
        cursor.execute("SELECT id FROM service WHERE name = 'demo · Маникюр'")
        return cursor.fetchone()[0]


@pytest.fixture
def admin_account(api_db):
    username, account = _make_account(api_db, "admin")
    return username, "Test-password-1", AccountUser(account)


@pytest.fixture
def master_account(api_db, demo_master_id):
    username, account = _make_account(api_db, "master", master_id=demo_master_id)
    return username, "Test-password-1", AccountUser(account)


@pytest.fixture
def client_id(api_db):
    phone = f"+1999{uuid.uuid4().int % 10_000_000_000:010d}"
    with api_db.cursor() as cursor:
        cursor.execute(
            "INSERT INTO client(full_name, phone) VALUES (%s, %s) RETURNING id",
            [f"HTTP test client {uuid.uuid4().hex[:8]}", phone],
        )
        return cursor.fetchone()[0]


@pytest.fixture
def work_interval(api_db, demo_master_id):
    """Отдельная смена в далёком будущем, чтобы не пересекаться с другими тестами."""
    day = date.today() + timedelta(days=3650 + uuid.uuid4().int % 10000)
    starts_at = datetime.combine(day, time(9, 0), tzinfo=MOSCOW)
    ends_at = datetime.combine(day, time(18, 0), tzinfo=MOSCOW)
    with api_db.cursor() as cursor:
        cursor.execute(
            "INSERT INTO work_interval(master_id, starts_at, ends_at) VALUES (%s, %s, %s)",
            [demo_master_id, starts_at, ends_at],
        )
    return starts_at


@pytest.fixture
def api_client():
    return APIClient()


# Аутентификация
def test_login_issues_jwt_and_me_reflects_role(api_db, api_client, admin_account):
    username, password, _ = admin_account

    response = api_client.post(
        "/api/auth/login/", {"username": username, "password": password}, format="json"
    )
    assert response.status_code == 200
    assert response.data["token_type"] == "Bearer"

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    me = api_client.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.data["role"] == "admin"


def test_login_with_wrong_password_returns_401(api_db, api_client, admin_account):
    username, _, _ = admin_account
    response = api_client.post(
        "/api/auth/login/",
        {"username": username, "password": "неверный"},
        format="json",
    )
    assert response.status_code == 401


# CRUD, роли, бизнес-сценарии
def test_create_appointment_as_admin_returns_201(
    api_db,
    api_client,
    admin_account,
    demo_master_id,
    demo_service_id,
    client_id,
    work_interval,
):
    _, _, admin = admin_account
    api_client.force_authenticate(user=admin)

    response = api_client.post(
        "/api/appointments/",
        {
            "client": client_id,
            "master": demo_master_id,
            "service": demo_service_id,
            "starts_at": work_interval.isoformat(),
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["status"] == "scheduled"
    assert response.data["client"] == client_id


def test_master_cannot_create_appointment_returns_403(
    api_db,
    api_client,
    master_account,
    demo_master_id,
    demo_service_id,
    client_id,
    work_interval,
):
    _, _, master = master_account
    api_client.force_authenticate(user=master)

    response = api_client.post(
        "/api/appointments/",
        {
            "client": client_id,
            "master": demo_master_id,
            "service": demo_service_id,
            "starts_at": work_interval.isoformat(),
        },
        format="json",
    )

    assert response.status_code == 403


def test_overlapping_appointment_returns_409_with_sqlstate(
    api_db,
    api_client,
    admin_account,
    demo_master_id,
    demo_service_id,
    work_interval,
):
    _, _, admin = admin_account
    api_client.force_authenticate(user=admin)

    def book(phone_tail):
        with api_db.cursor() as cursor:
            cursor.execute(
                "INSERT INTO client(full_name, phone) VALUES (%s, %s) RETURNING id",
                [f"HTTP overlap {phone_tail}", f"+1999{phone_tail:010d}"],
            )
            new_client_id = cursor.fetchone()[0]
        return api_client.post(
            "/api/appointments/",
            {
                "client": new_client_id,
                "master": demo_master_id,
                "service": demo_service_id,
                "starts_at": work_interval.isoformat(),
            },
            format="json",
        )

    first = book(1)
    second = book(2)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.data["code"] == "23P01"


def test_complete_appointment_without_stock_returns_422_and_keeps_status(
    api_db,
    api_client,
    admin_account,
    demo_master_id,
    demo_service_id,
    client_id,
    work_interval,
):
    _, _, admin = admin_account
    api_client.force_authenticate(user=admin)

    created = api_client.post(
        "/api/appointments/",
        {
            "client": client_id,
            "master": demo_master_id,
            "service": demo_service_id,
            "starts_at": work_interval.isoformat(),
        },
        format="json",
    )
    appointment_id = created.data["id"]

    with api_db.cursor() as cursor:
        cursor.execute(
            "SELECT material_id FROM service_material WHERE service_id = %s LIMIT 1",
            [demo_service_id],
        )
        (material_id,) = cursor.fetchone()
        cursor.execute(
            "INSERT INTO stock_balance(material_id, quantity) VALUES (%s, 0) "
            "ON CONFLICT (material_id) DO UPDATE SET quantity = 0",
            [material_id],
        )

    response = api_client.post(f"/api/appointments/{appointment_id}/complete/")

    assert response.status_code == 422
    assert response.data["code"] == "U0004"

    check = api_client.get(f"/api/appointments/{appointment_id}/")
    assert check.data["status"] == "scheduled"


def test_master_cannot_see_foreign_appointment_returns_404(
    api_db,
    api_client,
    master_account,
    demo_master_id,
):
    _, _, master = master_account
    with api_db.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM appointment WHERE master_id <> %s LIMIT 1", [demo_master_id]
        )
        foreign_id = cursor.fetchone()[0]

    api_client.force_authenticate(user=master)
    response = api_client.get(f"/api/appointments/{foreign_id}/")

    assert response.status_code == 404


def test_appointment_list_is_paginated_filtered_and_ordered(
    api_db, api_client, admin_account
):
    _, _, admin = admin_account
    api_client.force_authenticate(user=admin)

    response = api_client.get(
        "/api/appointments/",
        {"status": "completed", "ordering": "-starts_at", "limit": 5},
    )

    assert response.status_code == 200
    assert {"count", "results"} <= response.data.keys()
    assert len(response.data["results"]) <= 5
    assert all(row["status"] == "completed" for row in response.data["results"])
    starts = [row["starts_at"] for row in response.data["results"]]
    assert starts == sorted(starts, reverse=True)
