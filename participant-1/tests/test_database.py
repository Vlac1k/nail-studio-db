from pathlib import Path

import psycopg
import pytest

from conftest import connect, manage


def assert_sqlstate(connection, expected, statement, params=()):
    with pytest.raises(psycopg.Error) as raised:
        with connection.transaction():
            connection.execute(statement, params)
    assert raised.value.sqlstate == expected


def fixture_ids(connection):
    master = connection.execute("SELECT id FROM master WHERE full_name = 'demo · Мастер 0001'").fetchone()[0]
    clients = [row[0] for row in connection.execute(
        "SELECT id FROM client WHERE phone LIKE '+1999001%' ORDER BY phone LIMIT 3"
    )]
    service = connection.execute("SELECT id FROM service WHERE name = 'demo · Маникюр'").fetchone()[0]
    return master, clients, service


def test_migration_preserves_count_amount_and_checksum(migrated):
    _, before, after = migrated
    print(f"Контроль миграции. До {before}. После {after}.")
    assert before == after
    assert before[:2] == (2, 2500)


def test_demo_is_idempotent_and_covers_history(db):
    rows = db.execute("SELECT status, count(*) FROM appointment GROUP BY status").fetchall()
    assert set(dict(rows)) == {"scheduled", "completed", "cancelled", "no_show"}
    assert sum(count for _, count in rows) == 600
    assert db.execute("SELECT count(*) FROM appointment_event").fetchone()[0] >= 600
    assert db.execute("SELECT FROM appointment_event WHERE event_type = 'rescheduled'").fetchone() is not None
    assert db.execute("SELECT min(quantity) FROM stock_balance").fetchone()[0] == 0
    assert db.execute(
        "SELECT FROM appointment GROUP BY client_id, service_id HAVING count(DISTINCT agreed_price) > 1"
    ).fetchone() is not None


def test_scheduled_exclusion_and_touching_slots(db):
    master, clients, service = fixture_ids(db)
    new = "SELECT create_appointment(%s,%s,%s,%s::timestamptz,NULL)"
    db.execute(new, [clients[0], master, service, "2030-02-01 09:00+03"])
    db.execute(new, [clients[1], master, service, "2030-02-01 09:45+03"])
    assert_sqlstate(db, "23P01", new, [clients[2], master, service, "2030-02-01 09:30+03"])
    other = db.execute("SELECT id FROM master WHERE id <> %s ORDER BY id LIMIT 1", [master]).fetchone()[0]
    db.execute(
        "INSERT INTO work_interval(master_id, starts_at, ends_at) "
        "VALUES (%s, '2030-02-01 09:00+03', '2030-02-01 18:00+03')", [other],
    )
    assert_sqlstate(db, "23P01", new, [clients[0], other, service, "2030-02-01 09:00+03"])


def test_price_version_and_historical_snapshot(db):
    _, _, service = fixture_ids(db)
    price_old, price_new = db.execute(
        "SELECT get_price_at(%s, '2025-01-05 08:59:59+03'), get_price_at(%s, '2025-01-05 09:00:00+03')",
        [service, service],
    ).fetchone()
    assert (price_old, price_new) == (1500, 1700)
    assert_sqlstate(
        db, "23P01", "INSERT INTO service_price(service_id, price, valid_from) VALUES (%s,10,'2025-01-06+03')",
        [service],
    )
    booking_id, frozen = db.execute(
        "SELECT id, agreed_price FROM appointment WHERE service_id = %s ORDER BY starts_at LIMIT 1", [service]
    ).fetchone()
    db.execute("SELECT set_service_price(%s, 2000, '2025-01-20 09:00+03')", [service])
    assert db.execute("SELECT agreed_price FROM appointment WHERE id = %s", [booking_id]).fetchone() == (frozen,)
    assert_sqlstate(db, "U0003", "UPDATE appointment SET agreed_price = agreed_price + 1 WHERE id = %s", [booking_id])


def test_shift_and_master_service_guards(db):
    master, clients, service = fixture_ids(db)
    assert_sqlstate(
        db, "23P01",
        "INSERT INTO work_interval(master_id, starts_at, ends_at) VALUES (%s,'2030-02-01 09:30+03','2030-02-01 12:00+03')",
        [master],
    )
    new = "SELECT create_appointment(%s,%s,%s,%s::timestamptz,NULL)"
    assert_sqlstate(db, "U0001", new, [clients[0], master, service, "2030-02-01 17:30+03"])
    db.execute(new, [clients[0], master, service, "2030-02-01 17:15+03"])
    assert_sqlstate(
        db, "U0001", "DELETE FROM work_interval WHERE master_id = %s AND starts_at = '2030-02-01 09:00+03'", [master]
    )
    assert_sqlstate(db, "U0002", "DELETE FROM master_service WHERE master_id = %s AND service_id = %s", [master, service])
    local_service = db.execute("SELECT id FROM service WHERE name = 'Старый уход'").fetchone()[0]
    assert_sqlstate(db, "U0002", new, [clients[1], master, local_service, "2030-02-01 09:00+03"])


