import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

ROOT = Path(__file__).resolve().parents[1]


def connect(dbname, user=None):
    return psycopg.connect(
        dbname=dbname,
        user=user or os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.getenv("DB_HOST", "db"),
        port=os.getenv("DB_PORT", "5432"),
        autocommit=True,
    )


def manage(database, *arguments, owner=False):
    env = os.environ | {"DB_NAME": database}
    if owner:
        env |= {
            "DB_USER": "studio_owner",
            "DB_PASSWORD": os.environ["STUDIO_OWNER_PASSWORD"],
        }
    completed = subprocess.run(
        [sys.executable, "manage.py", *arguments],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return completed.stdout


@pytest.fixture(scope="session")
def database():
    name = f"test_studio_{uuid4().hex[:12]}"
    with connect(os.getenv("DB_NAME", "studio")) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with connect(name) as setup:
                setup.execute("CREATE EXTENSION btree_gist WITH SCHEMA public")
                setup.execute("CREATE SCHEMA studio AUTHORIZATION studio_owner")
            yield name
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture(scope="session")
def migrated(database):
    manage(database, "migrate", "studio_db", "0001", owner=True)
    with connect(database) as session:
        session.execute("SET search_path TO studio, public")
        session.execute(
            "INSERT INTO service(name, duration_min, price) VALUES "
            "('Старый маникюр', 45, 1500), ('Старый уход', 30, 1000)"
        )
        before = signature(session, "service")
    manage(database, "migrate", owner=True)
    with connect(database) as session:
        session.execute("SET search_path TO studio, public")
        after = signature(session, "service_price")
    return database, before, after


def signature(connection, table):
    key = sql.Identifier("id" if table == "service" else "service_id")
    return connection.execute(
        sql.SQL(
            "SELECT count(*), sum(price), md5(string_agg({0}::text || ':' || price::text, ',' ORDER BY {0})) "
            "FROM {1}"
        ).format(key, sql.Identifier(table))
    ).fetchone()


@pytest.fixture(scope="session")
def demo(migrated):
    name = migrated[0]
    assert "600" in manage(name, "seed_demo", owner=True)
    assert "Уже существует" in manage(name, "seed_demo", owner=True)
    return name


@pytest.fixture
def db(demo):
    with connect(demo) as connection:
        connection.execute("SET search_path TO studio, public")
        connection.execute("BEGIN")
        try:
            yield connection
        finally:
            connection.execute("ROLLBACK")


@pytest.fixture(scope="session")
def django_connection(demo, django_db_blocker):
    """Подключает Django к той же временной БД `demo`"""
    from django.db import connections

    with django_db_blocker.unblock():
        connection = connections["default"]
        connection.close()
        connection.settings_dict.update(
            NAME=demo,
            USER="studio_owner",
            PASSWORD=os.environ["STUDIO_OWNER_PASSWORD"],
        )
        yield connection
        connection.close()


@pytest.fixture
def api_db(django_connection):
    """Оборачивает тест в транзакцию и откатывает её, чтобы тестовые записи
    не накапливались в общей demo-базе между тестами."""
    from django.db import transaction

    atomic = transaction.atomic()
    atomic.__enter__()
    try:
        yield django_connection
    finally:
        transaction.set_rollback(True)
        atomic.__exit__(None, None, None)
