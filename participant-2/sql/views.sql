-- Представления и материализованное представление

CREATE OR REPLACE VIEW v_schedule AS
SELECT
    a.id              AS appointment_id,
    a.starts_at::date AS visit_date,
    a.starts_at,
    a.ends_at,
    a.status,
    m.id              AS master_id,
    m.full_name       AS master_name,
    c.id              AS client_id,
    c.full_name       AS client_name,
    s.id              AS service_id,
    s.name            AS service_name,
    a.agreed_price    AS price,
    a.duration_min
FROM appointment a
JOIN master  m ON m.id = a.master_id
JOIN client  c ON c.id = a.client_id
JOIN service s ON s.id = a.service_id;

-- История клиента: цена визита = agreed_price (снимок сделки).
CREATE OR REPLACE VIEW v_client_history AS
SELECT
    c.id           AS client_id,
    c.full_name    AS client_name,
    a.id           AS appointment_id,
    a.starts_at,
    a.ends_at,
    a.status,
    s.name         AS service_name,
    a.agreed_price AS price_at_visit,
    get_price_at(a.service_id, a.starts_at) AS catalog_price_at_visit,
    m.full_name    AS master_name
FROM appointment a
JOIN client  c ON c.id = a.client_id
JOIN service s ON s.id = a.service_id
JOIN master  m ON m.id = a.master_id;

DROP MATERIALIZED VIEW IF EXISTS mv_service_stats_monthly;
CREATE MATERIALIZED VIEW mv_service_stats_monthly AS
SELECT
    date_trunc('month', a.starts_at)::date AS month,
    s.id                                   AS service_id,
    s.name                                 AS service_name,
    count(a.id)                            AS visit_count,
    coalesce(sum(a.agreed_price), 0)       AS revenue
FROM appointment a
JOIN service s ON s.id = a.service_id
WHERE a.status = 'completed'
GROUP BY 1, 2, 3;

CREATE UNIQUE INDEX mv_service_stats_monthly_uidx
    ON mv_service_stats_monthly (month, service_id);

-- Вызов из транзакции / тестов. Для cron без блокировки чтения:
CREATE OR REPLACE FUNCTION refresh_service_stats()
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW mv_service_stats_monthly;
END;
$$;

GRANT SELECT ON v_schedule, v_client_history, mv_service_stats_monthly TO studio_runtime;
GRANT EXECUTE ON FUNCTION refresh_service_stats() TO studio_runtime;
