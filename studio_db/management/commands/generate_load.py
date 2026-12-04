from django.core.management.base import BaseCommand

from studio_db.seed import generate


class Command(BaseCommand):
    help = "Создать отдельный нагрузочный набор через generate_series"

    def add_arguments(self, parser):
        parser.add_argument("--scale", type=int, choices=range(1, 11), default=1)

    def handle(self, *args, scale, **options):
        name = f"load-{scale}"
        count, inserted = generate(name, 1 + scale, 100, 100 * scale, "2024-01-01 09:00+03")
        action = "Создан" if inserted else "Уже существует"
        self.stdout.write(f"{action} {name}. Записей на визиты: {count}.")
