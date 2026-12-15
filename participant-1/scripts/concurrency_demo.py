"""
Демонстрация конкурентного доступа:
1. Наивная проверка бронирования без защиты.
2. Бронирование с уровнем SERIALIZABLE и повтором.
3. Бронирование с EXCLUDE и lock_master.
4. Конкурентное списание последнего остатка материала.

Запускать после migrate и seed_demo от роли studio_owner:
docker compose run --rm --entrypoint python manage scripts/concurrency_demo.py
"""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from decimal import Decimal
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
    """Запускает две операции в независимых потоках."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        future_a = pool.submit(worker_a)
        future_b = pool.submit(worker_b)
        return future_a.result(timeout=40), future_b.result(timeout=40)


def create_client(connection, run_id, number):
    """Создаёт отдельного клиента для демонстрации."""
    phone_number = (run_id.int + number) % 10_000_000_000
    phone = f"+1999{phone_number:010d}"

    return connection.execute(
        """
        INSERT INTO studio.client(full_name, phone)
        VALUES (%s, %s)
        RETURNING id
        """,
        [f"Concurrency demo {run_id.hex[:8]}-{number}", phone],
    ).fetchone()[0]


def create_work_interval(connection, master_id, day, end_hour=18):
    """Создаёт рабочий интервал для тестовых записей."""
    starts_at = datetime.combine(day, time(9, 0), tzinfo=MOSCOW)
    ends_at = datetime.combine(day, time(end_hour, 0), tzinfo=MOSCOW)

    return connection.execute(
        """
        INSERT INTO studio.work_interval(master_id, starts_at, ends_at)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        [master_id, starts_at, ends_at],
    ).fetchone()[0]


def create_appointment(connection, client_id, master_id, service_id, starts_at):
    return connection.execute(
        """
        SELECT studio.create_appointment(%s, %s, %s, %s, NULL)
        """,
        [client_id, master_id, service_id, starts_at],
    ).fetchone()[0]


def cancel_if_scheduled(connection, appointment_id):
    """Отменяет запись, если она ещё не завершена."""
    status = connection.execute(
        "SELECT status FROM studio.appointment WHERE id = %s",
        [appointment_id],
    ).fetchone()

    if status and status[0] == "scheduled":
        connection.execute(
            """
            SELECT studio.cancel_appointment(
                %s, 'Очистка данных демонстрации конкурентного доступа', NULL
            )
            """,
            [appointment_id],
        )


def run_naive_booking(table_identifier, run_id, master_id, starts_at, ends_at):
    """Два подключения проверяют слот и затем независимо вставляют запись."""
    barrier = Barrier(2)

    def worker():
        with connect() as connection:
            with connection.transaction():
                already_booked = connection.execute(
                    sql.SQL("""
                        SELECT EXISTS (
                            SELECT 1 FROM {}
                            WHERE run_id = %s
                              AND master_id = %s
                              AND tstzrange(starts_at, ends_at, '[)')
                                  && tstzrange(%s, %s, '[)')
                        )
                        """).format(table_identifier),
                    [run_id, master_id, starts_at, ends_at],
                ).fetchone()[0]

                # Оба подключения должны завершить проверку до вставки.
                barrier.wait(timeout=15)

                if not already_booked:
                    connection.execute(
                        sql.SQL("""
                            INSERT INTO {}(
                                run_id, master_id, starts_at, ends_at
                            )
                            VALUES (%s, %s, %s, %s)
                            """).format(table_identifier),
                        [run_id, master_id, starts_at, ends_at],
                    )
                    return "вставка прошла"

                return "слот занят"

    results = run_pair(worker, worker)

    with connect() as connection:
        count = connection.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE run_id = %s").format(
                table_identifier
            ),
            [run_id],
        ).fetchone()[0]

    print(f"Результаты подключений: {results}")
    print(f"Количество пересекающихся записей: {count}")
    return count


