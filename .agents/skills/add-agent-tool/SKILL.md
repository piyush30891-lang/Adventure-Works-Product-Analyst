---
name: add-agent-tool
description: >-
  Use when adding, modifying, or removing a DuckDB tool exposed to the
  AdventureWorks SQL analyst agent in tools/db_tools.py and
  agents/analyst_agent.py.
---

# Add or Modify an Agent Tool

Use this runbook to keep tool code, LLM schemas, security rules, and specs in sync.

## Steps

1. **Update the contract first:** Edit `specs/tools-contract.md` with the tool's name, parameters, validation rules, return format, error strings, and row caps.
2. **Implement in `tools/db_tools.py`:**
   - Reuse `_get_conn()` so the connection stays `read_only=True` with `SET enable_external_access = false;`.
   - Validate all string inputs used in SQL identifiers against `TABLE_NAME_PATTERN` (or an equally strict regex).
   - Never execute multi-statement SQL or bypass `FORBIDDEN_SQL_PATTERN`.
   - Return bounded Markdown strings (or clear error messages) rather than raw exceptions or huge DataFrames.
3. **Register in `agents/analyst_agent.py`:**
   - Import the function from `tools.db_tools`.
   - Add its OpenAI function-calling definition to `TOOLS_SCHEMA`.
   - Add it to `TOOL_MAP`.
   - Update `SYSTEM_PROMPT` only if the agent needs a new execution rule for calling the tool.
4. **Add evals:** Add at least one positive test and one invalid/adversarial test to `specs/evals.md`.
5. **Verify:** Run the `verify-sql-security` skill checks (`python scripts/verify_sql_security.py`) and confirm `list_tables`, `get_table_schema`, and `run_readonly_sql` still pass `S-01` through `S-15`.
