-- Услуги, которые мастер умеет, но ни разу не выполнял

SELECT
    m.full_name AS master_name,
    s.name      AS service_name
FROM master_service ms
JOIN master  m ON m.id = ms.master_id
JOIN service s ON s.id = ms.service_id
WHERE NOT EXISTS (
    SELECT 1
    FROM appointment a
    WHERE a.master_id = ms.master_id
      AND a.service_id = ms.service_id
      AND a.status = 'completed'
)
ORDER BY master_name, service_name;
