# Constitution — AdventureWorks SQL Analyst Agent

Non-negotiable principles for every change in this repository. If a feature spec conflicts with this document, resolve the conflict explicitly here or revise the feature spec before writing code.

## 1. Read-Only & Sandboxed Data Access

- Every analytical query in the default local/Streamlit mode executes against a local DuckDB snapshot (`adventureworks.duckdb`) opened with `read_only=True`.
- External filesystem, network, and extension access must stay disabled via `SET enable_external_access = false;`.
- Only single `SELECT` or `WITH` (CTE) statements are permitted. Stacked queries (`;`) and DDL/DML/admin/file-reading functions are prohibited.
- Table inspection (`get_table_schema`) must validate `<schema>.<table>` against `^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$` before interpolating into `DESCRIBE SELECT * FROM ...`.
- **Optional Databricks targets (`DATA_BACKEND=databricks` or Managed Agents MCP):** When running against Databricks instead of the local DuckDB snapshot, hard read-only isolation must be enforced server-side via Unity Catalog least-privilege grants (`USE CATALOG`, `USE SCHEMA`, `SELECT` on target tables, `CAN USE` on the SQL Warehouse) and a restricted OAuth M2M secret (`sql:restricted-query` for Statement Execution API) on a dedicated Service Principal—never rely solely on prompt or keyword guardrails.

## 2. Grounded Analytical Responses

- The agent must never fabricate numbers, rows, or column names.
- Table discovery (`list_tables`) and schema inspection (`get_table_schema`) precede SQL execution when schema details are not already known in context.
- Every numerical answer must trace back to an executed `run_readonly_sql` tool result.
- SQL output returned to the LLM is capped (currently 25 rows) to protect context limits and latency.

## 3. Secrets & Deployment Safety

- Never commit `.env`, API keys, or database passwords.
- Local runs read environment variables (`GROQ_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `CLI_PROMPT`).
- Cloud runs (Streamlit Community Cloud) must continue falling back to `st.secrets` for `GROQ_API_KEY` and `LLM_MODEL` with a clear configuration error when missing.
- Managed Agents API deployments must store Databricks OAuth M2M or bearer credentials server-side via the **Credentials API** with `trusted_domains` restrictions—never as literal environment variables in the sandbox.

## 4. Simple, Self-Contained Architecture

- Keep the default cloud deployment (Streamlit/Docker) self-contained using `adventureworks.duckdb`—do not introduce a mandatory live MSSQL or Databricks dependency for local/Streamlit runtime queries.
- Use `export_to_duckdb.py` solely as an offline snapshot refresh utility.
- Keep dependencies minimal in `requirements.txt` (UI + agent) and `requirements-agent.txt` (headless DuckDB tools only).

## 5. Spec-Driven Quality Bar

- Behavior changes require a spec in `specs/features/` before implementation.
- Security-sensitive changes (`tools/db_tools.py`, `agents/analyst_agent.py`, `streamlit_app.py` input handling) require verification against [evals.md](evals.md) and the `verify-sql-security` skill.
- Preserve existing UI safety guards: 1,000-character user input cap and concurrency lock (`threading.Lock`) around agent execution.
