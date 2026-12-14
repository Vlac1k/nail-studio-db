-- Процент неявок и отмен по мастерам

WITH master_stats AS (
    SELECT
        m.id AS master_id,
        m.full_name,
        count(a.id) AS total_appointments,
        count(*) FILTER (WHERE a.status = 'no_show')   AS no_show_count,
        count(*) FILTER (WHERE a.status = 'cancelled') AS cancelled_count
    FROM master m
    LEFT JOIN appointment a ON a.master_id = m.id
    GROUP BY m.id, m.full_name
)
SELECT
    full_name,
    total_appointments,
    no_show_count,
    cancelled_count,
    round(100.0 * no_show_count / nullif(total_appointments, 0), 2)   AS no_show_percent,
    round(100.0 * cancelled_count / nullif(total_appointments, 0), 2) AS cancelled_percent
FROM master_stats
ORDER BY no_show_percent DESC NULLS LAST;
