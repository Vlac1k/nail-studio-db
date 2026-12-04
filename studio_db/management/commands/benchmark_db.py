import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.core.management.base import BaseCommand, CommandError

from studio_db.migrations._sql import read_sql

INDEXES = (
    "appointment_master_start_idx",
    "appointment_client_start_idx",
    "appointment_completed_start_idx",
)
INSERT = """
    INSERT INTO appointment(client_id, master_id, service_id, starts_at, ends_at,
                            agreed_price, duration_min, status, created_at)
    SELECT client_id, master_id, service_id, starts_at, ends_at,
           agreed_price, duration_min, status, created_at
    FROM benchmark_insert_input
"""
UPDATE = """
    UPDATE appointment AS a SET status = 'no_show'
    FROM benchmark_update_input AS i WHERE a.id = i.id
"""


def explain(cursor, sql, params):
    cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, params)
    result = cursor.fetchone()[0]
    return (json.loads(result) if isinstance(result, str) else result)[0]


def nodes(plan):
    labels = [plan["Node Type"] + (" · " + plan["Index Name"] if "Index Name" in plan else "")]
    for child in plan.get("Plans", []):
        labels.extend(nodes(child))
    return labels


def summarize(samples):
    representative = sorted(samples, key=lambda plan: plan["Execution Time"])[len(samples) // 2]
    root = representative["Plan"]
    return {
        "ms": representative["Execution Time"],
        "hit": root.get("Shared Hit Blocks", 0),
        "read": root.get("Shared Read Blocks", 0),
        "dirtied": root.get("Shared Dirtied Blocks", 0),
        "nodes": nodes(root),
    }


class Command(BaseCommand):
    help = "Сравнить планы на отдельной нагрузочной базе, сохранив JSON и таблицу"

    def add_arguments(self, parser):
        parser.add_argument("--out", type=Path, default=Path("benchmark"))
        parser.add_argument("--isolated-db", action="store_true", help="Подтвердить запуск на отдельной базе")

    def handle(self, *args, out, isolated_db, **options):
        if not isolated_db:
            raise CommandError("Нужен флаг --isolated-db. Замеры используют блокировки и расходуют значения sequence.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM appointment")
            count = cursor.fetchone()[0]
            if count < 100_000:
                raise CommandError("Сначала запустите generate_load --scale 1")
            cursor.execute("SELECT version(), current_setting('shared_buffers'), current_setting('block_size')")
            version, shared_buffers, block_size = cursor.fetchone()
            cursor.execute("VACUUM (ANALYZE) appointment")
        result = {
            "version": version,
            "appointments": count,
            "shared_buffers": shared_buffers,
            "block_size": block_size,
            "read_samples": 7,
            "write_samples": 5,
            "phases": {},
        }
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
            cursor.execute(
                """
                SELECT id, master_id, client_id, starts_at
                FROM appointment ORDER BY starts_at, id OFFSET 50000 LIMIT 1
                """
            )
            _, master, client, starts_at = cursor.fetchone()
            local_time = starts_at.astimezone(ZoneInfo("Europe/Moscow"))
            day = datetime.combine(local_time.date(), datetime.min.time(), tzinfo=local_time.tzinfo)
            queries = self.queries(master, client, day)
            result["parameters"] = {"master_id": master, "client_id": client, "day": day.isoformat()}
            cursor.execute(
                "CREATE TEMP TABLE benchmark_insert_input ON COMMIT DROP AS "
                "SELECT * FROM appointment WHERE status = 'completed' ORDER BY id LIMIT 1000"
            )
            cursor.execute(
                "CREATE TEMP TABLE benchmark_update_input ON COMMIT DROP AS "
                "SELECT id FROM appointment WHERE status = 'scheduled' ORDER BY id LIMIT 1000"
            )
            cursor.execute("ANALYZE benchmark_insert_input")
            cursor.execute("ANALYZE benchmark_update_input")
            cursor.execute("DROP INDEX " + ", ".join(INDEXES))
            result["phases"]["before"] = self.measure(cursor, queries)
            cursor.execute(read_sql("0004.sql"))
            result["phases"]["after"] = self.measure(cursor, queries)
            transaction.set_rollback(True)

        out.mkdir(parents=True, exist_ok=True)
        (out / "plans.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [
            f"PostgreSQL: {version}",
            f"Записей: {count}. shared_buffers: {shared_buffers}. Страница: {block_size} байт.",
            "",
            "| Запрос | План до | План после | мс до | мс после | hit/read до | hit/read после |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
        for key in queries:
            before = result["phases"]["before"][key]["median"]
            after = result["phases"]["after"][key]["median"]
            plans = [" → ".join(data["nodes"]) for data in (before, after)]
            lines.append(
                f"| {key} | {plans[0]} | {plans[1]} | {before['ms']:.3f} | {after['ms']:.3f} | "
                f"{before['hit']}/{before['read']} | {after['hit']}/{after['read']} |"
            )
        (out / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.stdout.write("\n".join(lines))

    @staticmethod
    def queries(master, client, day):
        return {
            "Расписание мастера": (
                """SELECT id, client_id, service_id, starts_at, ends_at, status
                   FROM appointment WHERE master_id = %s AND starts_at >= %s AND starts_at < %s
                   ORDER BY starts_at, id""",
                [master, day, day + timedelta(days=1)], False,
            ),
            "История клиента": (
                """SELECT id, service_id, starts_at, agreed_price, status
                   FROM appointment WHERE client_id = %s
                   ORDER BY starts_at DESC, id DESC LIMIT 30""",
                [client], False,
            ),
            "Выручка по услугам": (
                """SELECT service_id, count(*), sum(agreed_price) FROM appointment
                   WHERE status = 'completed' AND starts_at >= %s AND starts_at < %s GROUP BY service_id""",
                [day, day + timedelta(days=1)], False,
            ),
            "INSERT 1000": (INSERT, [], True),
            "UPDATE 1000": (UPDATE, [], True),
        }

    @staticmethod
    def measure(cursor, queries):
        results = {}
        for key, (sql, params, write) in queries.items():
            samples = []
            for _ in range(6 if write else 8):
                if write:
                    with transaction.atomic():
                        samples.append(explain(cursor, sql, params))
                        transaction.set_rollback(True)
                else:
                    samples.append(explain(cursor, sql, params))
            samples = samples[1:]
            results[key] = {"median": summarize(samples), "samples": samples}
        return results
