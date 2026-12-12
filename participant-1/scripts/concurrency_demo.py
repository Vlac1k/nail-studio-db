"""Демонстрация гонки бронирования и защиты EXCLUDE + lock_master.
Запускать после migrate и seed_demo от роли studio_owner:
    docker compose run --rm --entrypoint python manage scripts/concurrency_demo.py
"""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from threading import Barrier
from zoneinfo import ZoneInfo
import psycopg
from psycopg import sql

MOSCOW = ZoneInfo("Europe/Moscow")


def connect():
    return psycopg.connect(
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.getenv("DB_HOST", "db"),
        port=os.getenv("DB_PORT", "5432"),
    )


def run_pair(worker_a, worker_b):
    with ThreadPoolExecutor(max_workers=2) as pool:
        future_a = pool.submit(worker_a)
        future_b = pool.submit(worker_b)
        return future_a.result(), future_b.result()


def main():
    run_id = uuid.uuid4()
    table_name = f"concurrency_demo_{run_id.hex}"
    table_identifier = sql.Identifier("studio", table_name)

    with connect() as setup:
        master_id = setup.execute(
            "SELECT id FROM studio.master WHERE full_name = 'demo · Мастер 0001'"
        ).fetchone()[0]
        client_ids = [
            row[0]
            for row in setup.execute(
                "SELECT id FROM studio.client WHERE phone LIKE '+1999001%' ORDER BY id LIMIT 2"
            ).fetchall()
        ]
        service_id = setup.execute(
            "SELECT id FROM studio.service WHERE name = 'demo · Маникюр'"
        ).fetchone()[0]
        if len(client_ids) != 2:
            raise RuntimeError(
                "Для демонстрации нужны минимум два клиента из seed_demo."
            )

        # Уникальная будущая дата, чтобы повторные запуски не пересекались.
        day = date.today() + timedelta(days=1000 + run_id.int % 30000)
        shift_start = datetime.combine(day, time(9, 0), tzinfo=MOSCOW)
        shift_end = datetime.combine(day, time(18, 0), tzinfo=MOSCOW)
        interval_id = setup.execute(
            """
            INSERT INTO studio.work_interval(master_id, starts_at, ends_at)
            VALUES (%s, %s, %s)
            RETURNING id
            """,
            [master_id, shift_start, shift_end],
        ).fetchone()[0]

        slot = setup.execute(
            """
            SELECT starts_at, ends_at
            FROM studio.get_free_slots(%s, %s, %s)
            ORDER BY starts_at
            LIMIT 1
            """,
            [master_id, service_id, day],
        ).fetchone()
        if slot is None:
            setup.execute(
                "DELETE FROM studio.work_interval WHERE id = %s", [interval_id]
            )
            raise RuntimeError("Не удалось получить свободный слот для демонстрации.")
        starts_at, ends_at = slot

        setup.execute(
            sql.SQL(
                "CREATE TABLE {} ("
                "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
                "run_id uuid NOT NULL, master_id bigint NOT NULL, "
                "starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL)"
            ).format(table_identifier)
        )

    print("Сценарий A. Наивная проверка без ограничения пересечений")
    barrier = Barrier(2)

    def unprotected_worker():
        with connect() as conn:
            with conn.transaction():
                already_booked = conn.execute(
                    sql.SQL(
                        "SELECT EXISTS (SELECT 1 FROM {} "
                        "WHERE run_id = %s AND master_id = %s "
                        "AND tstzrange(starts_at, ends_at, '[)') && tstzrange(%s, %s, '[)'))"
                    ).format(table_identifier),
                    [run_id, master_id, starts_at, ends_at],
                ).fetchone()[0]
                # Оба соединения сначала проверяют отсутствие записи.
                barrier.wait(timeout=15)
                if not already_booked:
                    conn.execute(
                        sql.SQL(
                            "INSERT INTO {}(run_id, master_id, starts_at, ends_at) "
                            "VALUES (%s, %s, %s, %s)"
                        ).format(table_identifier),
                        [run_id, master_id, starts_at, ends_at],
                    )
                    return "вставка прошла"
                return "слот занят"

    unprotected_results = run_pair(unprotected_worker, unprotected_worker)
    with connect() as setup:
        unprotected_count = setup.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE run_id = %s").format(
                table_identifier
            ),
            [run_id],
        ).fetchone()[0]
    print(f"Результаты двух подключений: {unprotected_results}")
    print(f"Количество пересекающихся записей: {unprotected_count} (аномалия)")

    print("\nСценарий B. Реальная таблица appointment с EXCLUDE и lock_master")
    barrier = Barrier(2)

    def protected_worker(client_id):
        try:
            with connect() as conn:
                with conn.transaction():
                    barrier.wait(timeout=15)
                    appointment_id = conn.execute(
                        """
                        SELECT studio.create_appointment(%s, %s, %s, %s, NULL)
                        """,
                        [client_id, master_id, service_id, starts_at],
                    ).fetchone()[0]
            return ("создана", appointment_id)
        except psycopg.Error as exc:
            return ("отклонена", exc.sqlstate)

    protected_results = run_pair(
        lambda: protected_worker(client_ids[0]),
        lambda: protected_worker(client_ids[1]),
    )
    print(f"Результаты двух подключений: {protected_results}")
    print(
        "Ожидаемый результат: одна запись создана, вторая отклонена с SQLSTATE 23P01."
    )

    successful_ids = [
        value for result, value in protected_results if result == "создана"
    ]
    with connect() as cleanup:
        if successful_ids:
            cleanup.execute(
                "DELETE FROM studio.appointment_event WHERE appointment_id = ANY(%s)",
                [successful_ids],
            )
            cleanup.execute(
                "DELETE FROM studio.appointment WHERE id = ANY(%s)",
                [successful_ids],
            )
        cleanup.execute("DROP TABLE {}".format(table_identifier.as_string(cleanup)))
        cleanup.execute("DELETE FROM studio.work_interval WHERE id = %s", [interval_id])

    print("\nТестовые данные демонстрации удалены.")


if __name__ == "__main__":
    main()
