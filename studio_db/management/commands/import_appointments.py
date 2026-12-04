import csv
import json
import uuid
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

HEADER = ["client_id", "master_id", "service_id", "starts_at"]


class Command(BaseCommand):
    help = "Импорт записей из CSV с сохранением причин отклонения"

    def add_arguments(self, parser):
        parser.add_argument("file", type=Path)

    def handle(self, *args, file, **options):
        batch = uuid.uuid4()
        try:
            with file.open(encoding="utf-8-sig", newline="") as source:
                reader = csv.reader(source, strict=True)
                if next(reader, None) != HEADER:
                    raise CommandError(f"Ожидаемый заголовок: {','.join(HEADER)}")
                with transaction.atomic(), connection.cursor() as cursor:
                    staged = []
                    for row in reader:
                        staged.append({"row_no": reader.line_num, "fields": row})
                        if len(staged) == 500:
                            self.stage(cursor, batch, staged)
                            staged.clear()
                    if staged:
                        self.stage(cursor, batch, staged)
                    cursor.execute("SELECT * FROM process_appointment_import(%s)", [batch])
                    accepted, rejected = cursor.fetchone()
        except (OSError, UnicodeError, csv.Error) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Пакет {batch}. Принято: {accepted}. Отклонено: {rejected}.")

    @staticmethod
    def stage(cursor, batch, rows):
        cursor.execute(
            """
            INSERT INTO appointment_import_row (batch_id, row_no, fields)
            SELECT %s, r.row_no, r.fields
            FROM jsonb_to_recordset(%s::jsonb) AS r(row_no integer, fields jsonb)
            """,
            [batch, json.dumps(rows)],
        )
