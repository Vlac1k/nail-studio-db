CREATE INDEX appointment_master_start_idx ON appointment (master_id, starts_at, id);
CREATE INDEX appointment_client_start_idx ON appointment (client_id, starts_at DESC, id DESC);
CREATE INDEX appointment_completed_start_idx ON appointment (starts_at) INCLUDE (service_id, agreed_price)
    WHERE status = 'completed';
