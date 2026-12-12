import psycopg
import pytest
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")


def demo_ids(db):
    master = db.execute(
        "SELECT id FROM master WHERE full_name = 'demo · Мастер 0001'"
    ).fetchone()[0]
    clients = [
        row[0]
        for row in db.execute(
            "SELECT id FROM client WHERE phone LIKE '+1999001%' ORDER BY phone LIMIT 5"
        )
    ]
    service = db.execute(
        "SELECT id FROM service WHERE name = 'demo · Маникюр'"
    ).fetchone()[0]
    return master, clients, service


def create_booking(db, client_id, master_id, service_id, starts_at):
    return db.execute(
        "SELECT create_appointment(%s, %s, %s, %s::timestamptz, NULL)",
        [client_id, master_id, service_id, starts_at],
    ).fetchone()[0]


def assert_sqlstate(db, expected, query, params):
    with pytest.raises(psycopg.Error) as raised:
        with db.transaction():
            db.execute(query, params)
    assert raised.value.sqlstate == expected


def test_reschedule_cancel_and_no_show_write_events(db):
    master, clients, service = demo_ids(db)
    first_id = create_booking(db, clients[0], master, service, "2030-02-01 09:00+03")

    db.execute(
        "SELECT reschedule_appointment(%s, %s, %s::timestamptz, NULL)",
        [first_id, master, "2030-02-01 10:00+03"],
    )
    moved = db.execute(
        "SELECT starts_at, status FROM appointment WHERE id = %s", [first_id]
    ).fetchone()
    assert moved[0].astimezone(MOSCOW).hour == 10
    assert moved[1] == "scheduled"
    assert (
        db.execute(
            "SELECT count(*) FROM appointment_event WHERE appointment_id = %s AND event_type = 'rescheduled'",
            [first_id],
        ).fetchone()[0]
        == 1
    )

    db.execute(
        "SELECT cancel_appointment(%s, %s, NULL)",
        [first_id, "Клиент попросил отменить запись"],
    )
    assert (
        db.execute(
            "SELECT status FROM appointment WHERE id = %s", [first_id]
        ).fetchone()[0]
        == "cancelled"
    )
    assert (
        db.execute(
            "SELECT reason FROM appointment_event WHERE appointment_id = %s AND event_type = 'cancelled'",
            [first_id],
        ).fetchone()[0]
        == "Клиент попросил отменить запись"
    )

    second_id = create_booking(db, clients[1], master, service, "2030-02-01 11:00+03")
    db.execute("SELECT mark_no_show(%s, NULL)", [second_id])
    assert (
        db.execute(
            "SELECT status FROM appointment WHERE id = %s", [second_id]
        ).fetchone()[0]
        == "no_show"
    )
    assert (
        db.execute(
            "SELECT count(*) FROM appointment_event WHERE appointment_id = %s AND event_type = 'no_show'",
            [second_id],
        ).fetchone()[0]
        == 1
    )


def test_complete_appointment_rolls_back_everything_when_material_is_missing(db):
    master, clients, service = demo_ids(db)
    booking_id = create_booking(db, clients[0], master, service, "2030-02-01 12:00+03")
    (material_id,) = db.execute(
        "SELECT material_id FROM service_material WHERE service_id = %s LIMIT 1",
        [service],
    ).fetchone()
    db.execute(
        "INSERT INTO stock_balance(material_id, quantity) VALUES (%s, 0) "
        "ON CONFLICT (material_id) DO UPDATE SET quantity = 0",
        [material_id],
    )

    assert_sqlstate(
        db,
        "U0004",
        "SELECT complete_appointment(%s, NULL)",
        [booking_id],
    )

    assert (
        db.execute(
            "SELECT status FROM appointment WHERE id = %s", [booking_id]
        ).fetchone()[0]
        == "scheduled"
    )
    assert (
        db.execute(
            "SELECT count(*) FROM appointment_event WHERE appointment_id = %s AND event_type = 'completed'",
            [booking_id],
        ).fetchone()[0]
        == 0
    )
    assert (
        db.execute(
            "SELECT count(*) FROM stock_operation WHERE appointment_id = %s",
            [booking_id],
        ).fetchone()[0]
        == 0
    )
    assert (
        db.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
        ).fetchone()[0]
        == 0
    )


def test_get_free_slots_excludes_busy_master_time(db):
    master, clients, service = demo_ids(db)
    create_booking(db, clients[0], master, service, "2030-02-01 09:00+03")

    slots = db.execute(
        "SELECT starts_at, ends_at FROM get_free_slots(%s, %s, %s::date)",
        [master, service, "2030-02-01"],
    ).fetchall()

    assert slots
    assert all(
        not (
            start.astimezone(MOSCOW).hour == 9 and start.astimezone(MOSCOW).minute == 0
        )
        for start, _ in slots
    )


def test_complete_appointment_successfully_consumes_material_and_writes_event(db):
    master, clients, service = demo_ids(db)
    booking_id = create_booking(db, clients[0], master, service, "2030-02-01 13:00+03")
    material_id, required = db.execute(
        "SELECT material_id, quantity FROM service_material WHERE service_id = %s LIMIT 1",
        [service],
    ).fetchone()
    initial_balance = db.execute(
        "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
    ).fetchone()[0]

    receipt_id = db.execute(
        "INSERT INTO stock_operation(operation_type, note) "
        "VALUES ('receipt', 'Тестовое поступление') RETURNING id"
    ).fetchone()[0]
    db.execute(
        "INSERT INTO stock_entry(operation_id, material_id, quantity_delta) "
        "VALUES (%s, %s, %s)",
        [receipt_id, material_id, required * 2],
    )

    db.execute("SELECT complete_appointment(%s, NULL)", [booking_id])

    assert (
        db.execute(
            "SELECT status FROM appointment WHERE id = %s", [booking_id]
        ).fetchone()[0]
        == "completed"
    )
    assert (
        db.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
        ).fetchone()[0]
        == initial_balance + required
    )
    assert (
        db.execute(
            "SELECT operation_type FROM stock_operation WHERE appointment_id = %s",
            [booking_id],
        ).fetchone()[0]
        == "consumption"
    )
    assert (
        db.execute(
            "SELECT count(*) FROM appointment_event WHERE appointment_id = %s AND event_type = 'completed'",
            [booking_id],
        ).fetchone()[0]
        == 1
    )
