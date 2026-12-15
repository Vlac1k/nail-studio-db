from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = (
        "Обновляет mv_service_stats_monthly. "
        "По умолчанию — CONCURRENTLY вне транзакции (для cron). "
        "--plain — обычный REFRESH через refresh_service_stats()."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--plain",
            action="store_true",
            help="Обычный REFRESH (можно из тестов / отладки)",
        )

    def handle(self, *args, **options):
        connection.ensure_connection()
        previous = connection.get_autocommit()
        connection.set_autocommit(True)
        try:
            with connection.cursor() as cursor:
                if options["plain"]:
                    cursor.execute("SELECT studio.refresh_service_stats()")
                    mode = "plain"
                else:
                    cursor.execute(
                        "REFRESH MATERIALIZED VIEW CONCURRENTLY "
                        "studio.mv_service_stats_monthly"
                    )
                    mode = "CONCURRENTLY"
        finally:
            connection.set_autocommit(previous)
        self.stdout.write(
            self.style.SUCCESS(f"mv_service_stats_monthly обновлено ({mode})")
        )
