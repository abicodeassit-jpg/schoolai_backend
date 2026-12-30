# Master module setup

The module is disabled until configured. Verify the existing schema with a read-only database account first:

```sql
SELECT table_name, column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'ui_agent'
  AND table_name IN ('screen_master','student_master','employee_master')
ORDER BY table_name, ordinal_position;
```

Set `MASTER_DATABASE_URL` to the server-side PostgreSQL connection string, `MASTER_ADMIN_USERNAME` to the authorized demo login, `MASTER_SCOPE_ID` to the school's identifier, and `MASTER_ALLOWED_ROUTES` to `/students,/employees`. Use a strong unique `JWT_SECRET` and replace the default demo password before enabling access. The demo login grants access to one configured school only.

Set `MASTER_SCHEMA_MAP` to JSON mapping logical fields to the actual column names. The following is an example only. Verify every column, the scope field and ID defaults against the existing schema first.

```json
{"screen_master":{"id":"screen_id","name":"screen_name","route":"route","active":"is_active"},"student_master":{"id":"student_id","student_name":"student_name","age":"age","class_name":"class_name","scope":"school_id"},"employee_master":{"id":"employee_id","employee_name":"employee_name","department":"department","designation":"designation","scope":"school_id"}}
```

The screen route values must be `/students` and `/employees` and the active column must be boolean. The API checks mapped columns on each connection and rejects mismatches. The database must supply IDs on insert. No schema changes are performed. Use a database role restricted to these tables and required operations. Multiuser roles and per-user school membership require a real identity provider or user membership table before enabling broader access.
