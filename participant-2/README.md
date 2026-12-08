# Участник 2 — SQL, серверная логика, аудит

Индивидуальный вклад: аналитические запросы, представления, процедуры поверх схемы участника 1, аудит, коды ошибок и SQL-тесты.

Участник 1 уже положил в миграцию `0003` базовые инварианты и функции `create_appointment`, `get_price_at`, `set_service_price`. Здесь — недостающее по ТЗ §3–4.

## Структура

```
participant-2/
  sql/install.sql          — views, процедуры, аудит (источник для миграции 0006)
  sql/queries/             — 12 аналитических запросов / отчётов
  docs/signatures.md       — сигнатуры для участника 3
  docs/error_codes.md      — SQLSTATE → HTTP
  docs/db_vs_app.md        — что проверяет БД, что приложение
  docs/audit_demo.sql      — запрос «кто менял запись»
```

В репозитории для Docker также лежат (новые файлы, без правки кода участника 1):

- `participant-1/studio_db/migrations/0006_participant2.py` + `sql/0006.sql`
- `participant-1/studio_db/management/commands/refresh_service_stats.py`
- `participant-1/studio_db/p2_queries/` — копия запросов для прогона в контейнере
- `participant-1/tests/test_participant2.py`

## Как накатить

Из каталога `participant-1` (как в README участника 1):

```bash
docker compose up -d --build db web
docker compose run --rm manage migrate
docker compose run --rm manage seed_demo
docker compose run --rm manage refresh_service_stats
docker compose run --rm test
```

Миграция `0006` создаёт `v_schedule`, `v_client_history`, `mv_service_stats_monthly`, процедуры `reschedule/complete/cancel/mark_no_show`, `post_stock_*`, `get_free_slots`, триггеры статуса и аудита.

## Запросы

Файлы `sql/queries/01`…`12`. Покрытие ТЗ:

| # | Задача | Приёмы SQL |
|---|--------|------------|
| 01 | Загрузка мастеров | JOIN, GROUP BY, HAVING |
| 02 | Клиенты без визитов | NOT EXISTS |
| 03 | Топ услуг | CTE, RANK, оконная доля |
| 04 | Интервал визитов | LAG/LEAD |
| 05 | Накопительные визиты | SUM() OVER |
| 06 | % неявок/отмен | CTE, FILTER |
| 07 | Свободные окна | CTE |
| 08 | Неиспользованные услуги | NOT EXISTS |
| 09 | Расход материалов | JOIN, агрегаты |
| 10 | Цена на визите vs сейчас | get_price_at |
| 11 | Отчёт: недели и просадка | несколько CTE + LAG |
| 12 | Отчёт: прогноз материалов | CTE, прогноз дней |

## Для участника 3

Эндпоинт обновления статистики (admin): `POST` → `SELECT refresh_service_stats()`.  
Команда для cron: `manage.py refresh_service_stats`.

Вызовы процедур — см. [docs/signatures.md](docs/signatures.md). Ошибки — [docs/error_codes.md](docs/error_codes.md).

## Git

Работайте в ветке, например `participant-2/sql-logic`, отдельным pull request. Не переписывайте файлы участника 1 — только добавляйте новые.
