import getpass

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, connection


class Command(BaseCommand):
    help = (
        "Создаёт учётную запись сотрудника. Запускать через сервис manage "
        "(роль studio_owner): у роли приложения нет права INSERT на account."
    )

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--role", choices=["admin", "master"], required=True)
        parser.add_argument("--master-id", type=int, default=None)
        parser.add_argument(
            "--password",
            default=None,
            help="Если не указан, пароль будет запрошен (не попадёт в историю команд).",
        )

    def handle(self, *args, **options):
        role, master_id = options["role"], options["master_id"]
        if role == "master" and master_id is None:
            raise CommandError("Для роли master нужен --master-id.")
        if role == "admin" and master_id is not None:
            raise CommandError("У роли admin не должно быть --master-id.")
        password = options["password"] or self._ask_password()
        if len(password) < 8:
            raise CommandError("Пароль должен быть не короче 8 символов.")
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO studio.account (username, password_hash, role, master_id) "
                    "VALUES (%s, %s, %s, %s) RETURNING id",
                    [options["username"], make_password(password), role, master_id],
                )
                new_id = cursor.fetchone()[0]
        except IntegrityError as exc:
            raise CommandError(
                f"Не удалось создать запись: {str(exc).splitlines()[0]}"
            ) from exc
        self.stdout.write(self.style.SUCCESS(f"Создана учётная запись id={new_id}"))

    def _ask_password(self):
        first = getpass.getpass("Пароль: ")
        if first != getpass.getpass("Повторите пароль: "):
            raise CommandError("Пароли не совпадают.")
        return first
