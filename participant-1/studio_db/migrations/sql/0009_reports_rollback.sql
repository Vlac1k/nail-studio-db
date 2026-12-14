SET search_path TO studio, public;

DROP FUNCTION IF EXISTS studio.report_material_forecast(integer, numeric);
DROP FUNCTION IF EXISTS studio.report_weekly_master_load(date, date);