def run_serializable_booking(table_identifier, run_id, master_id, starts_at, ends_at):
    """
    Проверяет бронирование при SERIALIZABLE.
    При serialization failure повторяет транзакцию.
    """
    barrier = Barrier(2)

    def worker():
        retries = 0

        while retries < 3:
            try:
                with connect() as connection:
                    with connection.transaction():
                        connection.execute(
                            "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE"
                        )

                        already_booked = connection.execute(
                            sql.SQL("""
                                SELECT EXISTS (
                                    SELECT 1 FROM {}
                                    WHERE run_id = %s
                                      AND master_id = %s
                                      AND tstzrange(starts_at, ends_at, '[)')
                                          && tstzrange(%s, %s, '[)')
                                )
                                """).format(table_identifier),
                            [run_id, master_id, starts_at, ends_at],
                        ).fetchone()[0]

                        # Барьер используется только при первой попытке.
                        if retries == 0:
                            barrier.wait(timeout=15)

                        if already_booked:
                            return ("слот занят", retries)

                        connection.execute(
                            sql.SQL("""
                                INSERT INTO {}(
                                    run_id, master_id, starts_at, ends_at
                                )
                                VALUES (%s, %s, %s, %s)
                                """).format(table_identifier),
                            [run_id, master_id, starts_at, ends_at],
                        )

                return ("вставка прошла", retries)

            except psycopg.errors.SerializationFailure:
                retries += 1

        return ("превышено число повторов", retries)

    results = run_pair(worker, worker)

    with connect() as connection:
        count = connection.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE run_id = %s").format(
                table_identifier
            ),
            [run_id],
        ).fetchone()[0]

    print(f"Результаты подключений: {results}")
    print(f"Количество записей после повторов: {count}")
    return count


def run_protected_booking(client_ids, master_id, service_id, starts_at):
    """Проверяет защиту реальной функции create_appointment."""
    barrier = Barrier(2)

    def worker(client_id):
        try:
            with connect() as connection:
                with connection.transaction():
                    barrier.wait(timeout=15)

                    appointment_id = create_appointment(
                        connection,
                        client_id,
                        master_id,
                        service_id,
                        starts_at,
                    )

            return ("создана", appointment_id)

        except psycopg.Error as exc:
            return ("отклонена", exc.sqlstate)

    results = run_pair(
        lambda: worker(client_ids[0]),
        lambda: worker(client_ids[1]),
    )

    print(f"Результаты подключений: {results}")

    successful_ids = [value for result, value in results if result == "создана"]

    print(f"Успешных бронирований: {len(successful_ids)}")
    print("Ожидается: одна запись создана, вторая отклонена.")

    return successful_ids


