# Сигнатуры функций и процедур (участник 2)


| Функция | Сигнатура | Возврат |
|---------|-----------|---------|
| `get_price_at` | `(service_id bigint, ts timestamptz)` | `numeric` |
| `set_service_price` | `(service_id bigint, price numeric, valid_from timestamptz)` | `bigint` (id версии) |
| `create_appointment` | `(client_id, master_id, service_id, starts_at, actor_id)` | `bigint` (appointment_id) |
| `lock_master` | `(id bigint)` | `void` |

| Функция | Сигнатура | Возврат |
|---------|-----------|---------|
| `reschedule_appointment` | `(appointment_id, new_master_id, new_starts_at, actor_id)` | `void` |
| `complete_appointment` | `(appointment_id, actor_id)` | `void` |
| `cancel_appointment` | `(appointment_id, reason text, actor_id)` | `void` |
| `mark_no_show` | `(appointment_id, actor_id)` | `void` |
| `post_stock_operation` | `(type text, lines jsonb, appointment_id, actor_id, note)` | `bigint` (operation_id) |
| `post_stock_adjustment` | `(material_id, quantity_delta, actor_id, note)` | `bigint` |
| `get_free_slots` | `(master_id, service_id, date)` | `TABLE(slot_start, slot_end)` |
| `refresh_service_stats` | `()` | `void` |

Формат `lines` для `post_stock_operation`:

```json
[{"material_id": 1, "quantity": 2.5}, {"material_id": 3, "quantity": 1}]
```

- `receipt` / `consumption` — `quantity > 0` (знак выставляет процедура).
- `adjustment` — в `quantity` передаётся signed delta (можно `< 0`).

Для аудита приложение перед операцией может задать:

```sql
SELECT set_config('app.actor_id', '<account_id>', true);
```
