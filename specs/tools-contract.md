# Tools Contract — `tools/db_tools.py` & `agents/analyst_agent.py`

Authoritative specification for the tools exposed to the LLM. Any tool addition, parameter rename, return-format change, or guardrail adjustment must update this file first.

## Connection & Global Safety Invariants

- Database path: `DB_PATH = "adventureworks.duckdb"`
- Connection mode: `duckdb.connect(database=DB_PATH, read_only=True)`
- External access: `SET enable_external_access = false;` executed immediately on connection creation.
- Shared connection cached in `_SHARED_CON`.

## Tool 1: `list_tables`

- **Parameters:** None (`{}`)
- **Behavior:** Queries `information_schema.tables` excluding schemas `'main'`, `'pg_catalog'`, and `'information_schema'`, ordered by `table_schema, table_name`. Output is cached in `_CACHED_TABLES`.
- **Returns:**
  - Markdown table with column `full_table_name` (e.g., `Sales.SalesOrderHeader`), or
  - `"No tables found."` if empty, or
  - `"Table Discovery Error: <error>"` on exception.

## Tool 2: `get_table_schema`

- **Parameters:**
  - `table_name` (`string`, required): Schema-qualified table name such as `Sales.SalesOrderHeader`.
- **Normalization & Validation:**
  - Strips `"`, `[`, `]`, and surrounding whitespace.
  - Prepends `dbo.` if no `.` is present.
  - Validates against `TABLE_NAME_PATTERN = r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$"`.
- **Behavior:** Runs `DESCRIBE SELECT * FROM <clean_table>;`.
- **Returns:**
  - Markdown table of column names and data types, or
  - `"Schema Error: Invalid table name format. Use schema.table (letters, numbers, underscores only)."` on regex mismatch, or
  - `"Schema Error: <error>"` on exception.

## Tool 3: `run_readonly_sql`

- **Parameters:**
  - `sql_query` (`string`, required): Valid DuckDB `SELECT` or `WITH` (CTE) query referencing `<schema>.<table_name>`.
- **Validation Checks (in order):**
  1. Strip surrounding whitespace and any trailing `;`.
  2. Reject if `";"` remains anywhere in the query: `"Error: Multiple SQL statements are not allowed."`
  3. Uppercase check: must start with `"SELECT"` or `"WITH"`. Otherwise: `"Error: Only read-only SELECT or CTE (WITH) queries are allowed."`
  4. Reject if any entry in `FORBIDDEN_SQL_KEYWORDS` appears in the uppercased query: `"Error: Restricted SQL keyword or system function blocked."`
- **Forbidden Keywords List:**
  - DML/DDL/Auth: `DROP `, `DELETE `, `UPDATE `, `INSERT `, `ALTER `, `EXEC `, `EXECUTE `, `MERGE `, `TRUNCATE `, `CREATE `, `GRANT `, `REVOKE `
  - DuckDB Admin/External: `ATTACH `, `DETACH `, `COPY `, `EXPORT `, `IMPORT `, `INSTALL `, `LOAD `, `PRAGMA`, `CALL `, `SET `, `DUCKDB_`
  - File/Env Functions: `READ_CSV`, `READ_PARQUET`, `READ_JSON`, `READ_TEXT`, `READ_BLOB`, `GLOB(`, `GETENV(`
- **Execution & Returns:**
  - Executes via `_get_conn().execute(raw).df()`.
  - If empty: `"Query executed successfully, but returned 0 rows."`
  - Otherwise: `df.head(25).to_markdown(index=False)` (capped at 25 rows).
  - On exception: `"SQL Execution Error: <error>"`

## Known Guardrail Nuances to Watch

- Keywords with trailing spaces (e.g., `"DROP "`, `"COPY "`, `"CREATE "`) will not match if separated by a newline or tab (e.g., `DROP\nTABLE`). Prefer regex word-boundary checks (`\b...\b`) when hardening in a future spec.
- String literals containing forbidden substrings (e.g., `'UPDATE '` or `'SET '`) can trigger false positives.
- `get_table_schema` uses `dbo.` as fallback when no schema is supplied, whereas exported AdventureWorks tables use `Sales`, `Production`, and `Person`.
