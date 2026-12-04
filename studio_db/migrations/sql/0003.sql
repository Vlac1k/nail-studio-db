-- This module owns shared invariants. Higher-level procedures use these checks.
CREATE FUNCTION lock_master(p_id bigint) RETURNS void
LANGUAGE sql
SET search_path = pg_catalog, studio, pg_temp
AS $$ SELECT FROM studio.master WHERE id = p_id FOR NO KEY UPDATE $$;

CREATE FUNCTION check_booking() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (NEW.client_id, NEW.service_id, NEW.agreed_price, NEW.duration_min, NEW.created_at)
           IS DISTINCT FROM
           (OLD.client_id, OLD.service_id, OLD.agreed_price, OLD.duration_min, OLD.created_at)
           OR (OLD.status <> 'scheduled' AND NEW IS DISTINCT FROM OLD) THEN
            RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Недопустимое изменение записи';
        END IF;
        IF (NEW.master_id, NEW.starts_at, NEW.ends_at)
           IS NOT DISTINCT FROM (OLD.master_id, OLD.starts_at, OLD.ends_at) THEN
            RETURN NEW;
        END IF;
        IF NEW.status <> 'scheduled' THEN
            RAISE EXCEPTION USING ERRCODE = 'U0003', MESSAGE = 'Перенос выполняется отдельно от смены статуса';
        END IF;
        PERFORM lock_master(LEAST(OLD.master_id, NEW.master_id));
        IF OLD.master_id <> NEW.master_id THEN
            PERFORM lock_master(GREATEST(OLD.master_id, NEW.master_id));
        END IF;
    ELSE
        PERFORM lock_master(NEW.master_id);
    END IF;
    IF NEW.starts_at >= NEW.ends_at THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Конец записи должен следовать за началом';
    END IF;
    IF NOT EXISTS (SELECT FROM master_service WHERE master_id = NEW.master_id AND service_id = NEW.service_id) THEN
        RAISE EXCEPTION USING ERRCODE = 'U0002', MESSAGE = 'Услуга не назначена мастеру';
    END IF;
    IF NOT EXISTS (
        SELECT FROM work_interval
        WHERE master_id = NEW.master_id
          AND tstzrange(starts_at, ends_at, '[)') @> tstzrange(NEW.starts_at, NEW.ends_at, '[)')
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'U0001', MESSAGE = 'Запись вне рабочего интервала мастера';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER appointment_guard BEFORE INSERT OR UPDATE ON appointment
FOR EACH ROW EXECUTE FUNCTION check_booking();

CREATE FUNCTION protect_master_schedule() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = pg_catalog, studio, pg_temp
AS $$
BEGIN
    PERFORM lock_master(OLD.master_id);
    IF TG_TABLE_NAME = 'work_interval' THEN
        IF TG_OP = 'UPDATE' AND NEW.master_id <> OLD.master_id THEN
            RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Мастер рабочего интервала фиксируется при создании';
        END IF;
        IF EXISTS (
            SELECT FROM appointment WHERE master_id = OLD.master_id AND status = 'scheduled'
              AND starts_at >= OLD.starts_at AND ends_at <= OLD.ends_at
              AND (TG_OP = 'DELETE' OR NOT (starts_at >= NEW.starts_at AND ends_at <= NEW.ends_at))
        ) THEN
            RAISE EXCEPTION USING ERRCODE = 'U0001', MESSAGE = 'В рабочем интервале есть запланированные записи';
        END IF;
    ELSE
        IF TG_OP = 'UPDATE' THEN
            RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Назначение изменяется удалением и добавлением';
        END IF;
        IF EXISTS (
            SELECT FROM appointment WHERE master_id = OLD.master_id
                AND service_id = OLD.service_id AND status = 'scheduled'
        ) THEN
            RAISE EXCEPTION USING ERRCODE = 'U0002', MESSAGE = 'Есть запланированные записи на услугу мастера';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER work_interval_guard BEFORE UPDATE OR DELETE ON work_interval
FOR EACH ROW EXECUTE FUNCTION protect_master_schedule();
CREATE TRIGGER master_service_guard BEFORE UPDATE OR DELETE ON master_service
FOR EACH ROW EXECUTE FUNCTION protect_master_schedule();

CREATE FUNCTION get_price_at(p_service_id bigint, p_ts timestamptz)
RETURNS numeric LANGUAGE sql STABLE
SET search_path = pg_catalog, studio, pg_temp
AS $$
    SELECT price FROM service_price
    WHERE service_id = p_service_id AND tstzrange(valid_from, valid_to, '[)') @> p_ts
$$;

CREATE FUNCTION set_service_price(p_service_id bigint, p_price numeric, p_valid_from timestamptz)
RETURNS bigint LANGUAGE plpgsql
SECURITY DEFINER SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    previous service_price%ROWTYPE;
    new_id bigint;
BEGIN
    PERFORM FROM service WHERE id = p_service_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Услуга отсутствует';
    END IF;
    SELECT * INTO previous FROM service_price WHERE service_id = p_service_id
        ORDER BY valid_from DESC LIMIT 1;
    IF FOUND THEN
        IF previous.valid_to IS NOT NULL OR p_valid_from <= previous.valid_from THEN
            RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Новая цена должна начинать следующий период';
        END IF;
        UPDATE service_price SET valid_to = p_valid_from WHERE id = previous.id;
    END IF;
    INSERT INTO service_price(service_id, price, valid_from) VALUES (p_service_id, p_price, p_valid_from)
    RETURNING id INTO new_id;
    RETURN new_id;
END;
$$;

CREATE FUNCTION create_appointment(
    p_client_id bigint, p_master_id bigint, p_service_id bigint,
    p_starts_at timestamptz, p_actor_id bigint
) RETURNS bigint LANGUAGE plpgsql
SECURITY DEFINER SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    booking appointment%ROWTYPE;
    minutes integer;
    price_at_booking numeric;
    booked_at timestamptz;
BEGIN
    PERFORM FROM client WHERE id = p_client_id FOR KEY SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Клиент отсутствует';
    END IF;
    PERFORM lock_master(p_master_id);
    PERFORM FROM master WHERE id = p_master_id AND is_active;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Активный мастер отсутствует';
    END IF;
    SELECT duration_min INTO minutes FROM service WHERE id = p_service_id AND is_active FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '23503', MESSAGE = 'Активная услуга отсутствует';
    END IF;
    booked_at := clock_timestamp();
    price_at_booking := get_price_at(p_service_id, booked_at);
    IF price_at_booking IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'U0006', MESSAGE = 'На момент создания записи нет действующей цены';
    END IF;
    INSERT INTO appointment (client_id, master_id, service_id, starts_at, ends_at,
                             agreed_price, duration_min, created_at)
    VALUES (p_client_id, p_master_id, p_service_id, p_starts_at,
            p_starts_at + make_interval(mins => minutes), price_at_booking, minutes, booked_at)
    RETURNING * INTO booking;
    INSERT INTO appointment_event (appointment_id, actor_id, event_type, occurred_at, new_data)
    VALUES (booking.id, p_actor_id, 'created', booked_at, to_jsonb(booking));
    RETURN booking.id;
END;
$$;

CREATE FUNCTION protect_stock_entry() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION USING ERRCODE = 'U0005', MESSAGE = 'Движение исправляется новой корректирующей операцией';
END;
$$;
CREATE TRIGGER stock_entry_immutable BEFORE UPDATE OR DELETE ON stock_entry
FOR EACH ROW EXECUTE FUNCTION protect_stock_entry();

CREATE FUNCTION apply_stock_entry() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    movement record;
BEGIN
    IF EXISTS (
        SELECT FROM new_entries e JOIN stock_operation o ON o.id = e.operation_id
        WHERE (o.operation_type = 'receipt' AND e.quantity_delta < 0)
           OR (o.operation_type = 'consumption' AND e.quantity_delta > 0)
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Знак движения не соответствует операции';
    END IF;
    FOR movement IN
        SELECT material_id, sum(quantity_delta) AS amount FROM new_entries
        GROUP BY material_id ORDER BY material_id
    LOOP
        INSERT INTO stock_balance(material_id) VALUES (movement.material_id) ON CONFLICT DO NOTHING;
        UPDATE stock_balance SET quantity = quantity + movement.amount
        WHERE material_id = movement.material_id AND quantity + movement.amount >= 0;
        IF NOT FOUND THEN
            RAISE EXCEPTION USING ERRCODE = 'U0004', MESSAGE = 'Недостаточно материала';
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;
CREATE TRIGGER stock_entry_balance AFTER INSERT ON stock_entry
REFERENCING NEW TABLE AS new_entries FOR EACH STATEMENT EXECUTE FUNCTION apply_stock_entry();

CREATE FUNCTION apply_review() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    reviewed_master bigint;
    visit_status text;
    count_delta integer := 0;
    rating_delta integer;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.appointment_id <> OLD.appointment_id THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Отзыв привязан к завершённому визиту';
    END IF;
    SELECT master_id, status INTO reviewed_master, visit_status FROM appointment
        WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.appointment_id ELSE NEW.appointment_id END;
    IF visit_status <> 'completed' THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Отзыв доступен после завершения визита';
    END IF;
    IF TG_OP = 'INSERT' THEN
        count_delta := 1;
        rating_delta := NEW.rating;
    ELSIF TG_OP = 'DELETE' THEN
        count_delta := -1;
        rating_delta := -OLD.rating;
    ELSE
        rating_delta := NEW.rating - OLD.rating;
    END IF;
    INSERT INTO master_rating_stats(master_id, reviews_count, rating_sum)
        VALUES (reviewed_master, 0, 0) ON CONFLICT DO NOTHING;
    UPDATE master_rating_stats
    SET reviews_count = reviews_count + count_delta, rating_sum = rating_sum + rating_delta
    WHERE master_id = reviewed_master;
    RETURN NULL;
END;
$$;
CREATE TRIGGER review_stats AFTER INSERT OR UPDATE OR DELETE ON review
FOR EACH ROW EXECUTE FUNCTION apply_review();

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA studio FROM PUBLIC;
GRANT USAGE ON SCHEMA studio, public TO studio_runtime;
GRANT SELECT ON client, master, service, service_price, master_service, work_interval, appointment,
    appointment_event, material, service_material, stock_operation, stock_entry, stock_balance,
    review, master_rating_stats TO studio_runtime;
GRANT SELECT (id, username, password_hash, role, master_id, is_active) ON account TO studio_runtime;
GRANT INSERT, UPDATE ON client, master, service, material TO studio_runtime;
GRANT INSERT, UPDATE, DELETE ON work_interval, review, service_material TO studio_runtime;
GRANT INSERT, DELETE ON master_service TO studio_runtime;
GRANT USAGE ON SEQUENCE client_id_seq, master_id_seq, service_id_seq, material_id_seq,
    work_interval_id_seq, review_id_seq TO studio_runtime;
GRANT EXECUTE ON FUNCTION get_price_at(bigint, timestamptz),
    set_service_price(bigint, numeric, timestamptz),
    create_appointment(bigint, bigint, bigint, timestamptz, bigint) TO studio_runtime;
