from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest

from conftest import connect

MOSCOW = ZoneInfo("Europe/Moscow")


def test_two_appointments_cannot_consume_the_same_last_material(demo):
    run_id = uuid4()

    with connect(demo) as setup:
        setup.execute("SET search_path TO studio, public")

        master_id = setup.execute(
            "SELECT id FROM master WHERE full_name = 'demo · Мастер 0001'"
        ).fetchone()[0]
        service_id = setup.execute(
            "SELECT id FROM service WHERE name = 'demo · Маникюр'"
        ).fetchone()[0]
        material_rows = setup.execute(
            "SELECT material_id, quantity FROM service_material "
            "WHERE service_id = %s ORDER BY material_id",
            [service_id],
        ).fetchall()
        assert (
            len(material_rows) == 1
        ), "Для теста ожидается ровно один материал у demo · Маникюр"
        material_id, required_quantity = material_rows[0]

        current_quantity = setup.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s",
            [material_id],
        ).fetchone()[0]
        difference = Decimal(required_quantity) - Decimal(current_quantity)
        if difference != 0:
            setup.execute(
                """
                SELECT post_stock_operation(
                    'adjustment',
                    jsonb_build_array(jsonb_build_object(
                        'material_id', %s::bigint,
                        'quantity_delta', %s::numeric
                    )),
                    NULL, NULL, 'Подготовка теста конкурентного списания'
                )
                """,
                [material_id, difference],
            )

        day = date.today() + timedelta(days=1800 + run_id.int % 10000)
        shift_start = datetime.combine(day, time(9, 0), tzinfo=MOSCOW)
        shift_end = datetime.combine(day, time(14, 0), tzinfo=MOSCOW)
        setup.execute(
            """
            INSERT INTO work_interval(master_id, starts_at, ends_at)
            VALUES (%s, %s, %s)
            """,
            [master_id, shift_start, shift_end],
        )

        phone_base = run_id.int % 10_000_000_000
        client_ids = []
        for number in range(2):
            phone = f"+1999{(phone_base + number) % 10_000_000_000:010d}"
            client_id = setup.execute(
                "INSERT INTO client(full_name, phone) VALUES (%s, %s) RETURNING id",
                [f"Тест конкурентного списания {run_id.hex[:8]}-{number + 1}", phone],
            ).fetchone()[0]
            client_ids.append(client_id)

        appointment_ids = []
        for client_id, hour in zip(client_ids, (9, 10)):
            starts_at = datetime.combine(day, time(hour, 0), tzinfo=MOSCOW)
            appointment_id = setup.execute(
                """
                SELECT create_appointment(%s, %s, %s, %s, NULL)
                """,
                [client_id, master_id, service_id, starts_at],
            ).fetchone()[0]
            appointment_ids.append(appointment_id)

        balance_before = setup.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s",
            [material_id],
        ).fetchone()[0]
        assert Decimal(balance_before) == Decimal(required_quantity)

    barrier = Barrier(2)

    def complete_in_separate_connection(appointment_id):
        try:
            with connect(demo) as connection:
                connection.execute("SET search_path TO studio, public")
                with connection.transaction():
                    barrier.wait(timeout=15)
                    connection.execute(
                        "SELECT complete_appointment(%s, NULL)", [appointment_id]
                    )
            return ("success", None)
        except psycopg.Error as exc:
            return ("error", exc.sqlstate)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(complete_in_separate_connection, appointment_id)
            for appointment_id in appointment_ids
        ]
        results = [future.result(timeout=30) for future in futures]

    assert results.count(("success", None)) == 1, results
    assert results.count(("error", "U0004")) == 1, results

    with connect(demo) as check:
        check.execute("SET search_path TO studio, public")
        statuses = check.execute(
            "SELECT status FROM appointment WHERE id = ANY(%s) ORDER BY id",
            [appointment_ids],
        ).fetchall()
        assert sorted(status for (status,) in statuses) == ["completed", "scheduled"]

        final_quantity = check.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s",
            [material_id],
        ).fetchone()[0]
        assert Decimal(final_quantity) == Decimal("0")

        successful_consumptions = check.execute(
            """
            SELECT count(*)
            FROM stock_operation
            WHERE appointment_id = ANY(%s)
              AND operation_type = 'consumption'
            """,
            [appointment_ids],
        ).fetchone()[0]
        assert successful_consumptions == 1
