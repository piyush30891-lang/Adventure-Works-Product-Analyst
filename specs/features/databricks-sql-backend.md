# Feature Spec: Databricks Statement Execution API Backend for Groq Agent

- **Status:** Verified (offline tests passed; live Groq E2E ready)
- **Owner:** piyush30891-lang
- **Branch:** `rel_Antigravity_30-12`
- **Related Specs:** [constitution.md](../constitution.md), [architecture.md](../architecture.md), [tools-contract.md](../tools-contract.md), [evals.md](../evals.md)

## 1. Problem / Goal

The user is running the existing **Groq (`GROQ_API_KEY`) + Streamlit** agent and does not have a Gemini API key yet. Meanwhile, their Databricks Service Principal (`sql:restricted-query` OAuth M2M secret) is already verified against `https://dbc-a6e7b0d5-b3bb.cloud.databricks.com` and read-only Unity Catalog table `retail.bronze.jira_issues_raw` via `POST /api/2.0/sql/statements`.

Goal: Add an opt-in `DATA_BACKEND=databricks` mode to the existing Groq/Streamlit/CLI agent using pure Python stdlib (`urllib`), automatic OAuth M2M token refresh, and shared SQL read-only guardrails—keeping local DuckDB (`DATA_BACKEND=duckdb`) as the default.

## 2. Non-Goals

- Removing or altering local DuckDB (`adventureworks.duckdb`) default behavior.
- Adding heavy external dependencies (no `databricks-sql-connector` or `requests` required).
- Implementing [session-scoped-memory.md](session-scoped-memory.md) (separate spec).
- Committing `.env`, Client IDs, Client Secrets, or Warehouse IDs.

## 3. Requirements

- [x] R1: `DATA_BACKEND=duckdb` (default) continues to behave identically using `tools/db_tools.py` and `adventureworks.duckdb`.
- [x] R2: `DATA_BACKEND=databricks` routes `list_tables`, `get_table_schema`, and `run_readonly_sql` to `tools/databricks_tools.py` using Databricks Statement Execution API 2.0 (`POST /api/2.0/sql/statements`) without requiring `duckdb`, `pandas`, or `tabulate` to be installed.
- [x] R3: OAuth M2M (`grant_type=client_credentials`, default scope `sql:restricted-query`) caches tokens in memory under a `threading.Lock`, refreshes 60 seconds before expiry, and retries once on HTTP `401`.
- [x] R4: Secrets (`DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET`, `DATABRICKS_WAREHOUSE_ID`, `DATA_BACKEND`) are read from environment variables with `st.secrets` fallback and never logged or echoed in errors.
- [x] R5: Shared pure-stdlib SQL guardrail module (`tools/sql_guard.py`) enforces single `SELECT`/`WITH` statements and `FORBIDDEN_SQL_PATTERN` consistently across both DuckDB and Databricks backends.
- [x] R6: Databricks `get_table_schema` validates 1-, 2-, or 3-part table identifiers strictly against `^[A-Za-z0-9_]+$` segments and normalizes to `<catalog>.<schema>.<table>` (default `retail.bronze.jira_issues_raw`).
- [x] R7: Handle `PENDING`/`RUNNING` Statement Execution states via bounded polling and cap Markdown output at 25 rows.
- [x] R8: Update `streamlit_app.py` sidebar/welcome text and sample prompts dynamically when `DATA_BACKEND=databricks`, preserving the 1,000-character limit and concurrency lock.
- [x] R9: Provide `.env.example` documenting all required/optional variables with placeholders only.
- [x] R10: Add a live **Data Source** sidebar switcher (`DuckDB` ↔ `Databricks`) in `streamlit_app.py` with per-backend chat history and clean agent memory reset on switch/clear.

## 4. Technical Design

- `tools/sql_guard.py` (new, pure stdlib): `FORBIDDEN_SQL_PATTERN`, `validate_readonly_sql(sql_query)`, `format_markdown_table(columns, rows, max_rows=25)`.
- `tools/db_tools.py`: reuse `FORBIDDEN_SQL_PATTERN` and `validate_readonly_sql` from `tools.sql_guard` while keeping DuckDB behavior unchanged.
- `tools/databricks_tools.py` (new, pure stdlib): OAuth M2M token cache/refresh, `POST /api/2.0/sql/statements` + polling, `list_tables()`, `get_table_schema(table_name)`, `run_readonly_sql(sql_query)`.
- `agents/analyst_agent.py`: lazy backend selection (`duckdb` vs `databricks`), dynamic `SYSTEM_PROMPT`, tool descriptions, and backend-aware tool imports.
- `streamlit_app.py`: backend-aware caption, welcome text, and sample prompts (keeping lock & 1,000-char cap intact).
- `.env.example` (new): placeholder template for Groq + Databricks settings.
- `scripts/verify_databricks_tools.py` (new): offline mocked stdlib test suite verifying OAuth caching/refresh, `401` retry, polling, 3-part table validation, SQL guardrails, and backend routing.

## 5. Implementation Tasks

1. [x] Draft `specs/features/databricks-sql-backend.md`.
2. [x] Update `specs/constitution.md`, `specs/architecture.md`, `specs/tools-contract.md`, `specs/evals.md`, and `AGENTS.md`.
3. [x] Add `tools/sql_guard.py` and `tools/databricks_tools.py`; reuse `tools/sql_guard.py` in `tools/db_tools.py`.
4. [x] Update `agents/analyst_agent.py` and `streamlit_app.py` for `DATA_BACKEND` switching.
5. [x] Add `.env.example` and `scripts/verify_databricks_tools.py`.
6. [x] Run verification checks and record results below.

## 6. Test Plan & Acceptance Criteria

- [x] `python -m py_compile` passes on all modified/added Python files.
- [x] `scripts/verify_databricks_tools.py` passes all checks offline (no secrets/network needed).
- [x] `scripts/verify_sql_security.py` passes `S-01`–`S-15` (via in-memory `duckdb` stub).
- [x] Zero real secrets or credentials in `git diff`.

## 7. Verification Log

| Date | Check | Result | Notes |
| :--- | :--- | :--- | :--- |
| 2026-12-23 | `python -m py_compile` (all 9 `.py` files) | Pass | Clean syntax |
| 2026-12-23 | `scripts/verify_databricks_tools.py` (`S-16`–`S-19`) | Pass | Verified 3-part validation, SQL guardrails, HTTPS host check, `401` retry-once, `PENDING`→`SUCCEEDED` polling, OAuth cache reuse, secret non-leakage, and `DATA_BACKEND=databricks` routing |
| 2026-12-23 | `scripts/verify_sql_security.py` (`S-01`–`S-15`) | Pass (stub) | 15/15 passed using in-memory `duckdb` stub |
| 2026-12-23 | Default `DATA_BACKEND=duckdb` & `U-02` | Pass (stub) | Backward compatibility preserved; `ask_agent()` raises clear `GROQ_API_KEY` error |
| 2026-12-23 | Live sidebar switcher (`duckdb` ↔ `databricks`) | Pass | Verified `py_compile`, `get_backend_summary` / `reset_memory` switching both ways, invalid backend error, 1,000-char limit, and lock preserved |
