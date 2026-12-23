---
name: verify-sql-security
description: >-
  Use when modifying tools/db_tools.py, SQL validation rules, DuckDB connection
  settings, or whenever verifying read-only SQL guardrails against specs/evals.md.
---

# Verify SQL Security Guardrails

Runs deterministic checks (`S-01`–`S-15`) against `tools/db_tools.py` without calling the LLM API or touching `.env`.

## Steps

1. **Run the cross-platform verification script** from the repository root (`Adventure-Works-Product-Analyst/`, do not modify `adventureworks.duckdb`):

   ```bash
   python scripts/verify_sql_security.py
   ```

2. **Check code invariants** in `tools/db_tools.py`:
   - `read_only=True` is passed to `duckdb.connect(...)`.
   - `SET enable_external_access = false;` runs immediately on connection setup.
   - `TABLE_NAME_PATTERN` validates table names before `DESCRIBE SELECT * FROM ...`.
   - `FORBIDDEN_SQL_PATTERN` uses regex word boundaries / flexible whitespace checks (blocking newline/tab bypasses such as `DROP\nTABLE` and `COPY\t...`).
   - Output is capped via `df.head(25)`.
3. **Note edge cases:** If testing false positives inside string literals (e.g., `'UPDATE'`) or migrating to Databricks Managed MCP (where Unity Catalog read-only grants enforce the real boundary), document findings in `specs/tools-contract.md` or open a feature spec.
4. **Report results:** Record pass/fail counts in the active feature spec's Verification Log.
