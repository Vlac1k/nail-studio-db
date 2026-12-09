# Триггеры на `appointment`: зоны ответственности

| Триггер | Откуда | Когда | За что отвечает |
|---------|--------|-------|-----------------|
| `appointment_guard` → `check_booking` | участник 1, `0003` | BEFORE INSERT/UPDATE | снимок сделки (цена/длительность/услуга/клиент), смена и `master_service`, `lock_master`, перенос только из `scheduled` |
| `appointment_status_guard` → `enforce_status_transition` | участник 2 | BEFORE UPDATE | только переходы `status`: `scheduled → completed\|cancelled\|no_show`; из конечных — `U0003` |
| `audit_appointment` → `write_audit_log` | участник 2 | AFTER INSERT/UPDATE/DELETE | запись в `audit_log` |

Конфликта логики нет: статусный триггер не трогает время/мастера; `check_booking` не дублирует матрицу переходов статуса (кроме общего запрета менять конечные строки).
