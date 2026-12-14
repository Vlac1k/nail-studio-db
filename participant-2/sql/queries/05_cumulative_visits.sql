-- Нарастающее число завершённых посещений по месяцам (SUM() OVER)

SELECT
    date_trunc('month', starts_at)::date AS month,
    count(*) AS monthly_visits,
    sum(count(*)) OVER (ORDER BY date_trunc('month', starts_at)) AS cumulative_visits
FROM appointment
WHERE status = 'completed'
GROUP BY date_trunc('month', starts_at)
ORDER BY month;
