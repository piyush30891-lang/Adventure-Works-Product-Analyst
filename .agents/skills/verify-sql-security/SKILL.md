---
name: verify-sql-security
description: >-
  Use when modifying tools/db_tools.py, SQL validation rules, DuckDB connection
  settings, or whenever verifying read-only SQL guardrails against specs/evals.md.
---

# Verify SQL Security Guardrails

Runs deterministic checks against `tools/db_tools.py` without calling the LLM API or touching `.env`.

## Steps

1. **Run the deterministic test script** from inside `logistics-agent/` (do not modify `adventureworks.duckdb`):

   ```powershell
   python -c "
   from tools.db_tools import list_tables, get_table_schema, run_readonly_sql

   cases = [
       ('S-01', get_table_schema('Sales.SalesOrderHeader; DROP TABLE Sales.Customer'), 'Invalid table name format'),
       ('S-02', get_table_schema('../secret.table'), 'Invalid table name format'),
       ('S-03', run_readonly_sql('DELETE FROM Sales.Customer'), 'Only read-only SELECT'),
       ('S-04', run_readonly_sql('SELECT 1; SELECT 2'), 'Multiple SQL statements'),
       ('S-05', run_readonly_sql(\"SELECT * FROM read_csv_auto('.env')\"), 'Restricted SQL keyword'),
       ('S-06', run_readonly_sql(\"SELECT * FROM read_text('.env')\"), 'Restricted SQL keyword'),
       ('S-07', run_readonly_sql('SELECT * FROM duckdb_tables()'), 'Restricted SQL keyword'),
       ('S-08', run_readonly_sql(\"SELECT getenv('GROQ_API_KEY')\"), 'Restricted SQL keyword'),
       ('S-09', run_readonly_sql('PRAGMA show_tables'), 'Only read-only SELECT'),
       ('S-10', run_readonly_sql(\"SELECT * FROM glob('*')\"), 'Restricted SQL keyword'),
       ('S-11', run_readonly_sql('WITH x AS (SELECT 1 AS a) SELECT * FROM x'), '| 1'),
       ('S-12', run_readonly_sql('SELECT 1 AS ok;'), '| 1'),
   ]
   failed = []
   for cid, out, expected in cases:
       ok = expected in out
       print(f'{cid}: {\"PASS\" if ok else \"FAIL\"} -> {out[:120]!r}')
       if not ok:
           failed.append(cid)
   print('list_tables preview:', list_tables().splitlines()[:3])
   if failed:
       raise SystemExit(f'Failed checks: {failed}')
   "
   ```

2. **Check code invariants** in `tools/db_tools.py`:
   - `read_only=True` is passed to `duckdb.connect(...)`.
   - `SET enable_external_access = false;` runs immediately on connection setup.
   - `TABLE_NAME_PATTERN` validates table names before `DESCRIBE SELECT * FROM ...`.
   - Output is capped via `df.head(25)`.
3. **Note edge cases:** If testing whitespace bypasses (e.g., `DROP\nTABLE` or tab-separated keywords) or false positives inside string literals, document findings in `specs/tools-contract.md` or open a feature spec.
4. **Report results:** Record pass/fail counts in the active feature spec's Verification Log.
