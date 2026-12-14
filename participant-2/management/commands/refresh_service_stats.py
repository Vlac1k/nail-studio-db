from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Обновляет mv_service_stats_monthly (участник 2). Удобно вешать на cron."

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            cursor.execute("SELECT refresh_service_stats()")
        self.stdout.write(self.style.SUCCESS("mv_service_stats_monthly обновлено"))
