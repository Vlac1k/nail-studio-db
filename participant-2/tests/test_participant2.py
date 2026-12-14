from pathlib import Path

from test_database import assert_sqlstate, fixture_ids

QUERIES = Path(__file__).resolve().parents[1] / "studio_db" / "p2_queries"


def test_reschedule_appointment(db):
    master, clients, service = fixture_ids(db)
    other = db.execute(
        "SELECT id FROM master WHERE id <> %s ORDER BY id LIMIT 1", [master]
    ).fetchone()[0]

    db.execute(
        """
        INSERT INTO work_interval(master_id, starts_at, ends_at)
        SELECT %s, '2030-02-01 09:00+03', '2030-02-01 18:00+03'
        WHERE NOT EXISTS (
            SELECT 1 FROM work_interval
            WHERE master_id = %s
              AND tstzrange(starts_at, ends_at, '[)') &&
                  tstzrange('2030-02-01 09:00+03', '2030-02-01 18:00+03', '[)')
        )
        """,
        [other, other],
    )
    db.execute(
        "INSERT INTO master_service(master_id, service_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        [other, service],
    )

    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 10:00+03',NULL)",
        [clients[0], master, service],
    ).fetchone()[0]

    db.execute(
        "SELECT reschedule_appointment(%s,%s,'2030-02-01 11:00+03',NULL)",
        [appt, other],
    )
    row = db.execute(
        "SELECT master_id, starts_at AT TIME ZONE 'Europe/Moscow' FROM appointment WHERE id = %s",
        [appt],
    ).fetchone()
    assert row[0] == other
    assert row[1].hour == 11
    assert db.execute(
        "SELECT FROM appointment_event WHERE appointment_id = %s AND event_type = 'rescheduled'",
        [appt],
    ).fetchone()


def test_status_transition_guard(db):
    master, clients, service = fixture_ids(db)
    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 14:00+03',NULL)",
        [clients[0], master, service],
    ).fetchone()[0]
    db.execute("UPDATE appointment SET status = 'cancelled' WHERE id = %s", [appt])
    assert_sqlstate(
        db, "U0003",
        "UPDATE appointment SET status = 'scheduled' WHERE id = %s",
        [appt],
    )


def test_complete_rolls_back_when_no_stock(db):
    master, clients, service = fixture_ids(db)
    materials = db.execute(
        "SELECT material_id, quantity FROM service_material WHERE service_id = %s ORDER BY material_id",
        [service],
    ).fetchall()
    assert materials

    mid, _need = materials[0]
    bal = db.execute(
        "SELECT quantity FROM stock_balance WHERE material_id = %s", [mid]
    ).fetchone()
    current = 0 if bal is None else bal[0]
    if bal is None:
        db.execute("INSERT INTO stock_balance(material_id, quantity) VALUES (%s, 0)", [mid])
    elif current > 0:
        db.execute(
            "SELECT post_stock_adjustment(%s, %s, NULL, 'test zero')",
            [mid, -current],
        )

    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 12:00+03',NULL)",
        [clients[1], master, service],
    ).fetchone()[0]

    events_before = db.execute(
        "SELECT count(*) FROM appointment_event WHERE appointment_id = %s", [appt]
    ).fetchone()[0]
    ops_before = db.execute("SELECT count(*) FROM stock_operation").fetchone()[0]

    assert_sqlstate(db, "U0004", "SELECT complete_appointment(%s, NULL)", [appt])

    assert db.execute(
        "SELECT status FROM appointment WHERE id = %s", [appt]
    ).fetchone()[0] == "scheduled"
    assert db.execute(
        "SELECT count(*) FROM appointment_event WHERE appointment_id = %s", [appt]
    ).fetchone()[0] == events_before
    assert db.execute("SELECT count(*) FROM stock_operation").fetchone()[0] == ops_before


