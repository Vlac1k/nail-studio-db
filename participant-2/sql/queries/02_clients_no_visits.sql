-- Клиенты без завершённых посещений

SELECT c.id, c.full_name, c.phone
FROM client c
WHERE NOT EXISTS (
    SELECT 1
    FROM appointment a
    WHERE a.client_id = c.id
      AND a.status = 'completed'
)
ORDER BY c.full_name;