def test_direct_checks(db):
    assert_sqlstate(db, "23514", "INSERT INTO account(username,password_hash,role) VALUES ('test','!','master')")
    assert_sqlstate(db, "23514", "UPDATE stock_balance SET quantity=-1")
    assert_sqlstate(db, "23514", "UPDATE appointment SET ends_at = ends_at + interval '1 minute' WHERE id = (SELECT min(id) FROM appointment WHERE status = 'scheduled')")


def test_append_only_stock_reconciles_and_rolls_back(db):
    discrepancy = db.execute(
        """
        SELECT b.material_id FROM stock_balance b LEFT JOIN stock_entry e USING (material_id)
        GROUP BY b.material_id, b.quantity HAVING b.quantity <> coalesce(sum(e.quantity_delta), 0)
        """
    ).fetchall()
    assert discrepancy == []
    assert_sqlstate(db, "U0005", "UPDATE stock_entry SET quantity_delta = quantity_delta * 2")
    material = db.execute("SELECT material_id FROM stock_balance WHERE quantity=0 LIMIT 1").fetchone()[0]
    before = db.execute("SELECT count(*) FROM stock_operation").fetchone()[0]
    with pytest.raises(psycopg.Error) as error:
        with db.transaction():
            operation = db.execute("INSERT INTO stock_operation(operation_type) VALUES ('adjustment') RETURNING id").fetchone()[0]
            db.execute("INSERT INTO stock_entry(operation_id,material_id,quantity_delta) VALUES (%s,%s,-1)", [operation, material])
    assert error.value.sqlstate == "U0004"
    assert db.execute("SELECT count(*) FROM stock_operation").fetchone()[0] == before


def test_review_aggregates(db):
    assert db.execute(
        """
        SELECT x.master_id FROM master_rating_stats x FULL JOIN (
            SELECT a.master_id, count(*) AS n, sum(r.rating) AS s
            FROM review r JOIN appointment a ON a.id = r.appointment_id GROUP BY a.master_id
        ) actual USING (master_id)
        WHERE (x.reviews_count, x.rating_sum) IS DISTINCT FROM (actual.n, actual.s)
        """
    ).fetchall() == []
    review_id, master_id, old = db.execute(
        "SELECT r.id, a.master_id, r.rating FROM review r JOIN appointment a ON a.id = r.appointment_id LIMIT 1"
    ).fetchone()
    metric = "SELECT reviews_count, rating_sum FROM master_rating_stats WHERE master_id = %s"
    count, total = db.execute(metric, [master_id]).fetchone()
    new = 1 if old != 1 else 2
    db.execute("UPDATE review SET rating = %s WHERE id = %s", [new, review_id])
    assert db.execute(metric, [master_id]).fetchone() == (count, total + new - old)
    db.execute("DELETE FROM review WHERE id = %s", [review_id])
    assert db.execute(metric, [master_id]).fetchone() == (count - 1, total - old)


def test_runtime_least_privilege_and_booking(db):
    master, clients, service = fixture_ids(db)
    db.execute("SET LOCAL ROLE studio_runtime")
    assert db.execute("SELECT count(*) FROM appointment").fetchone() == (600,)
    assert_sqlstate(db, "42501", "UPDATE stock_balance SET quantity = 0")
    assert_sqlstate(db, "42501", "TRUNCATE stock_entry")
    assert_sqlstate(db, "42501", "DROP TABLE service")
    assert db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 09:00+03',NULL)", [clients[0], master, service]
    ).fetchone()[0] > 0


def test_import_handles_existing_and_in_batch_conflicts(demo, tmp_path):
    with connect(demo) as session:
        session.execute("SET search_path TO studio, public")
        master, clients, service = fixture_ids(session)
        parts = [clients[0], master, service]
        session.execute("SELECT create_appointment(%s,%s,%s,'2030-02-01 09:00+03',NULL)", parts)
    path = Path(tmp_path / "import.csv")
    path.write_text(
        "client_id,master_id,service_id,starts_at\n"
        f"{clients[1]},{master},{service},2030-02-01T09:30+03:00\n"
        f"{clients[1]},{master},{service},2030-02-01T10:00+03:00\n"
        f"{clients[2]},{master},{service},2030-02-01T10:15+03:00\n"
        f"99999999,{master},{service},2030-02-01T12:00+03:00\n"
        f"bad,{master},{service},n/a\n",
        encoding="utf-8",
    )
    output = manage(demo, "import_appointments", str(path), owner=True)
    assert "Принято: 1. Отклонено: 4." in output
    with connect(demo) as session:
        assert session.execute(
            "SELECT row_no,sqlstate FROM studio.appointment_import_error ORDER BY row_no"
        ).fetchall() == [(2, "23P01"), (4, "23P01"), (5, "23503"), (6, "22023")]