def run_stock_race(
    master_id, service_id, material_id, required_quantity, original_balance, run_id
):
    """
    Два визита одновременно списывают по одной норме материала.
    Начальный остаток равен ровно норме для одного визита.
    """
    appointment_ids = []
    interval_id = None

    try:
        day = date.today() + timedelta(days=1800 + run_id.int % 10000)

        with connect() as setup:
            interval_id = create_work_interval(setup, master_id, day, end_hour=14)

            client_ids = [
                create_client(setup, run_id, 10),
                create_client(setup, run_id, 11),
            ]

            for client_id, hour in zip(client_ids, (9, 10)):
                starts_at = datetime.combine(day, time(hour, 0), tzinfo=MOSCOW)
                appointment_ids.append(
                    create_appointment(
                        setup,
                        client_id,
                        master_id,
                        service_id,
                        starts_at,
                    )
                )

            balance = setup.execute(
                """
                SELECT quantity
                FROM studio.stock_balance
                WHERE material_id = %s
                """,
                [material_id],
            ).fetchone()[0]

            if Decimal(balance) != Decimal(required_quantity):
                raise RuntimeError(
                    "Перед гонкой остаток материала не равен норме услуги."
                )

        barrier = Barrier(2)

        def complete_worker(appointment_id):
            try:
                with connect() as connection:
                    with connection.transaction():
                        barrier.wait(timeout=15)
                        connection.execute(
                            """
                            SELECT studio.complete_appointment(%s, NULL)
                            """,
                            [appointment_id],
                        )

                return ("успешно", None)

            except psycopg.Error as exc:
                return ("ошибка", exc.sqlstate)

        results = run_pair(
            lambda: complete_worker(appointment_ids[0]),
            lambda: complete_worker(appointment_ids[1]),
        )

        print(f"Результаты завершения визитов: {results}")
        print(
            "Успешных операций:",
            results.count(("успешно", None)),
        )
        print(
            "Ошибок U0004:",
            results.count(("ошибка", "U0004")),
        )

        with connect() as check:
            statuses = check.execute(
                """
                SELECT status
                FROM studio.appointment
                WHERE id = ANY(%s)
                ORDER BY id
                """,
                [appointment_ids],
            ).fetchall()

            final_balance = check.execute(
                """
                SELECT quantity
                FROM studio.stock_balance
                WHERE material_id = %s
                """,
                [material_id],
            ).fetchone()[0]

            operations_count = check.execute(
                """
                SELECT count(*)
                FROM studio.stock_operation
                WHERE appointment_id = ANY(%s)
                  AND operation_type = 'consumption'
                """,
                [appointment_ids],
            ).fetchone()[0]

        print(f"Итоговые статусы записей: {statuses}")
        print(f"Остаток материала: {final_balance}")
        print(f"Создано операций списания: {operations_count}")

        if (
            results.count(("успешно", None)) != 1
            or results.count(("ошибка", "U0004")) != 1
            or Decimal(final_balance) != Decimal("0")
            or operations_count != 1
        ):
            raise RuntimeError("Результат гонки списания не соответствует ожиданиям.")

    finally:
        with connect() as cleanup:
            for appointment_id in appointment_ids:
                cancel_if_scheduled(cleanup, appointment_id)

            if interval_id is not None:
                cleanup.execute(
                    "DELETE FROM studio.work_interval WHERE id = %s",
                    [interval_id],
                )

            # Восстанавливаем остаток, который был до демонстрации.
            if material_id is not None:
                current = cleanup.execute(
                    """
                    SELECT quantity
                    FROM studio.stock_balance
                    WHERE material_id = %s
                    """,
                    [material_id],
                ).fetchone()

                if current is not None:
                    difference = Decimal(original_balance) - Decimal(current[0])

                    if difference != 0:
                        cleanup.execute(
                            """
                            SELECT studio.post_stock_operation(
                                'adjustment',
                                jsonb_build_array(
                                    jsonb_build_object(
                                        'material_id', %s::bigint,
                                        'quantity_delta', %s::numeric
                                    )
                                ),
                                NULL, NULL,
                                'Восстановление остатка после concurrency_demo'
                            )
                            """,
                            [material_id, difference],
                        )

        print("Остаток материала восстановлен.")


