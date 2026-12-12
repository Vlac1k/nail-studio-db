# Участник 2 — SQL, представления, аудит, отчёты

## Установка

Объекты ставятся миграциями Django **после** `0006_appointments_api`:

- `0007_participant2_views` — `v_schedule`, `v_client_history`, `mv_service_stats_monthly`, `refresh_service_stats()`
- `0008_participant2_audit` — переходы статусов + аудит
- `0009_participant2_reports` — `report_weekly_master_load`, `report_material_forecast`

```bash
cd participant-1
docker compose down -v
docker compose up -d --build db
docker compose run --rm manage migrate
docker compose run --rm manage seed_demo
docker compose run --rm manage refresh_service_stats
docker compose run --rm test
```

## Обновление `mv_service_stats_monthly`

1. **Первое заполнение** — при `CREATE MATERIALIZED VIEW` в миграции `0007`.
2. **Далее (без долгой блокировки чтения)** — `python manage.py refresh_service_stats`  
   (`REFRESH MATERIALIZED VIEW CONCURRENTLY`, autocommit).
3. **В транзакции / тестах** — `SELECT refresh_service_stats();` (обычный `REFRESH`).

## Согласование с участником 3

Функции записей/склада **не переопределяются**. Источник: `0006_appointment_api.sql`.  
Формат склада: ключ `quantity_delta` (не `quantity`).

## Документация

- Карта ТЗ: `docs/TZ_MAP.md`
- Отчёты / колонки: `docs/reports.md`
- Сигнатуры: `docs/signatures.md`
