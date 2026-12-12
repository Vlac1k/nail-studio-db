-- Цена услуги на дату визита против текущей цены

SELECT
    a.id AS appointment_id,
    c.full_name AS client_name,
    s.name AS service_name,
    a.starts_at,
    a.agreed_price AS price_at_visit,
    get_price_at(a.service_id, a.starts_at) AS catalog_price_at_visit,
    get_price_at(a.service_id, clock_timestamp()) AS price_now,
    a.agreed_price - get_price_at(a.service_id, clock_timestamp()) AS delta_vs_now
FROM appointment a
JOIN client c ON c.id = a.client_id
JOIN service s ON s.id = a.service_id
WHERE a.status = 'completed'
ORDER BY a.starts_at
LIMIT 50;
