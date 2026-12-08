-- Расход материалов по услугам за период против текущего остатка

WITH usage AS (
    SELECT
        m.id AS material_id,
        m.name,
        s.name AS service_name,
        sum(sm.quantity) AS used_qty
    FROM appointment a
    JOIN service_material sm ON sm.service_id = a.service_id
    JOIN material m ON m.id = sm.material_id
    JOIN service s ON s.id = a.service_id
    WHERE a.status = 'completed'
      AND a.starts_at >= timestamptz '2025-01-01 00:00+03'
      AND a.starts_at <  timestamptz '2025-02-01 00:00+03'
    GROUP BY m.id, m.name, s.name
)
SELECT
    u.name AS material_name,
    u.service_name,
    u.used_qty,
    coalesce(b.quantity, 0) AS stock_now
FROM usage u
LEFT JOIN stock_balance b ON b.material_id = u.material_id
ORDER BY u.name, u.service_name;
