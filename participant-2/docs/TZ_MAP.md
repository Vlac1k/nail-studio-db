| Требование ТЗ | Где сделано |
|---------------|-------------|
| **3.1** ≥8 аналитических запросов | `sql/queries/01`…`10` |
| **3.1** 2 комплексных отчёта (CTE) | `sql/queries/11_report_weekly_load.sql`, `12_report_material_forecast.sql` |
| **3.2** VIEW `v_schedule` | `sql/views.sql` |
| **3.2** VIEW `v_client_history` | `sql/views.sql` |
| **3.2** MATERIALIZED VIEW + unique index | `sql/views.sql` → `mv_service_stats_monthly` |
| **3.2** `refresh_service_stats` + cron/admin | `sql/views.sql` + `participant-1/.../refresh_service_stats.py` (CONCURRENTLY) |
| **3.3** процедуры | `sql/functions.sql` (`reschedule/complete/cancel/mark_no_show/post_stock_*/get_free_slots`); `create_appointment/get_price_at/set_service_price` — уже в `0003` участника 1 |
| **3.4** триггеры | `sql/triggers_audit.sql` (статусы); остальное (смена, склад, отзывы) — `0003` |
| **3.5** аудит ≥2 сущностей | `sql/triggers_audit.sql` + `docs/audit_demo.sql` |
| **3.6** ERRCODE + «БД vs приложение» | `docs/error_codes.md`, `docs/db_vs_app.md` |
| **3.7** негативные тесты правил | `tests/test_participant2.py` |
| **3.7** ≥3 аналитики на контрольных данных | `test_analytics_control_*` (мини-фикстура, числа вручную) |
| **3.7** аудит + immutable `stock_entry` | `test_complete_success_and_audit`, `test_stock_entry_immutable` |

Сигнатуры для участника 3: `docs/signatures.md`.  
Зоны триггеров: `docs/triggers.md`.
