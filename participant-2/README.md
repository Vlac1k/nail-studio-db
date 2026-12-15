# Участник 2 — SQL: представления, аудит, отчёты

Часть курсового проекта «Студия маникюра».
Стек: PostgreSQL, Django, Docker Compose. Приложение запускается из `participant-1`.

## Что сделано

- представления `v_schedule`, `v_client_history`
- материализованное представление `mv_service_stats_monthly` и уникальный индекс `(month, service_id)`
- функция `refresh_service_stats()` и команда `manage.py refresh_service_stats`
- триггер допустимых переходов статуса записи
- аудит `appointment` и `service_price` в `audit_log`
- функции отчётов: `report_weekly_master_load`, `report_material_forecast`
- аналитические запросы в `sql/queries`
- тесты: `participant-1/tests/test_participant2.py`

Процедуры записи и склада (`complete_appointment`, `post_stock_operation` и др.) — в миграции участника 3 (`0006`), здесь не повторяются. Формат склада: `quantity_delta`.

## Где лежит рабочий код

Всё, что ставит `migrate`, находится в `participant-1` (дублей SQL нет):

| Миграция | Файл SQL | Что создаёт |
|----------|----------|-------------|
| `0007_participant2_views` | `migrations/sql/0007_views.sql` | views, MV, `refresh_service_stats` |
| `0008_participant2_audit` | `migrations/sql/0008_triggers_audit.sql` | статусы, аудит |
| `0009_participant2_reports` | `migrations/sql/0009_reports.sql` | отчёты |

Также:
- `participant-1/studio_db/management/commands/refresh_service_stats.py`
- `participant-1/tests/test_participant2.py`

В `participant-2/` только:
- этот README
- `docs/db_vs_app.md` — что в БД, что в приложении (ТЗ 3.6)
- `sql/queries/` — аналитические запросы по ТЗ (для проверки вручную в psql)

## Представления

**v_schedule** — запись, дата, время, статус, мастер, клиент, услуга, цена, длительность.

**v_client_history** — история клиента.
`price_at_visit` = `agreed_price`.
`catalog_price_at_visit` = `get_price_at(service_id, starts_at)`.

**mv_service_stats_monthly** — по месяцам и услугам число completed-визитов и выручка.

## Статусы и аудит

Переходы: `scheduled → completed | cancelled | no_show`. Иначе `U0003`.

Аудит: таблица, операция, `actor_id` из `app.actor_id` (или NULL), old/new jsonb.
Таблицы: `appointment`, `service_price`.

## Отчёты

`report_weekly_master_load(week_from, week_to)` — загрузка мастеров по неделям, LAG, признак просадки > 20%. Статусы: scheduled, completed.

`report_material_forecast(lookback_days, horizon_days)` — средний расход, остаток, дней хватит; только consumption; без деления на ноль.

## Коды ошибок (SQLSTATE в БД)

| SQLSTATE | Смысл |
|----------|--------|
| 23P01 | пересечение времени |
| U0001 | вне смены |
| U0002 | услуга не у мастера |
| U0003 | недопустимый статус / правка записи |
| U0004 | мало материала |
| U0005 | правка stock_entry |
| U0006 | нет цены |
| 23514 | CHECK |
| 23505 | UNIQUE |
| 23503 | FK |

## Запуск

```bash
cd participant-1
docker compose down -v
docker compose up -d --build db
docker compose run --rm manage migrate
docker compose run --rm manage seed_demo
docker compose run --rm manage refresh_service_stats
docker compose run --rm test
```

Обновление MV:
- первый раз — при создании в migrate (`0007`)
- дальше без долгой блокировки чтения: `manage.py refresh_service_stats` (CONCURRENTLY, вне транзакции)
- из SQL/API: `SELECT studio.refresh_service_stats()` (обычный REFRESH)