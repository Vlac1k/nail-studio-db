-- Комплексный отчёт: загрузка мастеров по неделям vs предыдущая неделя

WITH weekly AS (
    SELECT
        a.master_id,
        date_trunc('week', a.starts_at)::date AS week_start,
        count(*) AS load_count,
        sum(a.duration_min) AS load_minutes
    FROM appointment a
    WHERE a.status IN ('scheduled', 'completed')
    GROUP BY a.master_id, date_trunc('week', a.starts_at)
),
compared AS (
    SELECT
        master_id,
        week_start,
        load_count,
        load_minutes,
        lag(load_count) OVER (PARTITION BY master_id ORDER BY week_start) AS prev_load
    FROM weekly
)
SELECT
    m.full_name,
    c.week_start,
    c.load_count,
    c.prev_load,
    c.load_count - c.prev_load AS delta,
    (c.prev_load IS NOT NULL AND c.prev_load > 0 AND c.load_count < c.prev_load * 0.8) AS is_drop
FROM compared c
JOIN master m ON m.id = c.master_id
ORDER BY m.full_name, c.week_start;
