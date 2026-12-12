SET search_path TO studio, public;

-- Зоны ответственности:
-- appointment_guard (0003): снимок сделки, смена, master_service, lock_master.
-- appointment_status_guard (0008): только переходы status.

CREATE OR REPLACE FUNCTION studio.enforce_status_transition()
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

DROP TRIGGER IF EXISTS appointment_status_guard ON studio.appointment;
CREATE TRIGGER appointment_status_guard
    BEFORE UPDATE ON studio.appointment
    FOR EACH ROW EXECUTE FUNCTION studio.enforce_status_transition();

CREATE OR REPLACE FUNCTION studio.write_audit_log()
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
        INSERT INTO studio.audit_log(table_name, operation, actor_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'INSERT', actor, NULL, to_jsonb(NEW));
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO studio.audit_log(table_name, operation, actor_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'UPDATE', actor, to_jsonb(OLD), to_jsonb(NEW));
        RETURN NEW;
    ELSE
        INSERT INTO studio.audit_log(table_name, operation, actor_id, old_data, new_data)
        VALUES (TG_TABLE_NAME, 'DELETE', actor, to_jsonb(OLD), NULL);
        RETURN OLD;
    END IF;
END;
$$;

DROP TRIGGER IF EXISTS audit_appointment ON studio.appointment;
CREATE TRIGGER audit_appointment
    AFTER INSERT OR UPDATE OR DELETE ON studio.appointment
    FOR EACH ROW EXECUTE FUNCTION studio.write_audit_log();

DROP TRIGGER IF EXISTS audit_service_price ON studio.service_price;
CREATE TRIGGER audit_service_price
    AFTER INSERT OR UPDATE OR DELETE ON studio.service_price
    FOR EACH ROW EXECUTE FUNCTION studio.write_audit_log();
