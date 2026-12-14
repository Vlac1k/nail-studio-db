-- Демонстрация аудита: кто и когда менял запись

SELECT
    al.id,
    al.table_name,
    al.operation,
    al.occurred_at,
    al.db_user,
    al.actor_id,
    a.username AS app_user,
    al.old_data,
    al.new_data
FROM audit_log al
LEFT JOIN account a ON a.id = al.actor_id
WHERE al.table_name = 'appointment'
ORDER BY al.occurred_at DESC, al.id DESC
LIMIT 20;
