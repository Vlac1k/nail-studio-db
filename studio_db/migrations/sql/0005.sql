CREATE TABLE seed_run (
    name text PRIMARY KEY,
    appointments integer NOT NULL CHECK (appointments > 0),
    run_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE appointment_import_row (
    batch_id uuid NOT NULL,
    row_no integer NOT NULL CHECK (row_no >= 2),
    fields jsonb NOT NULL CHECK (jsonb_typeof(fields) = 'array'),
    appointment_id bigint REFERENCES appointment(id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    PRIMARY KEY (batch_id, row_no)
);
CREATE TABLE appointment_import_error (
    batch_id uuid NOT NULL,
    row_no integer NOT NULL,
    sqlstate char(5) NOT NULL,
    reason text NOT NULL,
    PRIMARY KEY (batch_id, row_no),
    FOREIGN KEY (batch_id, row_no) REFERENCES appointment_import_row(batch_id, row_no)
        ON DELETE CASCADE ON UPDATE RESTRICT
);

CREATE FUNCTION process_appointment_import(p_batch uuid)
RETURNS TABLE(accepted integer, rejected integer) LANGUAGE plpgsql
SET search_path = pg_catalog, studio, pg_temp
AS $$
DECLARE
    item appointment_import_row%ROWTYPE;
    result_id bigint;
    error_code text;
    error_message text;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(p_batch::text, 89711));
    FOR item IN
        SELECT r.* FROM appointment_import_row r WHERE r.batch_id = p_batch
        AND r.appointment_id IS NULL AND NOT EXISTS (
            SELECT FROM appointment_import_error e WHERE e.batch_id = r.batch_id AND e.row_no = r.row_no
        ) ORDER BY r.row_no
    LOOP
        BEGIN
            IF jsonb_array_length(item.fields) <> 4
               OR item.fields->>0 !~ '^[1-9][0-9]{0,18}$'
               OR item.fields->>1 !~ '^[1-9][0-9]{0,18}$'
               OR item.fields->>2 !~ '^[1-9][0-9]{0,18}$'
               OR item.fields->>3 !~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})$' THEN
                RAISE EXCEPTION USING ERRCODE = '22023',
                    MESSAGE = 'Ожидаются три положительных идентификатора и время ISO 8601 с часовым поясом';
            END IF;
            result_id := create_appointment((item.fields->>0)::bigint, (item.fields->>1)::bigint,
                (item.fields->>2)::bigint, (item.fields->>3)::timestamptz, NULL);
            UPDATE appointment_import_row SET appointment_id = result_id
            WHERE batch_id = p_batch AND row_no = item.row_no;
        EXCEPTION WHEN data_exception OR integrity_constraint_violation
                    OR SQLSTATE 'U0001' OR SQLSTATE 'U0002' OR SQLSTATE 'U0006' THEN
            GET STACKED DIAGNOSTICS error_code = RETURNED_SQLSTATE, error_message = MESSAGE_TEXT;
            INSERT INTO appointment_import_error(batch_id, row_no, sqlstate, reason)
            VALUES (p_batch, item.row_no, error_code, error_message);
        END;
    END LOOP;
    RETURN QUERY SELECT count(r.appointment_id)::integer, count(e.row_no)::integer
    FROM appointment_import_row r LEFT JOIN appointment_import_error e USING (batch_id, row_no)
    WHERE r.batch_id = p_batch;
END;
$$;
REVOKE ALL ON FUNCTION process_appointment_import(uuid) FROM PUBLIC;
