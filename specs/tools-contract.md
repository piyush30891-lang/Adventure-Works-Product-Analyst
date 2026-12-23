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
  4. Reject if `FORBIDDEN_SQL_PATTERN` matches the uppercased query: `"Error: Restricted SQL keyword or system function blocked."`
- **Forbidden Keywords & Patterns (`FORBIDDEN_SQL_PATTERN`):**
  - Word-boundary keywords (`\b...\b`, matching regardless of spaces, tabs, or newlines): `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `EXEC`, `EXECUTE`, `MERGE`, `TRUNCATE`, `CREATE`, `GRANT`, `REVOKE`, `ATTACH`, `DETACH`, `COPY`, `EXPORT`, `IMPORT`, `INSTALL`, `LOAD`, `PRAGMA`, `CALL`, `SET`
  - DuckDB Admin / External Prefixes & Functions: `DUCKDB_`, `READ_CSV`, `READ_PARQUET`, `READ_JSON`, `READ_TEXT`, `READ_BLOB`, `GLOB\s*\(`, `GETENV\s*\(`
- **Execution & Returns:**
  - Executes via `_get_conn().execute(raw).df()`.
  - If empty: `"Query executed successfully, but returned 0 rows."`
  - Otherwise: `df.head(25).to_markdown(index=False)` (capped at 25 rows).
  - On exception: `"SQL Execution Error: <error>"`

## Optional Live Backend: Databricks Statement Execution API (`tools/databricks_tools.py`)

When `DATA_BACKEND=databricks`, `agents/analyst_agent.py` imports `list_tables`, `get_table_schema`, and `run_readonly_sql` from `tools/databricks_tools.py` (pure Python stdlib, no `duckdb`/`pandas`/`tabulate` required):

- **Endpoint:** `POST https://<host>/api/2.0/sql/statements` (polls `GET .../statements/<id>` on `PENDING`/`RUNNING`)
- **Auth:** OAuth M2M `grant_type=client_credentials` at `/oidc/v1/token` (default scope `sql:restricted-query`), cached in memory under a lock, refreshed 60s before expiry, retried once on HTTP `401`.
- **Environment / `st.secrets` keys:** `DATABRICKS_HOST` (or `DATABRICKS_WORKSPACE_HOST`), `DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET`, `DATABRICKS_OAUTH_SCOPE`, `DATABRICKS_CATALOG`, `DATABRICKS_SCHEMA`, `DATABRICKS_TABLE`.
- **Table Validation (`get_table_schema`):** Strips quotes/brackets/backticks, normalizes 1-part (`table` → `<catalog>.<schema>.<table>`), 2-part (`schema.table` → `<catalog>.<schema>.<table>`), or 3-part (`catalog.schema.table`), and validates every part against `^[A-Za-z0-9_]+$`.
- **SQL Guardrails:** Shares `validate_readonly_sql()` and `FORBIDDEN_SQL_PATTERN` from `tools/sql_guard.py`. Output capped at 25 rows as Markdown.

## Optional Managed Agents Target: Databricks Managed MCP

When running on Google Cloud's Managed Agents API with Databricks instead of local DuckDB, attach the Databricks Managed MCP Server endpoint configured in [managed_agent/](../managed_agent/README.md):

- **Workspace Host:** `dbc-a6e7b0d5-b3bb.cloud.databricks.com`
- **Target Catalog / Schema / Table:** `retail.bronze.jira_issues_raw`
- **SQL Warehouse MCP:** `https://dbc-a6e7b0d5-b3bb.cloud.databricks.com/api/2.0/mcp/sql`
- **Unity Catalog Functions MCP (optional):** `https://dbc-a6e7b0d5-b3bb.cloud.databricks.com/api/2.0/mcp/functions/retail/bronze`
- **Authentication:** Service Principal **OAuth M2M** (or PAT for testing) stored via the Managed Agents **Credentials API**, scoped with `trusted_domains: ["dbc-a6e7b0d5-b3bb.cloud.databricks.com"]`.
- **Hard Guardrail Boundary:** Enforce read-only access via Unity Catalog grants (`USE CATALOG` on `retail`, `USE SCHEMA` on `retail.bronze`, `SELECT` on `retail.bronze.jira_issues_raw`, and `CAN USE` on the SQL Warehouse).

## Known Guardrail Nuances to Watch

- String literals containing forbidden words (e.g., `'UPDATE'` or `'SET'`) can still trigger false positives because `FORBIDDEN_SQL_PATTERN` inspects the full uppercased SQL string.
- `get_table_schema` uses `dbo.` as fallback when no schema is supplied, whereas exported AdventureWorks tables use `Sales`, `Production`, and `Person`.
- Regex keyword checks are defense-in-depth, not a replacement for database-level read-only permissions (DuckDB `read_only=True` or Unity Catalog grants).
