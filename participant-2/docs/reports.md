# Отчёты для REST API

Выполнение из Django: `cursor.execute("SELECT * FROM report_...(...)")`.

## `report_weekly_master_load(p_week_from date, p_week_to date)`

| Колонка | Тип | Смысл |
|---------|-----|--------|
| master_id | bigint | id мастера |
| master_name | text | ФИО |
| week_start | date | начало недели |
| load_count | bigint | число записей |
| load_minutes | bigint | сумма duration_min |
| prev_load | bigint / NULL | записи на предыдущей неделе того же мастера |
| delta | bigint / NULL | load_count − prev_load |
| is_drop | boolean | падение > 20% к prev_load |

- Статусы: `scheduled`, `completed`.
- Сортировка: `master_name`, `week_start`.
- Первая неделя мастера: `prev_load` и `delta` = NULL, `is_drop` = false.
- Период: `week_start >= p_week_from` и `week_start < p_week_to` (NULL = без фильтра).

## `report_material_forecast(p_lookback_days int, p_horizon_days numeric)`

| Колонка | Тип | Смысл |
|---------|-----|--------|
| material_id | bigint | id материала |
| material_name | text | название |
| stock | numeric | текущий остаток |
| avg_daily | numeric | средний дневной расход за lookback |
| days_left | numeric | stock / avg_daily |

- Только `stock_operation.operation_type = 'consumption'`.
- Расход: `sum(-stock_entry.quantity_delta)`.
- Без расхода за период материал не возвращается.
- Фильтр: `days_left <= p_horizon_days` (по умолчанию 14).
