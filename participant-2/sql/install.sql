-- 3.2 Представления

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
    get_price_at(a.service_id, clock_timestamp()) AS price_current,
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

-- 3.3 Процедуры

CREATE OR REPLACE FUNCTION post_stock_operation(
    p_operation_type text,
    p_lines jsonb,
    p_appointment_id bigint DEFAULT NULL,
    p_actor_id bigint DEFAULT NULL,
    p_note text DEFAULT NULL
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    op_id bigint;
    line record;
    delta numeric;
BEGIN
    IF p_operation_type NOT IN ('receipt', 'consumption', 'adjustment') THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'Неизвестный тип складской операции';
    END IF;
    IF p_operation_type = 'consumption' AND p_appointment_id IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'Списание должно быть привязано к записи';
    END IF;
    IF p_operation_type <> 'consumption' AND p_appointment_id IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'appointment_id допустим только для consumption';
    END IF;
    IF p_lines IS NULL OR jsonb_typeof(p_lines) <> 'array' OR jsonb_array_length(p_lines) = 0 THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'Нужен непустой список материалов';
    END IF;

    INSERT INTO stock_operation(operation_type, appointment_id, actor_id, note)
    VALUES (p_operation_type, p_appointment_id, p_actor_id, p_note)
    RETURNING id INTO op_id;

    FOR line IN
        SELECT (x->>'material_id')::bigint AS material_id,
               (x->>'quantity')::numeric   AS quantity
        FROM jsonb_array_elements(p_lines) AS t(x)
        ORDER BY 1
    LOOP
        IF line.material_id IS NULL OR line.quantity IS NULL
           OR line.quantity <> line.quantity THEN
            RAISE EXCEPTION USING ERRCODE = '23514',
                MESSAGE = 'Строка склада: нужен material_id и quantity';
        END IF;
        IF p_operation_type = 'adjustment' AND line.quantity = 0 THEN
            RAISE EXCEPTION USING ERRCODE = '23514',
                MESSAGE = 'Корректировка не может быть нулевой';
        END IF;
        IF p_operation_type IN ('receipt', 'consumption') AND line.quantity <= 0 THEN
            RAISE EXCEPTION USING ERRCODE = '23514',
                MESSAGE = 'Для прихода/списания quantity должен быть > 0';
        END IF;
        IF NOT EXISTS (SELECT FROM material WHERE id = line.material_id) THEN
            RAISE EXCEPTION USING ERRCODE = '23503',
                MESSAGE = 'Материал отсутствует';
        END IF;

        delta := CASE p_operation_type
            WHEN 'receipt' THEN line.quantity
            WHEN 'consumption' THEN -line.quantity
            ELSE line.quantity
        END;

        INSERT INTO stock_entry(operation_id, material_id, quantity_delta)
        VALUES (op_id, line.material_id, delta);
    END LOOP;

    RETURN op_id;
END;
$$;

CREATE OR REPLACE FUNCTION post_stock_adjustment(
    p_material_id bigint,
    p_quantity_delta numeric,
    p_actor_id bigint DEFAULT NULL,
    p_note text DEFAULT NULL
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    IF p_quantity_delta = 0 OR p_quantity_delta <> p_quantity_delta THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'Корректировка не может быть нулевой';
    END IF;
    RETURN post_stock_operation(
        'adjustment',
        jsonb_build_array(jsonb_build_object(
            'material_id', p_material_id,
            'quantity', p_quantity_delta
        )),
        NULL,
        p_actor_id,
        p_note
    );
END;
$$;

CREATE OR REPLACE FUNCTION complete_appointment(
    p_appointment_id bigint,
    p_actor_id bigint DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    visit appointment%ROWTYPE;
    lines jsonb;
BEGIN
    SELECT * INTO visit FROM appointment WHERE id = p_appointment_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Запись не найдена';
    END IF;
    IF visit.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003',
            MESSAGE = 'Завершить можно только запись со статусом scheduled';
    END IF;

    UPDATE appointment SET status = 'completed' WHERE id = visit.id
    RETURNING * INTO visit;

    INSERT INTO appointment_event(appointment_id, actor_id, event_type, old_data, new_data)
    VALUES (
        visit.id, p_actor_id, 'completed',
        jsonb_build_object('status', 'scheduled'),
        to_jsonb(visit)
    );

    SELECT coalesce(jsonb_agg(jsonb_build_object(
               'material_id', sm.material_id,
               'quantity', sm.quantity
           ) ORDER BY sm.material_id), '[]'::jsonb)
    INTO lines
    FROM service_material sm
    WHERE sm.service_id = visit.service_id;

    IF jsonb_array_length(lines) > 0 THEN
        PERFORM post_stock_operation('consumption', lines, visit.id, p_actor_id,
            format('Списание по записи %s', visit.id));
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION reschedule_appointment(
    p_appointment_id bigint,
    p_new_master_id bigint,
    p_new_starts_at timestamptz,
    p_actor_id bigint DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    visit appointment%ROWTYPE;
    old_row jsonb;
BEGIN
    SELECT * INTO visit FROM appointment WHERE id = p_appointment_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Запись не найдена';
    END IF;
    IF visit.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003',
            MESSAGE = 'Перенос возможен только для scheduled';
    END IF;

    old_row := to_jsonb(visit);

    PERFORM lock_master(LEAST(visit.master_id, p_new_master_id));
    IF visit.master_id <> p_new_master_id THEN
        PERFORM lock_master(GREATEST(visit.master_id, p_new_master_id));
    END IF;

    UPDATE appointment
    SET master_id = p_new_master_id,
        starts_at = p_new_starts_at,
        ends_at   = p_new_starts_at + make_interval(mins => duration_min)
    WHERE id = visit.id
    RETURNING * INTO visit;

    INSERT INTO appointment_event(appointment_id, actor_id, event_type, old_data, new_data)
    VALUES (visit.id, p_actor_id, 'rescheduled', old_row, to_jsonb(visit));
END;
$$;

CREATE OR REPLACE FUNCTION cancel_appointment(
    p_appointment_id bigint,
    p_reason text,
    p_actor_id bigint DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    visit appointment%ROWTYPE;
BEGIN
    SELECT * INTO visit FROM appointment WHERE id = p_appointment_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Запись не найдена';
    END IF;
    IF visit.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003',
            MESSAGE = 'Отменить можно только scheduled';
    END IF;
    IF nullif(btrim(p_reason), '') IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '23514',
            MESSAGE = 'Причина отмены обязательна';
    END IF;

    UPDATE appointment SET status = 'cancelled' WHERE id = visit.id
    RETURNING * INTO visit;

    INSERT INTO appointment_event(appointment_id, actor_id, event_type, reason, old_data, new_data)
    VALUES (
        visit.id, p_actor_id, 'cancelled', p_reason,
        jsonb_build_object('status', 'scheduled'),
        to_jsonb(visit)
    );
END;
$$;

CREATE OR REPLACE FUNCTION mark_no_show(
    p_appointment_id bigint,
    p_actor_id bigint DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    visit appointment%ROWTYPE;
BEGIN
    SELECT * INTO visit FROM appointment WHERE id = p_appointment_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Запись не найдена';
    END IF;
    IF visit.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003',
            MESSAGE = 'Неявку можно поставить только для scheduled';
    END IF;

    UPDATE appointment SET status = 'no_show' WHERE id = visit.id
    RETURNING * INTO visit;

    INSERT INTO appointment_event(appointment_id, actor_id, event_type, old_data, new_data)
    VALUES (
        visit.id, p_actor_id, 'no_show',
        jsonb_build_object('status', 'scheduled'),
        to_jsonb(visit)
    );
END;
$$;

CREATE OR REPLACE FUNCTION get_free_slots(
    p_master_id bigint,
    p_service_id bigint,
    p_date date
) RETURNS TABLE(slot_start timestamptz, slot_end timestamptz)
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    need_min integer;
BEGIN
    SELECT duration_min INTO need_min
    FROM service WHERE id = p_service_id AND is_active;
    IF need_min IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Активная услуга отсутствует';
    END IF;
    IF NOT EXISTS (
        SELECT FROM master_service
        WHERE master_id = p_master_id AND service_id = p_service_id
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'U0002', MESSAGE = 'Услуга не назначена мастеру';
    END IF;

    RETURN QUERY
    WITH work AS (
        SELECT starts_at, ends_at
        FROM work_interval
        WHERE master_id = p_master_id
          AND starts_at::date <= p_date
          AND ends_at::date >= p_date
          AND tstzrange(starts_at, ends_at, '[)') &&
              tstzrange(p_date::timestamptz, (p_date + 1)::timestamptz, '[)')
    ),
    booked AS (
        SELECT starts_at, ends_at
        FROM appointment
        WHERE master_id = p_master_id
          AND status = 'scheduled'
          AND starts_at::date = p_date
    ),
    edges AS (
        SELECT starts_at AS t FROM work
        UNION
        SELECT ends_at FROM work
        UNION
        SELECT starts_at FROM booked
        UNION
        SELECT ends_at FROM booked
    ),
    gaps AS (
        SELECT t AS free_from,
               lead(t) OVER (ORDER BY t) AS free_to
        FROM edges
    )
    SELECT g.free_from, g.free_to
    FROM gaps g
    WHERE g.free_to IS NOT NULL
      AND g.free_from < g.free_to
      AND EXISTS (
          SELECT FROM work w
          WHERE tstzrange(w.starts_at, w.ends_at, '[)')
                @> tstzrange(g.free_from, g.free_to, '[)')
      )
      AND NOT EXISTS (
          SELECT FROM booked b
          WHERE tstzrange(b.starts_at, b.ends_at, '[)')
                && tstzrange(g.free_from, g.free_to, '[)')
      )
      AND EXTRACT(EPOCH FROM (g.free_to - g.free_from)) / 60 >= need_min
    ORDER BY 1;
END;
$$;

-- 3.4 Явный триггер переходов статуса

CREATE OR REPLACE FUNCTION enforce_status_transition()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND OLD.status IS DISTINCT FROM NEW.status THEN
        IF OLD.status <> 'scheduled' THEN
            RAISE EXCEPTION USING ERRCODE = 'U0003',
                MESSAGE = 'Из конечного статуса нельзя перейти в другой';
        END IF;
        IF NEW.status NOT IN ('completed', 'cancelled', 'no_show') THEN
            RAISE EXCEPTION USING ERRCODE = 'U0003',
                MESSAGE = 'Допустимы только completed / cancelled / no_show';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS appointment_status_guard ON appointment;
CREATE TRIGGER appointment_status_guard
    BEFORE UPDATE ON appointment
    FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();

-- 3.5 Аудит

CREATE OR REPLACE FUNCTION write_audit_log()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    actor bigint;
BEGIN
    BEGIN
        actor := nullif(current_setting('app.actor_id', true), '')::bigint;
    EXCEPTION WHEN others THEN
        actor := NULL;
    END;

    IF TG_OP = 'INSERT' THEN
        INSERT INTO audit_log(table_name, operation, actor_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'INSERT', actor, NULL, to_jsonb(NEW));
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO audit_log(table_name, operation, actor_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'UPDATE', actor, to_jsonb(OLD), to_jsonb(NEW));
        RETURN NEW;
    ELSE
        INSERT INTO audit_log(table_name, operation, actor_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'DELETE', actor, to_jsonb(OLD), NULL);
        RETURN OLD;
    END IF;
END;
$$;

DROP TRIGGER IF EXISTS audit_appointment ON appointment;
CREATE TRIGGER audit_appointment
    AFTER INSERT OR UPDATE OR DELETE ON appointment
    FOR EACH ROW EXECUTE FUNCTION write_audit_log();

DROP TRIGGER IF EXISTS audit_service_price ON service_price;
CREATE TRIGGER audit_service_price
    AFTER INSERT OR UPDATE OR DELETE ON service_price
    FOR EACH ROW EXECUTE FUNCTION write_audit_log();

-- Права роли приложения

GRANT SELECT ON v_schedule, v_client_history, mv_service_stats_monthly TO studio_runtime;
GRANT EXECUTE ON FUNCTION
    refresh_service_stats(),
    post_stock_operation(text, jsonb, bigint, bigint, text),
    post_stock_adjustment(bigint, numeric, bigint, text),
    complete_appointment(bigint, bigint),
    reschedule_appointment(bigint, bigint, timestamptz, bigint),
    cancel_appointment(bigint, text, bigint),
    mark_no_show(bigint, bigint),
    get_free_slots(bigint, bigint, date)
TO studio_runtime;
