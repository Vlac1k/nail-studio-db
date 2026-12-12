SET search_path TO studio, public;

CREATE OR REPLACE FUNCTION studio.refresh_service_stats()
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY studio.mv_service_stats_monthly;
END;
$$;
