# Триггеры на appointment

| Триггер | Миграция | Ответственность |
|---------|----------|-----------------|
| `appointment_guard` | 0003 | снимок сделки, смена, master_service |
| `appointment_status_guard` | 0008 | только `scheduled → completed\|cancelled\|no_show` |
| `audit_appointment` | 0008 | запись в `audit_log` |

Проверки 0003 не удаляются и не ослабляются.
