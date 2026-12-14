-- Топ услуг за период и доля в выручке
WITH stats AS (
    SELECT
        s.id,
        s.name,
        count(a.id)            AS visits,
        sum(a.agreed_price)    AS revenue
    FROM appointment a
    JOIN service s ON s.id = a.service_id
    WHERE a.status = 'completed'
      AND a.starts_at >= timestamptz '2025-01-01 00:00+03'
      AND a.starts_at <  timestamptz '2025-02-01 00:00+03'
    GROUP BY s.id, s.name
)
SELECT
    name,
    visits,
    revenue,
    rank() OVER (ORDER BY revenue DESC) AS revenue_rank,
    round((revenue / nullif(sum(revenue) OVER (), 0) * 100)::numeric, 2) AS share_percent
FROM stats
ORDER BY revenue_rank;
