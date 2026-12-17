from django.db import IntegrityError

import psycopg
import pytest

from api.exception_handler import (
    SQLSTATE_MAP,
    exception_handler,
    get_sqlstate,
)


def test_sqlstate_is_extracted_from_psycopg3():
    original = psycopg.errors.CheckViolation(
        "Новая цена должна начинать следующий период"
    )

    try:
        raise IntegrityError("Ошибка Django") from original
    except IntegrityError as exc:
        sqlstate, source = get_sqlstate(exc)

    assert sqlstate == "23514"
    assert source is original


def test_check_violation_returns_http_400():
    original = psycopg.errors.CheckViolation("Ошибка CHECK")

    try:
        raise IntegrityError("Ошибка базы") from original
    except IntegrityError as exc:
        response = exception_handler(exc, {})

    assert response.status_code == 400
    assert response.data["code"] == "23514"
    assert "detail" in response.data


def test_known_database_error_codes_are_mapped():
    assert SQLSTATE_MAP["23514"][0] == 400
    assert SQLSTATE_MAP["23505"][0] == 409
    assert SQLSTATE_MAP["23503"][0] == 409
    assert SQLSTATE_MAP["23P01"][0] == 409


def test_unknown_sqlstate_is_not_exposed():
    class UnknownDatabaseError(Exception):
        sqlstate = "99999"

    class WrappedDatabaseError(IntegrityError):
        pass

    original = UnknownDatabaseError()

    try:
        raise WrappedDatabaseError("Database failure") from original
    except WrappedDatabaseError as exc:
        response = exception_handler(exc, {})

    assert response.status_code == 500
    assert response.data == {"detail": "Внутренняя ошибка сервера."}
