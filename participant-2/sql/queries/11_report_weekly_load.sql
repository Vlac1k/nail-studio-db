-- Комплексный отчёт: недельная загрузка мастеров.
-- API / приложение: SELECT * FROM report_weekly_master_load(:week_from, :week_to);
--
-- Статусы: scheduled, completed.
-- LAG(load_count) PARTITION BY master_id ORDER BY week_start.
-- Первая неделя: prev_load NULL, delta NULL, is_drop false.
-- Период: week_start >= week_from AND week_start < week_to (NULL = без границы).

SELECT *
FROM report_weekly_master_load(NULL, NULL);
