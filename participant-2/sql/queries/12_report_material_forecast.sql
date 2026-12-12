-- Комплексный отчёт: прогноз материалов.
-- API / приложение: SELECT * FROM report_material_forecast(30, 14);
--
-- Колонки: material_id bigint, material_name text, stock numeric,
--          avg_daily numeric, days_left numeric.
-- Только consumption; расход = sum(-quantity_delta) / lookback_days.
-- Без расхода за период материал не возвращается (нет деления на 0).
-- Фильтр: days_left <= horizon_days (по умолчанию 14).

SELECT *
FROM report_material_forecast(30, 14);