def test_complete_success_and_audit(db):
    master, clients, service = fixture_ids(db)
    for mid, qty in db.execute(
        "SELECT material_id, quantity FROM service_material WHERE service_id = %s",
        [service],
    ):
        db.execute(
            """
            INSERT INTO stock_balance(material_id, quantity) VALUES (%s, %s)
            ON CONFLICT (material_id) DO UPDATE
            SET quantity = GREATEST(stock_balance.quantity, EXCLUDED.quantity)
            """,
            [mid, qty],
        )
        have = db.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s", [mid]
        ).fetchone()[0]
        if have < qty:
            payload = f'[{{"material_id": {mid}, "quantity": {float(qty - have + 1)}}}]'
            db.execute(
                "SELECT post_stock_operation('receipt', %s::jsonb, NULL, NULL, 'top-up')",
                [payload],
            )

    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 13:00+03',NULL)",
        [clients[2], master, service],
    ).fetchone()[0]

    db.execute("SELECT set_config('app.actor_id', '1', true)")
    db.execute("SELECT complete_appointment(%s, 1)", [appt])

    assert db.execute(
        "SELECT status FROM appointment WHERE id = %s", [appt]
    ).fetchone()[0] == "completed"
    assert db.execute(
        "SELECT FROM appointment_event WHERE appointment_id = %s AND event_type = 'completed'",
        [appt],
    ).fetchone()
    assert db.execute(
        "SELECT FROM stock_operation WHERE appointment_id = %s AND operation_type = 'consumption'",
        [appt],
    ).fetchone()

    audit = db.execute(
        """
        SELECT operation, new_data->>'status'
        FROM audit_log
        WHERE table_name = 'appointment'
          AND (new_data->>'id')::bigint = %s
        ORDER BY id DESC
        LIMIT 1
        """,
        [appt],
    ).fetchone()
    assert audit == ("UPDATE", "completed")


def test_stock_entry_immutable(db):
    assert_sqlstate(
        db, "U0005",
        "DELETE FROM stock_entry WHERE id = (SELECT min(id) FROM stock_entry)",
    )


def test_analytics_invariants(db):
    total_completed = db.execute(
        "SELECT count(*) FROM appointment WHERE status = 'completed'"
    ).fetchone()[0]
    assert total_completed > 0

    orphans = db.execute(
        """
        SELECT c.id FROM client c
        WHERE NOT EXISTS (
            SELECT 1 FROM appointment a
            WHERE a.client_id = c.id AND a.status = 'completed'
        )
        """
    ).fetchall()
    for (cid,) in orphans:
        assert db.execute(
            "SELECT count(*) FROM appointment WHERE client_id = %s AND status = 'completed'",
            [cid],
        ).fetchone()[0] == 0

    cum = [
        r[2]
        for r in db.execute(
            """
            SELECT date_trunc('month', starts_at), count(*),
                   sum(count(*)) OVER (ORDER BY date_trunc('month', starts_at))
            FROM appointment WHERE status = 'completed'
            GROUP BY date_trunc('month', starts_at)
            ORDER BY 1
            """
        )
    ]
    assert cum == sorted(cum)
    assert cum[-1] == total_completed

    unused = db.execute(
        """
        SELECT ms.master_id, ms.service_id FROM master_service ms
        WHERE NOT EXISTS (
            SELECT 1 FROM appointment a
            WHERE a.master_id = ms.master_id AND a.service_id = ms.service_id
              AND a.status = 'completed'
        )
        """
    ).fetchall()
    for mid, sid in unused:
        assert db.execute(
            "SELECT count(*) FROM appointment "
            "WHERE master_id=%s AND service_id=%s AND status='completed'",
            [mid, sid],
        ).fetchone()[0] == 0


def test_views(db):
    assert db.execute("SELECT count(*) FROM v_schedule").fetchone()[0] >= 600
    assert db.execute("SELECT count(*) FROM v_client_history").fetchone()[0] >= 600


def test_refresh_service_stats(db):
    db.execute("SELECT refresh_service_stats()")
    assert db.execute("SELECT count(*) FROM mv_service_stats_monthly").fetchone()[0] >= 0


def test_get_free_slots_smoke(db):
    master, _, service = fixture_ids(db)
    slots = db.execute(
        "SELECT * FROM get_free_slots(%s, %s, DATE '2030-02-01')",
        [master, service],
    ).fetchall()
    assert isinstance(slots, list)


def test_query_files_execute(db):
    assert QUERIES.exists(), f"нет каталога {QUERIES}"
    for path in sorted(QUERIES.glob("*.sql")):
        db.execute(path.read_text(encoding="utf-8"))
