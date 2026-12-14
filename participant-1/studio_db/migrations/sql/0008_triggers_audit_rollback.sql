SET search_path TO studio, public;

DROP TRIGGER IF EXISTS audit_service_price ON studio.service_price;
DROP TRIGGER IF EXISTS audit_appointment ON studio.appointment;
DROP TRIGGER IF EXISTS appointment_status_guard ON studio.appointment;
DROP FUNCTION IF EXISTS studio.write_audit_log();
DROP FUNCTION IF EXISTS studio.enforce_status_transition();
