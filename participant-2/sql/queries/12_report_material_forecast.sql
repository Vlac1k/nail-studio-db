-- Комплексный отчёт: прогноз материалов (средний расход 30 дней, остаток, дней хватит)

WITH usage AS (
    SELECT
        se.material_id,
        sum(-se.quantity_delta) / 30.0 AS avg_daily
    FROM stock_operation so
    JOIN stock_entry se ON se.operation_id = so.id
    WHERE so.operation_type = 'consumption'
      AND so.occurred_at >= current_timestamp - interval '30 days'
      AND so.occurred_at <  current_timestamp
    GROUP BY se.material_id
    HAVING sum(-se.quantity_delta) > 0
)
SELECT
    m.name,
    sb.quantity AS stock,
    round(u.avg_daily::numeric, 3) AS avg_daily,
    round((sb.quantity / u.avg_daily)::numeric, 1) AS days_left
FROM material m
JOIN stock_balance sb ON sb.material_id = m.id
JOIN usage u ON u.material_id = m.id
WHERE sb.quantity / u.avg_daily <= 14
ORDER BY days_left;
