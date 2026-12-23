# AGENTS.md — AdventureWorks SQL Analyst Agent

This repository follows **Spec-Driven Development (SDD)**. Treat the Markdown files in `specs/` as the source of truth before modifying code.

## Non-Negotiable Workflow (SDD)

1. **Specify first:** For any new feature, tool, prompt change, UI flow change, or bug fix affecting behavior, create or update a spec in `specs/features/<feature-name>.md` (copied from [specs/features/_template.md](specs/features/_template.md)) before editing application code.
2. **Keep specs aligned:** If a change alters architecture, tool signatures, security rules, or evaluation cases, update the corresponding spec file in the same change:
   - Core invariants: [specs/constitution.md](specs/constitution.md)
   - System design: [specs/architecture.md](specs/architecture.md)
   - Tool contracts & SQL guardrails: [specs/tools-contract.md](specs/tools-contract.md)
   - Evaluation & security test cases: [specs/evals.md](specs/evals.md)
3. **Implement narrowly:** Only edit files required by the approved spec. Do not refactor unrelated modules or modify `adventureworks.duckdb` unless explicitly specified.
4. **Verify before finishing:** Run the relevant verification checks (especially SQL security checks when touching `tools/db_tools.py` or `agents/analyst_agent.py`) and record results against the spec's acceptance criteria.

## Repository Guardrails

- **Secrets:** Never commit `.env` or hardcode API keys/passwords. Keep the `os.getenv` + `st.secrets` fallback for `GROQ_API_KEY` and `LLM_MODEL` in `agents/analyst_agent.py`.
- **Database safety:** All DuckDB access must remain `read_only=True` with `SET enable_external_access = false;`. Never bypass `TABLE_NAME_PATTERN`, single-statement enforcement, or `FORBIDDEN_SQL_PATTERN` in `tools/sql_guard.py` / `tools/db_tools.py` / `tools/databricks_tools.py`. For Databricks deployments (`DATA_BACKEND=databricks` or Managed Agents MCP), enforce least-privilege read-only Unity Catalog grants + `sql:restricted-query` OAuth M2M (or Credentials API for Managed Agents).
- **Schema discipline:** The analyst agent must discover tables/columns via `list_tables` and `get_table_schema` before executing SQL. Never hardcode fabricated schema results.
- **UI limits:** Preserve the 1,000-character input limit and agent lock concurrency guard in `streamlit_app.py`.
- **Scope:** `web_app.py` and `data/` are local untracked files unless explicitly included in a task. Do not stage or modify them unprompted.

## Available Project Skills

Skills live under `.agents/skills/` and load on demand:

- `adventureworks-analyst` — Runtime analytical workflow for grounded AdventureWorks SQL queries (local DuckDB or optional Databricks Managed MCP).
- `sdd-feature` — End-to-end Specify → Plan → Implement → Verify workflow.
- `add-agent-tool` — Add or modify a read-only tool in `tools/db_tools.py` and `agents/analyst_agent.py`.
- `verify-sql-security` — Run `scripts/verify_sql_security.py` to verify read-only DuckDB enforcement, table regex validation, and SQL keyword/statement blocking.
- `evaluate-agent` — Run functional and security eval cases from `specs/evals.md`.
- `ship-streamlit-release` — Secret hygiene, Docker/Streamlit smoke checks, and PR checklist.

## Managed Agents API Starter

- `managed_agent/` contains example config and registration templates for Google Cloud's Managed Agents API (Antigravity harness) with optional Databricks Managed MCP Server integration.
- `requirements-agent.txt` lists minimal headless tool dependencies (`duckdb`, `pandas`, `tabulate`).

## Branching & Git Conventions

- Never commit directly to `main` unless explicitly instructed.
- Keep commits focused and reference the matching `specs/features/*.md` spec in PR descriptions.
