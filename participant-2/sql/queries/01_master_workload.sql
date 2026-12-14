-- Загрузка мастеров по дням: часы записей и % от рабочего времени

WITH work AS (
    SELECT
        master_id,
        starts_at::date AS work_date,
        sum(extract(epoch FROM (ends_at - starts_at)) / 3600.0) AS work_hours
    FROM work_interval
    GROUP BY master_id, starts_at::date
),
booked AS (
    SELECT
        master_id,
        starts_at::date AS work_date,
        sum(duration_min) / 60.0 AS booked_hours
    FROM appointment
    WHERE status IN ('scheduled', 'completed')
    GROUP BY master_id, starts_at::date
)
SELECT
    m.full_name,
    w.work_date,
    round(b.booked_hours::numeric, 2) AS booked_hours,
    round(w.work_hours::numeric, 2)   AS work_hours,
    round((b.booked_hours / nullif(w.work_hours, 0) * 100)::numeric, 2) AS workload_percent
FROM work w
JOIN booked b ON b.master_id = w.master_id AND b.work_date = w.work_date
JOIN master m ON m.id = w.master_id
WHERE b.booked_hours / nullif(w.work_hours, 0) > 0.5
ORDER BY w.work_date DESC, workload_percent DESC;
