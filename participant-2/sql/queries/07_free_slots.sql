-- Свободные окна мастера на дату (рабочие интервалы минус записи)

WITH params AS (
    SELECT 1::bigint AS master_id, DATE '2025-01-10' AS day
),
work AS (
    SELECT w.starts_at, w.ends_at
    FROM work_interval w
    JOIN params p ON w.master_id = p.master_id
    WHERE w.starts_at::date <= p.day AND w.ends_at::date >= p.day
),
booked AS (
    SELECT a.starts_at, a.ends_at
    FROM appointment a
    JOIN params p ON a.master_id = p.master_id
    WHERE a.status = 'scheduled'
      AND a.starts_at::date = p.day
),
edges AS (
    SELECT starts_at AS t FROM work
    UNION SELECT ends_at FROM work
    UNION SELECT starts_at FROM booked
    UNION SELECT ends_at FROM booked
),
gaps AS (
    SELECT t AS free_from, lead(t) OVER (ORDER BY t) AS free_to
    FROM edges
)
SELECT g.free_from, g.free_to
FROM gaps g
WHERE g.free_to IS NOT NULL
  AND g.free_from < g.free_to
  AND EXISTS (
      SELECT 1 FROM work w
      WHERE tstzrange(w.starts_at, w.ends_at, '[)')
            @> tstzrange(g.free_from, g.free_to, '[)')
  )
  AND NOT EXISTS (
      SELECT 1 FROM booked b
      WHERE tstzrange(b.starts_at, b.ends_at, '[)')
            && tstzrange(g.free_from, g.free_to, '[)')
  )
ORDER BY g.free_from;
