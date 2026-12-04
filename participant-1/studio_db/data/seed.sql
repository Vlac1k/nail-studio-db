CREATE TEMP TABLE seed_config ON COMMIT DROP AS
SELECT current_setting('studio.seed_name') AS name,
       current_setting('studio.seed_code')::integer AS code,
       current_setting('studio.seed_masters')::integer AS masters,
       current_setting('studio.seed_days')::integer AS days,
       current_setting('studio.seed_anchor')::timestamptz AS anchor;

CREATE TEMP TABLE seed_masters ON COMMIT DROP AS
WITH inserted AS (
    INSERT INTO master(full_name)
    SELECT format('%s · Мастер %s', c.name, lpad(n::text, 4, '0'))
    FROM seed_config c CROSS JOIN LATERAL generate_series(1, c.masters) n ORDER BY n
    RETURNING id, full_name
)
SELECT id, right(full_name, 4)::integer AS n FROM inserted;

CREATE TEMP TABLE seed_clients ON COMMIT DROP AS
WITH inserted AS (
    INSERT INTO client(full_name, phone)
    SELECT format('%s %s', names[1 + abs(hashtext('314159:' || n)::bigint) % 8],
                  lpad(n::text, 5, '0')),
           '+1999' || lpad(c.code::text, 3, '0') || lpad(n::text, 5, '0')
    FROM seed_config c CROSS JOIN LATERAL generate_series(1, c.masters * 10) n
    CROSS JOIN (SELECT ARRAY['Анна','Вера','Дарья','Елена','Ирина','Юлия','Мария','Ольга'] AS names) pool ORDER BY n
    RETURNING id, phone
)
SELECT id, right(phone, 5)::integer AS n FROM inserted;

CREATE TEMP TABLE seed_services ON COMMIT DROP AS
WITH names(n, name, price) AS (
    VALUES (1, 'Маникюр', 1500), (2, 'Педикюр', 2300),
           (3, 'Покрытие', 1850), (4, 'Уход', 1200)
), inserted AS (
    INSERT INTO service(name, duration_min)
    SELECT c.name || ' · ' || s.name, 45 FROM names s CROSS JOIN seed_config c ORDER BY s.n
    RETURNING id, name
)
SELECT i.id, s.n, s.price FROM inserted i CROSS JOIN seed_config c
JOIN names s ON true WHERE i.name = c.name || ' · ' || s.name;

INSERT INTO service_price(service_id, price, valid_from, valid_to)
SELECT s.id, s.price, c.anchor - interval '1 year', c.anchor + interval '4 days'
FROM seed_services s CROSS JOIN seed_config c
UNION ALL
SELECT s.id, s.price + 200, c.anchor + interval '4 days', NULL
FROM seed_services s CROSS JOIN seed_config c;

INSERT INTO master_service(master_id, service_id)
SELECT m.id, s.id FROM seed_masters m CROSS JOIN seed_services s;

INSERT INTO work_interval(master_id, starts_at, ends_at)
SELECT m.id,
       c.anchor + make_interval(days => d) - CASE WHEN d = 0 AND m.n = 1 THEN interval '1 hour' ELSE interval '0' END,
       c.anchor + make_interval(days => d, mins => 450)
FROM seed_masters m CROSS JOIN seed_config c
CROSS JOIN LATERAL generate_series(0, c.days - 1) d;

-- A separate shift reserved for trying the CSV command against the demo fixture.
INSERT INTO work_interval(master_id, starts_at, ends_at)
SELECT m.id, '2030-02-01 09:00+03', '2030-02-01 18:00+03'
FROM seed_masters m CROSS JOIN seed_config c WHERE m.n = 1 AND c.name = 'demo';

