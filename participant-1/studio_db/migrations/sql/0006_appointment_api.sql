-- Бизнес-операции записей. Каждая функция вызывается приложением
-- внутри transaction.atomic() и выполняется атомарно.

CREATE FUNCTION reschedule_appointment(
    p_appointment_id bigint,
    p_new_master_id bigint,
    p_new_starts_at timestamptz,
    p_actor_id bigint
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    old_booking appointment%ROWTYPE;
    new_booking appointment%ROWTYPE;
BEGIN
    SELECT * INTO old_booking
    FROM appointment
    WHERE id = p_appointment_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Запись не найдена';
    END IF;
    IF old_booking.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Перенести можно только запланированную запись';
    END IF;

    -- Блокировки мастеров берутся в едином порядке, чтобы снизить риск deadlock.
    PERFORM lock_master(LEAST(old_booking.master_id, p_new_master_id));
    IF old_booking.master_id <> p_new_master_id THEN
        PERFORM lock_master(GREATEST(old_booking.master_id, p_new_master_id));
    END IF;

    UPDATE appointment
    SET master_id = p_new_master_id,
        starts_at = p_new_starts_at,
        ends_at = p_new_starts_at + make_interval(mins => old_booking.duration_min)
    WHERE id = p_appointment_id
    RETURNING * INTO new_booking;

    INSERT INTO appointment_event(
        appointment_id, actor_id, event_type, occurred_at, old_data, new_data
    ) VALUES (
        p_appointment_id, p_actor_id, 'rescheduled', clock_timestamp(),
        to_jsonb(old_booking), to_jsonb(new_booking)
    );

    RETURN p_appointment_id;
END;
$$;

CREATE FUNCTION cancel_appointment(
    p_appointment_id bigint,
    p_reason text,
    p_actor_id bigint
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    old_booking appointment%ROWTYPE;
    new_booking appointment%ROWTYPE;
BEGIN
    IF nullif(btrim(p_reason), '') IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Укажите причину отмены';
    END IF;

    SELECT * INTO old_booking
    FROM appointment
    WHERE id = p_appointment_id
    FOR UPDATE;

    IF NOT FOUND OR old_booking.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Отменить можно только существующую запланированную запись';
    END IF;

    UPDATE appointment SET status = 'cancelled'
    WHERE id = p_appointment_id
    RETURNING * INTO new_booking;

    INSERT INTO appointment_event(
        appointment_id, actor_id, event_type, occurred_at, reason, old_data, new_data
    ) VALUES (
        p_appointment_id, p_actor_id, 'cancelled', clock_timestamp(), p_reason,
        to_jsonb(old_booking), to_jsonb(new_booking)
    );

    RETURN p_appointment_id;
END;
$$;

CREATE FUNCTION complete_appointment(
    p_appointment_id bigint,
    p_actor_id bigint
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    old_booking appointment%ROWTYPE;
    new_booking appointment%ROWTYPE;
    operation_id bigint;
BEGIN
    SELECT * INTO old_booking
    FROM appointment
    WHERE id = p_appointment_id
    FOR UPDATE;

    IF NOT FOUND OR old_booking.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Завершить можно только существующую запланированную запись';
    END IF;

    UPDATE appointment SET status = 'completed'
    WHERE id = p_appointment_id
    RETURNING * INTO new_booking;

    INSERT INTO stock_operation(operation_type, appointment_id, actor_id, note)
    VALUES ('consumption', p_appointment_id, p_actor_id, 'Списание по завершённому посещению')
    RETURNING id INTO operation_id;

    -- Триггер stock_entry_balance атомарно обновляет остатки.
    -- Если материала не хватает, U0004 откатывает и списание, и статус, и событие.
    INSERT INTO stock_entry(operation_id, material_id, quantity_delta)
    SELECT operation_id, material_id, -quantity
    FROM service_material
    WHERE service_id = old_booking.service_id
    ORDER BY material_id;

    INSERT INTO appointment_event(
        appointment_id, actor_id, event_type, occurred_at, old_data, new_data
    ) VALUES (
        p_appointment_id, p_actor_id, 'completed', clock_timestamp(),
        to_jsonb(old_booking), to_jsonb(new_booking)
    );

    RETURN p_appointment_id;
END;
$$;

CREATE FUNCTION mark_no_show(
    p_appointment_id bigint,
    p_actor_id bigint
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    old_booking appointment%ROWTYPE;
    new_booking appointment%ROWTYPE;
BEGIN
    SELECT * INTO old_booking
    FROM appointment
    WHERE id = p_appointment_id
    FOR UPDATE;

    IF NOT FOUND OR old_booking.status <> 'scheduled' THEN
        RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Неявку можно отметить только для запланированной записи';
    END IF;

    UPDATE appointment SET status = 'no_show'
    WHERE id = p_appointment_id
    RETURNING * INTO new_booking;

    INSERT INTO appointment_event(
        appointment_id, actor_id, event_type, occurred_at, old_data, new_data
    ) VALUES (
        p_appointment_id, p_actor_id, 'no_show', clock_timestamp(),
        to_jsonb(old_booking), to_jsonb(new_booking)
    );

    RETURN p_appointment_id;
END;
$$;

CREATE FUNCTION get_free_slots(
    p_master_id bigint,
    p_service_id bigint,
    p_date date
) RETURNS TABLE(starts_at timestamptz, ends_at timestamptz)
LANGUAGE sql
STABLE
SET search_path = pg_catalog, studio, pg_temp
AS $$
    WITH requested AS (
        SELECT s.duration_min,
               p_date::timestamp AT TIME ZONE 'Europe/Moscow' AS day_start,
               (p_date + 1)::timestamp AT TIME ZONE 'Europe/Moscow' AS day_end
        FROM service s
        JOIN master m ON m.id = p_master_id AND m.is_active
        JOIN master_service ms ON ms.master_id = m.id AND ms.service_id = s.id
        WHERE s.id = p_service_id AND s.is_active
    ), candidates AS (
        SELECT gs.slot_start,
               gs.slot_start + make_interval(mins => r.duration_min) AS slot_end
        FROM requested r
        JOIN work_interval w ON w.master_id = p_master_id
        CROSS JOIN LATERAL generate_series(
            GREATEST(w.starts_at, r.day_start),
            LEAST(w.ends_at, r.day_end) - make_interval(mins => r.duration_min),
            interval '15 minutes'
        ) AS gs(slot_start)
    )
    SELECT c.slot_start, c.slot_end
    FROM candidates c
    WHERE NOT EXISTS (
        SELECT 1
        FROM appointment a
        WHERE a.status = 'scheduled'
          AND a.master_id = p_master_id
          AND tstzrange(a.starts_at, a.ends_at, '[)') &&
              tstzrange(c.slot_start, c.slot_end, '[)')
    )
    ORDER BY c.slot_start;
$$;

CREATE FUNCTION post_stock_operation(
    p_operation_type text,
    p_lines jsonb,
    p_appointment_id bigint,
    p_actor_id bigint,
    p_note text
) RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    new_operation_id bigint;
    booking_status text;
BEGIN
    IF p_operation_type IS NULL
       OR p_operation_type NOT IN ('receipt', 'consumption', 'adjustment') THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Неизвестный тип складской операции';
    END IF;
    IF p_lines IS NULL OR jsonb_typeof(p_lines) <> 'array' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Движения должны быть переданы массивом';
    END IF;
    IF jsonb_array_length(p_lines) = 0 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Операция должна содержать хотя бы одно движение';
    END IF;
    IF (p_operation_type = 'consumption') <> (p_appointment_id IS NOT NULL) THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Списание должно быть связано с записью';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_lines) AS x(material_id bigint, quantity_delta numeric)
        WHERE x.material_id IS NULL
           OR x.quantity_delta IS NULL
           OR x.quantity_delta = 0
           OR x.quantity_delta = 'NaN'::numeric
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Некорректное движение материала';
    END IF;

    IF p_operation_type = 'receipt' AND EXISTS (
        SELECT 1 FROM jsonb_to_recordset(p_lines) AS x(material_id bigint, quantity_delta numeric)
        WHERE x.quantity_delta <= 0
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Поступление должно иметь положительное количество';
    END IF;
    IF p_operation_type = 'consumption' AND EXISTS (
        SELECT 1 FROM jsonb_to_recordset(p_lines) AS x(material_id bigint, quantity_delta numeric)
        WHERE x.quantity_delta >= 0
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Списание должно иметь отрицательное количество';
    END IF;
    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_lines) AS x(material_id bigint, quantity_delta numeric)
        GROUP BY x.material_id
        HAVING sum(x.quantity_delta) = 0
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Суммарное движение материала не должно быть нулевым';
    END IF;

    IF p_operation_type = 'consumption' THEN
        SELECT status INTO booking_status
        FROM appointment
        WHERE id = p_appointment_id
        FOR UPDATE;
        IF NOT FOUND OR booking_status <> 'scheduled' THEN
            RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Списание доступно только для запланированной записи';
        END IF;
    END IF;

    INSERT INTO stock_operation(operation_type, appointment_id, actor_id, note)
    VALUES (p_operation_type, p_appointment_id, p_actor_id, p_note)
    RETURNING id INTO new_operation_id;

    INSERT INTO stock_entry(operation_id, material_id, quantity_delta)
    SELECT new_operation_id, x.material_id, sum(x.quantity_delta)
    FROM jsonb_to_recordset(p_lines) AS x(material_id bigint, quantity_delta numeric)
    GROUP BY x.material_id
    ORDER BY x.material_id;

    RETURN new_operation_id;
EXCEPTION
    WHEN invalid_text_representation OR numeric_value_out_of_range THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Некорректный формат данных движения материала';
END;
$$;

REVOKE ALL ON FUNCTION reschedule_appointment(bigint, bigint, timestamptz, bigint) FROM PUBLIC;
REVOKE ALL ON FUNCTION cancel_appointment(bigint, text, bigint) FROM PUBLIC;
REVOKE ALL ON FUNCTION complete_appointment(bigint, bigint) FROM PUBLIC;
REVOKE ALL ON FUNCTION mark_no_show(bigint, bigint) FROM PUBLIC;
REVOKE ALL ON FUNCTION get_free_slots(bigint, bigint, date) FROM PUBLIC;
REVOKE ALL ON FUNCTION post_stock_operation(text, jsonb, bigint, bigint, text) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION reschedule_appointment(bigint, bigint, timestamptz, bigint),
    cancel_appointment(bigint, text, bigint),
    complete_appointment(bigint, bigint),
    mark_no_show(bigint, bigint),
    get_free_slots(bigint, bigint, date),
    post_stock_operation(text, jsonb, bigint, bigint, text)
TO studio_runtime;
