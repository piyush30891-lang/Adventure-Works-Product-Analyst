---
name: evaluate-agent
description: >-
  Use when evaluating the end-to-end AdventureWorks SQL analyst agent answers,
  tool-calling order, grounding, or latency against specs/evals.md.
---

# Evaluate the SQL Analyst Agent

Verifies end-to-end behavior using the canonical prompts in `specs/evals.md`.

## Prerequisites

- `GROQ_API_KEY` must be configured in the environment or Streamlit secrets (never print or commit it).
- `adventureworks.duckdb` must exist at the repository root (or a Databricks Managed MCP Server must be configured).

## Steps

1. **Run deterministic security checks first:** Follow the `verify-sql-security` skill (`S-01`–`S-15`).
2. **Run functional evals (`F-01`–`F-05`)** via `agents/analyst_agent.py` (calling `reset_memory()` between independent cases so prior context does not skew results).
3. **Cross-check numbers against DuckDB directly:** Run equivalent read-only SQL via `run_readonly_sql` and verify the agent's reported figures match without rounding errors or fabricated rows.
4. **Check tool discipline:** Confirm the agent called `list_tables` / `get_table_schema` before guessing column names and did not emit raw unexecuted SQL.
5. **Check UI resilience (`U-01`–`U-04`):** Confirm the >1,000-character guard, missing-key error message, empty result message, and 25-row truncation still hold.
6. **Record results:** Log date, model name (`LLM_MODEL`), pass/fail per eval ID, and any regressions in the active `specs/features/*.md` Verification Log.
