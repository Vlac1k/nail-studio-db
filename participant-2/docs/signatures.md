# Сигнатуры

## Из миграции 0006 (участник 3) — не менять

- `create_appointment` — из 0003
- `reschedule_appointment(appointment_id, new_master_id, new_starts_at, actor_id) → bigint`
- `cancel_appointment(appointment_id, reason, actor_id) → bigint`
- `complete_appointment(appointment_id, actor_id) → bigint`
- `mark_no_show(appointment_id, actor_id) → bigint`
- `get_free_slots(master_id, service_id, date) → TABLE(starts_at, ends_at)`
- `post_stock_operation(type, lines jsonb, appointment_id, actor_id, note) → bigint`  
  lines: `[{"material_id":1,"quantity_delta":-2}]`

## Участник 2 (миграции 0007–0009)

- `refresh_service_stats()`
- `report_weekly_master_load(week_from, week_to)`
- `report_material_forecast(lookback_days, horizon_days)`
- триггеры: `enforce_status_transition`, `write_audit_log`
