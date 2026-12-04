from pathlib import Path

from django.db import connection, transaction

SEED_SQL = (Path(__file__).parent / "data" / "seed.sql").read_text(encoding="utf-8")


@transaction.atomic
def generate(name, code, masters, days, anchor):
    settings = {
        "name": name,
        "code": code,
        "masters": masters,
        "days": days,
        "anchor": anchor,
    }
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(89711)")
        cursor.execute("SELECT appointments FROM seed_run WHERE name = %s", [name])
        existing = cursor.fetchone()
        if existing:
            return existing[0], False
        for key, value in settings.items():
            cursor.execute("SELECT set_config(%s, %s, true)", [f"studio.seed_{key}", str(value)])
        cursor.execute(SEED_SQL)
    return masters * days * 10, True
