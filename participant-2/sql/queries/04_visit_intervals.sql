-- Интервал между визитами клиента и давность последнего визита

WITH visits AS (
    SELECT
        client_id,
        starts_at,
        lag(starts_at) OVER (PARTITION BY client_id ORDER BY starts_at) AS prev_visit,
        lead(starts_at) OVER (PARTITION BY client_id ORDER BY starts_at) AS next_visit
    FROM appointment
    WHERE status = 'completed'
)
SELECT
    c.full_name,
    v.starts_at AS last_visit,
    (v.starts_at::date - v.prev_visit::date) AS days_between_visits,
    (CURRENT_DATE - v.starts_at::date)      AS days_since_last
FROM visits v
JOIN client c ON c.id = v.client_id
WHERE v.prev_visit IS NOT NULL
  AND v.next_visit IS NULL          -- только последний визит клиента
ORDER BY days_since_last DESC;
