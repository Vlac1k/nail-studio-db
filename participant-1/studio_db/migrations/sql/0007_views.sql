SET search_path TO studio, public;

CREATE OR REPLACE VIEW studio.v_schedule AS
SELECT
    a.id              AS appointment_id,
    (a.starts_at AT TIME ZONE 'Europe/Moscow')::date AS visit_date,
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
FROM studio.appointment a
JOIN studio.master  m ON m.id = a.master_id
JOIN studio.client  c ON c.id = a.client_id
JOIN studio.service s ON s.id = a.service_id;

CREATE OR REPLACE VIEW studio.v_client_history AS
SELECT
    c.id           AS client_id,
    c.full_name    AS client_name,
    a.id           AS appointment_id,
    a.starts_at,
    a.ends_at,
    a.status,
    s.name         AS service_name,
    a.agreed_price AS price_at_visit,
    studio.get_price_at(a.service_id, a.starts_at) AS catalog_price_at_visit,
    m.full_name    AS master_name
FROM studio.appointment a
JOIN studio.client  c ON c.id = a.client_id
JOIN studio.service s ON s.id = a.service_id
JOIN studio.master  m ON m.id = a.master_id;

CREATE MATERIALIZED VIEW studio.mv_service_stats_monthly AS
SELECT
    date_trunc('month', a.starts_at)::date AS month,
    s.id                                   AS service_id,
    s.name                                 AS service_name,
    count(a.id)                            AS visit_count,
    coalesce(sum(a.agreed_price), 0)       AS revenue
FROM studio.appointment a
JOIN studio.service s ON s.id = a.service_id
WHERE a.status = 'completed'
GROUP BY 1, 2, 3;

CREATE UNIQUE INDEX mv_service_stats_monthly_uidx
    ON studio.mv_service_stats_monthly (month, service_id);

-- Обычный REFRESH: можно вызывать из транзакции / тестов.
-- Для обновления без долгой блокировки чтения:
--   python manage.py refresh_service_stats
-- (REFRESH MATERIALIZED VIEW CONCURRENTLY вне транзакции).
CREATE OR REPLACE FUNCTION studio.refresh_service_stats()
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW studio.mv_service_stats_monthly;
END;
$$;

REVOKE ALL ON FUNCTION studio.refresh_service_stats() FROM PUBLIC;
GRANT SELECT ON studio.v_schedule, studio.v_client_history, studio.mv_service_stats_monthly
    TO studio_runtime;
GRANT EXECUTE ON FUNCTION studio.refresh_service_stats() TO studio_runtime;