CREATE TEMP TABLE seed_appointments ON COMMIT DROP AS
WITH slots AS (
    SELECT cl.id AS client_id, m.id AS master_id, s.id AS service_id, s.price, m.n AS master_no,
           d, slot, c.anchor + make_interval(days => d, mins => slot * 45) AS starts_at,
           CASE WHEN d = 0 AND m.n = 1 AND slot IN (0, 1, 9) THEN 'scheduled'
                WHEN (m.n + d * 3 + slot) % 10 < 6 THEN 'completed'
                WHEN (m.n + d * 3 + slot) % 10 = 6 THEN 'cancelled'
                WHEN (m.n + d * 3 + slot) % 10 = 7 THEN 'no_show'
                ELSE 'scheduled' END AS status,
           c.anchor + interval '4 days' AS price_change
    FROM seed_masters m CROSS JOIN seed_config c
    CROSS JOIN LATERAL generate_series(0, c.days - 1) d
    CROSS JOIN generate_series(0, 9) slot
    JOIN seed_services s ON s.n = 1 + (m.n + slot) % 4
    JOIN seed_clients cl ON cl.n = (m.n - 1) * 10 + slot + 1
), inserted AS (
    INSERT INTO appointment(client_id, master_id, service_id, starts_at, ends_at, agreed_price,
                            duration_min, status, created_at)
    SELECT client_id, master_id, service_id, starts_at, starts_at + interval '45 minutes',
           price + CASE WHEN starts_at - interval '1 day' >= price_change THEN 200 ELSE 0 END,
           45, status, starts_at - interval '1 day'
    FROM slots ORDER BY master_no, d, slot
    RETURNING *
)
SELECT i.*, (s.master_no = 1 AND s.d = 0 AND s.slot = 1) AS moved
FROM inserted i JOIN slots s USING (master_id, starts_at);

INSERT INTO appointment_event(appointment_id, event_type, occurred_at, new_data)
SELECT id, 'created', created_at,
       jsonb_build_object('status', 'scheduled', 'master_id', master_id, 'starts_at',
                          CASE WHEN moved THEN starts_at - interval '105 minutes' ELSE starts_at END)
FROM seed_appointments;

INSERT INTO appointment_event(appointment_id, event_type, occurred_at, old_data, new_data)
SELECT id, 'rescheduled', created_at + interval '20 minutes',
       jsonb_build_object('starts_at', starts_at - interval '105 minutes'),
       jsonb_build_object('starts_at', starts_at)
FROM seed_appointments WHERE moved;

INSERT INTO appointment_event(appointment_id, event_type, occurred_at, reason, old_data, new_data)
SELECT id, status, CASE WHEN status = 'cancelled' THEN starts_at - interval '2 hours' ELSE ends_at END,
       CASE WHEN status = 'cancelled' THEN 'Клиент попросил отменить визит' END,
       jsonb_build_object('status', 'scheduled'), jsonb_build_object('status', status)
FROM seed_appointments WHERE status <> 'scheduled';

CREATE TEMP TABLE seed_materials ON COMMIT DROP AS
WITH inserted AS (
    INSERT INTO material(name, unit)
    SELECT c.name || ' · ' || x.name, x.unit FROM seed_config c
    CROSS JOIN (VALUES ('Салфетка', 'шт.'), ('Средство', 'мл')) x(name, unit)
    RETURNING id, name
)
SELECT id, CASE WHEN name LIKE '% · Салфетка' THEN 1 ELSE 2 END AS n FROM inserted;

INSERT INTO service_material(service_id, material_id, quantity)
SELECT s.id, m.id, 1 FROM seed_services s JOIN seed_materials m ON m.n = 1 + s.n % 2;

WITH receipt AS (
    INSERT INTO stock_operation(operation_type, occurred_at, note)
    SELECT 'receipt', anchor - interval '1 day', name || ' · Начальный запас' FROM seed_config
    RETURNING id
)
INSERT INTO stock_entry(operation_id, material_id, quantity_delta)
SELECT r.id, m.id, count(a.id) + CASE WHEN m.n = 2 THEN 25 ELSE 0 END
FROM receipt r CROSS JOIN seed_materials m
JOIN service_material sm ON sm.material_id = m.id
LEFT JOIN seed_appointments a ON a.service_id = sm.service_id AND a.status = 'completed'
GROUP BY r.id, m.id, m.n
ORDER BY m.id;

WITH consumed AS (
    INSERT INTO stock_operation(operation_type, appointment_id, occurred_at)
    SELECT 'consumption', id, ends_at FROM seed_appointments WHERE status = 'completed'
    RETURNING id, appointment_id
)
INSERT INTO stock_entry(operation_id, material_id, quantity_delta)
SELECT o.id, sm.material_id, -sm.quantity
FROM consumed o JOIN seed_appointments a ON a.id = o.appointment_id
JOIN service_material sm ON sm.service_id = a.service_id
ORDER BY sm.material_id, o.id;

INSERT INTO review(appointment_id, rating, comment, created_at)
SELECT id, (3 + id % 3)::smallint, 'Спасибо за аккуратную работу', ends_at + interval '1 hour'
FROM seed_appointments WHERE status = 'completed' AND id % 12 = 0;

INSERT INTO seed_run(name, appointments)
SELECT name, masters * days * 10 FROM seed_config;
