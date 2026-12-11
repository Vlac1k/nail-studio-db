from contextlib import contextmanager
from django.db import connection, transaction


@contextmanager
def db_actor(request):
    """Транзакция, в которой БД знает, кто выполняет операцию.

    set_config(..., true) действует только до конца транзакции, поэтому
    вызывать SQL-функции нужно внутри этого блока. Триггер аудита читает
    app.actor_id и пишет его в audit_log.
    """
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.actor_id', %s, true)", [str(request.user.id)]
            )
            yield cursor
