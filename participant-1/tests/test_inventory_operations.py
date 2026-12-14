import psycopg
import pytest


def assert_sqlstate(db, expected, statement, params):
    with pytest.raises(psycopg.Error) as raised:
        with db.transaction():
            db.execute(statement, params)
    assert raised.value.sqlstate == expected


def demo_material(db):
    return db.execute(
        "SELECT id FROM material WHERE name = 'demo · Салфетка'"
    ).fetchone()[0]


def test_receipt_operation_updates_balance_and_creates_ledger_entry(db):
    material_id = demo_material(db)
    before = db.execute(
        "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
    ).fetchone()[0]

    operation_id = db.execute(
        """
        SELECT post_stock_operation(
            'receipt',
            jsonb_build_array(jsonb_build_object(
                'material_id', %s::bigint,
                'quantity_delta', 3.000
            )),
            NULL,
            NULL,
            'Тестовое поступление'
        )
        """,
        [material_id],
    ).fetchone()[0]

    after = db.execute(
        "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
    ).fetchone()[0]
    assert after == before + 3
    assert (
        db.execute(
            "SELECT quantity_delta FROM stock_entry WHERE operation_id = %s",
            [operation_id],
        ).fetchone()[0]
        == 3
    )


def test_invalid_receipt_direction_is_rejected(db):
    material_id = demo_material(db)
    assert_sqlstate(
        db,
        "22023",
        """
        SELECT post_stock_operation(
            'receipt',
            jsonb_build_array(jsonb_build_object(
                'material_id', %s::bigint,
                'quantity_delta', -1.000
            )),
            NULL, NULL, 'Некорректное поступление'
        )
        """,
        [material_id],
    )


def test_adjustment_cannot_make_balance_negative_and_rolls_back(db):
    material_id = demo_material(db)
    before_balance = db.execute(
        "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
    ).fetchone()[0]
    before_operations = db.execute("SELECT count(*) FROM stock_operation").fetchone()[0]

    assert_sqlstate(
        db,
        "U0004",
        """
        SELECT post_stock_operation(
            'adjustment',
            jsonb_build_array(jsonb_build_object(
                'material_id', %s::bigint,
                'quantity_delta', -999999.000
            )),
            NULL, NULL, 'Проверка недостаточного остатка'
        )
        """,
        [material_id],
    )

    assert (
        db.execute(
            "SELECT quantity FROM stock_balance WHERE material_id = %s", [material_id]
        ).fetchone()[0]
        == before_balance
    )
    assert (
        db.execute("SELECT count(*) FROM stock_operation").fetchone()[0]
        == before_operations
    )
