"""Проверки неизменяемости журнала движений склада."""

import psycopg
import pytest


def assert_sqlstate(db, expected, statement, params=()):
    with pytest.raises(psycopg.Error) as raised:
        with db.transaction():
            db.execute(statement, params)
    assert raised.value.sqlstate == expected


def test_stock_entry_cannot_be_updated_or_deleted(db):
    entry_id, old_delta = db.execute(
        "SELECT id, quantity_delta FROM stock_entry ORDER BY id LIMIT 1"
    ).fetchone()
    count_before = db.execute("SELECT count(*) FROM stock_entry").fetchone()[0]

    assert_sqlstate(
        db,
        "U0005",
        "UPDATE stock_entry SET quantity_delta = quantity_delta + 1 WHERE id = %s",
        [entry_id],
    )
    assert_sqlstate(
        db,
        "U0005",
        "DELETE FROM stock_entry WHERE id = %s",
        [entry_id],
    )

    assert (
        db.execute(
            "SELECT quantity_delta FROM stock_entry WHERE id = %s", [entry_id]
        ).fetchone()[0]
        == old_delta
    )
    assert db.execute("SELECT count(*) FROM stock_entry").fetchone()[0] == count_before
