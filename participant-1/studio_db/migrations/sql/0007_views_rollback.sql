SET search_path TO studio, public;

DROP FUNCTION IF EXISTS studio.refresh_service_stats();
DROP MATERIALIZED VIEW IF EXISTS studio.mv_service_stats_monthly;
DROP VIEW IF EXISTS studio.v_client_history;
DROP VIEW IF EXISTS studio.v_schedule;
