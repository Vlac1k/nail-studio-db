"""Проверки объектов участника 2 после миграций 0007–0009."""

from decimal import Decimal

from test_database import assert_sqlstate, fixture_ids


def test_views_exist_and_return_rows(db):
    assert db.execute("SELECT count(*) FROM v_schedule").fetchone()[0] >= 600
    assert db.execute("SELECT count(*) FROM v_client_history").fetchone()[0] >= 600
    cols = {
        r[0]
        for r in db.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'studio' AND table_name = 'v_client_history'
            """
        )
    }
    assert "price_at_visit" in cols
    assert "catalog_price_at_visit" in cols
    assert "price_current" not in cols


def test_materialized_view_and_unique_index(db):
    assert db.execute(
        """
        SELECT 1 FROM pg_indexes
        WHERE schemaname = 'studio'
          AND indexname = 'mv_service_stats_monthly_uidx'
        """
    ).fetchone()
    db.execute("SELECT refresh_service_stats()")
    assert db.execute("SELECT count(*) FROM mv_service_stats_monthly").fetchone()[0] >= 0
    completed = db.execute(
        "SELECT count(*) FROM appointment WHERE status = 'completed'"
    ).fetchone()[0]
    visits = db.execute(
        "SELECT coalesce(sum(visit_count), 0) FROM mv_service_stats_monthly"
    ).fetchone()[0]
    assert visits == completed


def test_status_transition_guard(db):
    master, clients, service = fixture_ids(db)
    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 14:00+03',NULL)",
        [clients[0], master, service],
    ).fetchone()[0]
    db.execute("SELECT cancel_appointment(%s, 'тест', NULL)", [appt])
    assert_sqlstate(
        db,
        "U0003",
        "UPDATE appointment SET status = 'scheduled' WHERE id = %s",
        [appt],
    )


def test_audit_on_appointment_update(db):
    master, clients, service = fixture_ids(db)
    actor_id = db.execute(
        """
        INSERT INTO account(username, password_hash, role, master_id)
        VALUES ('audit_actor', 'x', 'master', %s)
        RETURNING id
        """,
        [master],
    ).fetchone()[0]
    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 15:00+03',NULL)",
        [clients[1], master, service],
    ).fetchone()[0]
    db.execute("SELECT set_config('app.actor_id', %s, true)", [str(actor_id)])
    db.execute("SELECT cancel_appointment(%s, 'аудит', %s)", [appt, actor_id])
    row = db.execute(
        """
        SELECT operation, actor_id, new_data->>'status'
        FROM audit_log
        WHERE table_name = 'appointment'
          AND (new_data->>'id')::bigint = %s
        ORDER BY id DESC
        LIMIT 1
        """,
        [appt],
    ).fetchone()
    assert row == ("UPDATE", actor_id, "cancelled")


def test_complete_rolls_back_when_no_stock(db):
    master, clients, service = fixture_ids(db)
    materials = db.execute(
        "SELECT material_id, quantity FROM service_material WHERE service_id = %s",
        [service],
    ).fetchall()
    assert materials
    mid, _ = materials[0]
    bal = db.execute(
        "SELECT quantity FROM stock_balance WHERE material_id = %s", [mid]
    ).fetchone()
    current = Decimal("0") if bal is None else bal[0]
    if bal is None:
        db.execute(
            "INSERT INTO stock_balance(material_id, quantity) VALUES (%s, 0)", [mid]
        )
    elif current > 0:
        db.execute(
            """
            SELECT post_stock_operation(
                'adjustment',
                jsonb_build_array(jsonb_build_object(
                    'material_id', %s::bigint,
                    'quantity_delta', %s::numeric
                )),
                NULL, NULL, 'обнуление для теста'
            )
            """,
            [mid, -current],
        )

    appt = db.execute(
        "SELECT create_appointment(%s,%s,%s,'2030-02-01 12:00+03',NULL)",
        [clients[2], master, service],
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


def test_report_functions_smoke(db):
    rows = db.execute("SELECT * FROM report_weekly_master_load(NULL, NULL) LIMIT 5").fetchall()
    assert isinstance(rows, list)
    forecast = db.execute(
        "SELECT * FROM report_material_forecast(30, 14) LIMIT 5"
    ).fetchall()
    assert isinstance(forecast, list)
