SET search_path TO studio, public;

-- Отчёт: недельная загрузка мастеров.
-- Статусы: scheduled + completed.
-- Недели: date_trunc('week', starts_at), сортировка master_name, week_start.
-- Первая неделя мастера: prev_load IS NULL, delta IS NULL, is_drop = false.
-- Период API: p_week_from / p_week_to фильтруют week_start (включительно / исключительно справа).

CREATE OR REPLACE FUNCTION studio.report_weekly_master_load(
    p_week_from date DEFAULT NULL,
    p_week_to date DEFAULT NULL
)
RETURNS TABLE (
    master_id bigint,
    master_name text,
    week_start date,
    load_count bigint,
    load_minutes bigint,
    prev_load bigint,
    delta bigint,
    is_drop boolean
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
    WITH weekly AS (
        SELECT
            a.master_id,
            date_trunc('week', a.starts_at)::date AS week_start,
            count(*)::bigint AS load_count,
            coalesce(sum(a.duration_min), 0)::bigint AS load_minutes
        FROM studio.appointment a
        WHERE a.status IN ('scheduled', 'completed')
        GROUP BY a.master_id, date_trunc('week', a.starts_at)
    ),
    compared AS (
        SELECT
            w.master_id,
            w.week_start,
            w.load_count,
            w.load_minutes,
            lag(w.load_count) OVER (
                PARTITION BY w.master_id ORDER BY w.week_start
            ) AS prev_load
        FROM weekly w
    )
    SELECT
        c.master_id,
        m.full_name AS master_name,
        c.week_start,
        c.load_count,
        c.load_minutes,
        c.prev_load,
        CASE WHEN c.prev_load IS NULL THEN NULL ELSE c.load_count - c.prev_load END AS delta,
        (c.prev_load IS NOT NULL AND c.prev_load > 0 AND c.load_count < c.prev_load * 0.8) AS is_drop
    FROM compared c
    JOIN studio.master m ON m.id = c.master_id
    WHERE (p_week_from IS NULL OR c.week_start >= p_week_from)
      AND (p_week_to IS NULL OR c.week_start < p_week_to)
    ORDER BY m.full_name, c.week_start;
$$;

-- Прогноз материалов: средний дневной расход за lookback дней, days_left, фильтр horizon.
-- Учитываются только operation_type = consumption; расход = sum(-quantity_delta).
-- Материалы без расхода за период не попадают в результат (нет деления на ноль).

CREATE OR REPLACE FUNCTION studio.report_material_forecast(
    p_lookback_days integer DEFAULT 30,
    p_horizon_days numeric DEFAULT 14
)
RETURNS TABLE (
    material_id bigint,
    material_name text,
    stock numeric,
    avg_daily numeric,
    days_left numeric
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
    WITH usage AS (
        SELECT
            se.material_id,
            sum(-se.quantity_delta) / p_lookback_days::numeric AS avg_daily
        FROM studio.stock_operation so
        JOIN studio.stock_entry se ON se.operation_id = so.id
        WHERE so.operation_type = 'consumption'
          AND so.occurred_at >= clock_timestamp() - make_interval(days => p_lookback_days)
          AND so.occurred_at < clock_timestamp()
        GROUP BY se.material_id
        HAVING sum(-se.quantity_delta) > 0
    )
    SELECT
        m.id AS material_id,
        m.name AS material_name,
        sb.quantity AS stock,
        round(u.avg_daily, 3) AS avg_daily,
        round(sb.quantity / u.avg_daily, 1) AS days_left
    FROM studio.material m
    JOIN studio.stock_balance sb ON sb.material_id = m.id
    JOIN usage u ON u.material_id = m.id
    WHERE sb.quantity / u.avg_daily <= p_horizon_days
    ORDER BY days_left, m.name;
$$;

REVOKE ALL ON FUNCTION studio.report_weekly_master_load(date, date) FROM PUBLIC;
REVOKE ALL ON FUNCTION studio.report_material_forecast(integer, numeric) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION studio.report_weekly_master_load(date, date),
    studio.report_material_forecast(integer, numeric)
TO studio_runtime;
