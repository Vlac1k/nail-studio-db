PostgreSQL: PostgreSQL 16.16 on aarch64-apple-darwin25.6.0, compiled by Apple clang version 17.0.0 (clang-1700.6.4.2), 64-bit
Записей: 100600. shared_buffers: 128MB. Страница: 8192 байт.

| Запрос | План до | План после | мс до | мс после | hit/read до | hit/read после |
|---|---|---|---:|---:|---:|---:|
| Расписание мастера | Sort → Seq Scan | Index Scan · appointment_master_start_idx | 2.947 | 0.004 | 1342/0 | 4/0 |
| История клиента | Limit → Sort → Seq Scan | Limit → Index Scan · appointment_client_start_idx | 2.336 | 0.007 | 1342/0 | 9/0 |
| Выручка по услугам | Aggregate → Seq Scan | Aggregate → Index Only Scan · appointment_completed_start_idx | 4.331 | 0.078 | 1342/0 | 31/0 |
| INSERT 1000 | ModifyTable → Seq Scan | ModifyTable → Seq Scan | 27.827 | 33.181 | 13031/0 | 22147/6 |
| UPDATE 1000 | ModifyTable → Merge Join → Index Scan · appointment_pkey → Sort → Seq Scan | ModifyTable → Merge Join → Index Scan · appointment_pkey → Sort → Seq Scan | 4.691 | 7.812 | 12502/0 | 18335/0 |
