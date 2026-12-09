-- триггер статусов + аудит

-- Зоны ответственности на appointment (оба BEFORE/AFTER, без конфликта логики):
--   appointment_guard (0003 / check_booking):
--     - запрет менять client_id, service_id, agreed_price, duration_min, created_at;
--     - из конечного статуса нельзя менять строку целиком;
--     - перенос (master/starts/ends) только при status = scheduled;
--     - услуга назначена мастеру; запись внутри work_interval; lock_master.
--   appointment_status_guard (участник 2 / enforce_status_transition):
--     - только смена status: scheduled → completed|cancelled|no_show;
--     - из конечных статусов переходы запрещены (U0003).
-- Порядок имён: appointment_guard, затем appointment_status_guard (алфавит PG).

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
