import logging

from django.db import DatabaseError
from rest_framework.response import Response
from rest_framework.views import (
    exception_handler as drf_exception_handler,
    set_rollback,
)

logger = logging.getLogger("api")


SQLSTATE_MAP = {
    "23P01": (409, "Время уже занято."),
    "U0001": (422, "Время вне рабочего интервала мастера."),
    "U0002": (422, "Услуга не назначена мастеру."),
    "U0003": (409, "Недопустимое изменение записи или статуса."),
    "U0004": (422, "Недостаточно материала на складе."),
    "U0005": (403, "Журнал склада нельзя изменять."),
    "U0006": (422, "Нет действующей цены услуги на это время."),
    "23514": (400, "Значение нарушает ограничение."),
    "23505": (409, "Такая запись уже существует."),
    "23503": (409, "Связанная запись не найдена или используется."),
    "22023": (400, "Некорректные параметры операции."),
}


def get_sqlstate(exc):
    """
    Ищет SQLSTATE в цепочке исключений Django и psycopg3
    """
    current = exc
    visited = set()

    while current is not None and id(current) not in visited:
        visited.add(id(current))

        sqlstate = getattr(current, "sqlstate", None) or getattr(
            current, "pgcode", None
        )

        if sqlstate:
            return sqlstate, current

        current = getattr(current, "__cause__", None) or getattr(
            current, "__context__", None
        )

    return None, None


def exception_handler(exc, context):
    if isinstance(exc, DatabaseError):
        sqlstate, original_error = get_sqlstate(exc)

        mapped = SQLSTATE_MAP.get(sqlstate)

        set_rollback()

        if mapped is None:
            logger.exception(
                "Необработанная ошибка БД. SQLSTATE=%s",
                sqlstate,
                exc_info=exc,
            )
            return Response(
                {"detail": "Внутренняя ошибка сервера."},
                status=500,
            )

        status, message = mapped

        diag = getattr(original_error, "diag", None)

        if (
            diag is not None
            and not getattr(diag, "constraint_name", None)
            and getattr(diag, "message_primary", None)
        ):
            message = diag.message_primary

        return Response(
            {
                "detail": message,
                "code": sqlstate,
            },
            status=status,
        )

    return drf_exception_handler(exc, context)
