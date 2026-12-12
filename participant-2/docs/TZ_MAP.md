# ТЗ → где в общей ветке

| Требование | Миграция / файл |
|------------|-----------------|
| 3.1 запросы | `participant-2/sql/queries/` |
| 3.1 отчёты API | `0009` → `report_weekly_master_load`, `report_material_forecast` |
| 3.2 VIEW / MV | `0007_views.sql` |
| 3.2 refresh | функция в `0007` + `manage.py refresh_service_stats` |
| 3.3 процедуры записей/склада | **0006** (участник 3), без дубля |
| 3.4–3.5 статусы и аудит | `0008_triggers_audit.sql` |
| 3.6 коды / БД vs app | `docs/error_codes.md`, `docs/db_vs_app.md` |
| 3.7 тесты | `participant-1/tests/test_participant2.py` |
