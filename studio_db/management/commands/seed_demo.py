from django.core.management.base import BaseCommand

from studio_db.seed import generate


class Command(BaseCommand):
    help = "Создать воспроизводимый демонстрационный набор студии"

    def handle(self, *args, **options):
        count, inserted = generate("demo", 1, 6, 10, "2025-01-01 09:00+03")
        action = "Создан" if inserted else "Уже существует"
        self.stdout.write(f"{action} demo. Записей на визиты: {count}.")