def main():
    run_id = uuid.uuid4()
    table_name = f"concurrency_demo_{run_id.hex}"
    table_identifier = sql.Identifier("studio", table_name)

    interval_ids = []
    appointment_ids = []
    stock_context = None

    try:
        with connect() as setup:
            master_id = setup.execute("""
                SELECT id
                FROM studio.master
                WHERE full_name = 'demo · Мастер 0001'
                """).fetchone()[0]

            service_id = setup.execute("""
                SELECT id
                FROM studio.service
                WHERE name = 'demo · Маникюр'
                """).fetchone()[0]

            material_rows = setup.execute(
                """
                SELECT material_id, quantity
                FROM studio.service_material
                WHERE service_id = %s
                ORDER BY material_id
                """,
                [service_id],
            ).fetchall()

            if len(material_rows) != 1:
                raise RuntimeError(
                    "Для демонстрации ожидается ровно один материал "
                    "у услуги demo · Маникюр."
                )

            material_id, required_quantity = material_rows[0]

            original_balance = setup.execute(
                """
                SELECT quantity
                FROM studio.stock_balance
                WHERE material_id = %s
                """,
                [material_id],
            ).fetchone()[0]

            # Для двух параллельных завершений оставляем ровно одну норму.
            difference = Decimal(required_quantity) - Decimal(original_balance)

            if difference != 0:
                setup.execute(
                    """
                    SELECT studio.post_stock_operation(
                        'adjustment',
                        jsonb_build_array(
                            jsonb_build_object(
                                'material_id', %s::bigint,
                                'quantity_delta', %s::numeric
                            )
                        ),
                        NULL, NULL,
                        'Подготовка concurrency_demo'
                    )
                    """,
                    [material_id, difference],
                )

            # Дата далеко в будущем, чтобы не пересекаться с seed_demo.
            booking_day = date.today() + timedelta(days=1000 + run_id.int % 30000)

            interval_id = create_work_interval(setup, master_id, booking_day)
            interval_ids.append(interval_id)

            clients = [
                create_client(setup, run_id, 1),
                create_client(setup, run_id, 2),
            ]

            setup.execute(sql.SQL("""
                    CREATE TABLE {} (
                        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                        run_id uuid NOT NULL,
                        master_id bigint NOT NULL,
                        starts_at timestamptz NOT NULL,
                        ends_at timestamptz NOT NULL
                    )
                    """).format(table_identifier))

            slot = setup.execute(
                """
                SELECT starts_at, ends_at
                FROM studio.get_free_slots(%s, %s, %s)
                ORDER BY starts_at
                LIMIT 1
                """,
                [master_id, service_id, booking_day],
            ).fetchone()

            if slot is None:
                raise RuntimeError(
                    "Не удалось получить свободный слот для бронирования."
                )

            starts_at, ends_at = slot

        print("\nСЦЕНАРИЙ A. Наивная проверка без защиты")
        naive_count = run_naive_booking(
            table_identifier,
            run_id,
            master_id,
            starts_at,
            ends_at,
        )

        if naive_count != 2:
            raise RuntimeError("Наивная гонка не продемонстрировала две вставки.")

        # Удаляем записи сценария A, чтобы сценарий B
        # проверял пустой слот независимо от предыдущего эксперимента.
        with connect() as cleanup:
            cleanup.execute(
                sql.SQL("DELETE FROM {} WHERE run_id = %s").format(table_identifier),
                [run_id],
            )

        print("\nСЦЕНАРИЙ B. SERIALIZABLE с повтором")
        serializable_count = run_serializable_booking(
            table_identifier,
            run_id,
            master_id,
            starts_at,
            ends_at,
        )

        if serializable_count != 1:
            raise RuntimeError("SERIALIZABLE не обеспечил единственную запись.")

        print("\nСЦЕНАРИЙ C. EXCLUDE + lock_master")
        protected_ids = run_protected_booking(
            clients,
            master_id,
            service_id,
            starts_at,
        )
        appointment_ids.extend(protected_ids)

        if len(protected_ids) != 1:
            raise RuntimeError("Защищённое бронирование дало неожиданный результат.")

        # Освобождаем слот для последующей очистки рабочего интервала.
        with connect() as cleanup:
            for appointment_id in protected_ids:
                cancel_if_scheduled(cleanup, appointment_id)

        print("\nСЦЕНАРИЙ D. Конкурентное списание последнего материала")

        stock_context = (
            material_id,
            required_quantity,
            original_balance,
        )

        run_stock_race(
            master_id,
            service_id,
            material_id,
            required_quantity,
            original_balance,
            run_id,
        )

        print("\nВсе четыре сценария завершены успешно.")

    finally:
        with connect() as cleanup:
            # Удаляем временную таблицу наивного и SERIALIZABLE сценариев.
            cleanup.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table_identifier))

            for appointment_id in appointment_ids:
                cancel_if_scheduled(cleanup, appointment_id)

            for interval_id in interval_ids:
                cleanup.execute(
                    "DELETE FROM studio.work_interval WHERE id = %s",
                    [interval_id],
                )

            # Если гонка списания не дошла до штатного восстановления,
            # возвращаем исходный остаток и здесь.
            if stock_context is not None:
                material_id, _, original_balance = stock_context
                current = cleanup.execute(
                    """
                    SELECT quantity
                    FROM studio.stock_balance
                    WHERE material_id = %s
                    """,
                    [material_id],
                ).fetchone()

                if current is not None:
                    difference = Decimal(original_balance) - Decimal(current[0])

                    if difference != 0:
                        cleanup.execute(
                            """
                            SELECT studio.post_stock_operation(
                                'adjustment',
                                jsonb_build_array(
                                    jsonb_build_object(
                                        'material_id', %s::bigint,
                                        'quantity_delta', %s::numeric
                                    )
                                ),
                                NULL, NULL,
                                'Восстановление остатка после concurrency_demo'
                            )
                            """,
                            [material_id, difference],
                        )

        print("\nВременная таблица и рабочие интервалы удалены.")
        print(
            "Записи и события демонстрации сохраняются в БД как история; "
            "остаток материала восстанавливается."
        )


if __name__ == "__main__":
    main()
