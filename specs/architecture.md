# Architecture — AdventureWorks SQL Analyst Agent

## System Overview

```mermaid
flowchart LR
    U[User] --> UI["streamlit_app.py (Chat UI, Lock, 1000-char cap)"]
    CLI[Developer CLI] --> AG
    UI --> AG["agents/analyst_agent.py (ReAct Tool-Calling Loop)"]
    AG <--> LLM["OpenAI-Compatible LLM API (Default: Groq)"]
    AG --> T["tools/db_tools.py (DuckDB Read-Only Guardrails)"]
    AG -. "DATA_BACKEND=databricks" .-> DBT["tools/databricks_tools.py (Statement Execution API + OAuth M2M)"]
    DBT -. "sql:restricted-query" .-> UC
    T --> DB[("adventureworks.duckdb (Local Snapshot)")]
    MSSQL[("MSSQL AdventureWorks2022 (Offline)")] --> EXP["export_to_duckdb.py"]
    EXP --> DB

    MA["Managed Agents API (Antigravity Harness)"] -. "optional MCP" .-> DBMCP["Databricks Managed MCP (/api/2.0/mcp/sql)"]
    DBMCP -. "OAuth M2M (Credentials API)" .-> UC[("Databricks UC: retail.bronze.jira_issues_raw")]
```

## Components

| Path | Responsibility | Key Details |
| :--- | :--- | :--- |
| [streamlit_app.py](../streamlit_app.py) | Web chat UI | Caches a `threading.Lock` (`timeout=30`), provides a live sidebar **Data Source** switcher (`DuckDB` ↔ `Databricks`), keeps per-backend display history in `st.session_state.messages_by_backend`, resets agent memory on switch/clear, enforces 1,000-char input limit, and displays elapsed time. |
| [agents/analyst_agent.py](../agents/analyst_agent.py) | ReAct agent & LLM client | Reads `GROQ_API_KEY`, `LLM_BASE_URL` (default Groq), `LLM_MODEL` (default `openai/gpt-oss-20b`), `CLI_PROMPT` with `st.secrets` fallback. Runs up to `max_iterations=8` tool-calling steps at `temperature=0.0`, `max_tokens=1024`, `timeout=30.0`. Also includes an interactive CLI entrypoint. |
| [tools/db_tools.py](../tools/db_tools.py) | Read-only DuckDB layer | Maintains shared read-only DuckDB connection (`_SHARED_CON`) with `enable_external_access = false`, caches `list_tables()` output, validates table names, filters SQL keywords/statements, returns Markdown tables (capped at 25 rows for query output). |
| `adventureworks.duckdb` | Static data snapshot | Self-contained DuckDB file (~12 MB) containing 8 `AdventureWorks2022` tables across `Sales`, `Production`, and `Person`. |
| [export_to_duckdb.py](../export_to_duckdb.py) | Offline snapshot builder | Uses DuckDB community `mssql` extension + env vars (`MSSQL_HOST`, `MSSQL_PORT`, `MSSQL_DB`, `MSSQL_USER`, `MSSQL_PASSWORD`) to refresh `adventureworks.duckdb`. |
| [Dockerfile](../Dockerfile) | Container build | `python:3.11-slim`, installs `requirements.txt`, exposes port `8501`, runs `streamlit_app.py`. |
| [docker-compose.yml](../docker-compose.yml) | Local multi-container stack | Runs `ollama`, `sql-agent` (using `.env`), and Cloudflare `tunnel` (`cloudflared`). |
| [.devcontainer/devcontainer.json](../.devcontainer/devcontainer.json) | Codespaces / Dev Container | Python 3.11 Bookworm image, installs `requirements.txt`, auto-starts Streamlit on port `8501`. |
| [scripts/verify_sql_security.py](../scripts/verify_sql_security.py) | Cross-platform security verifier | Runs deterministic checks `S-01`–`S-15` against `tools/db_tools.py` on Linux, macOS, or Windows without calling the LLM API. |
| [tools/sql_guard.py](../tools/sql_guard.py) | Shared SQL guardrails | Pure-stdlib `FORBIDDEN_SQL_PATTERN`, single-statement `SELECT`/`WITH` validation, and Markdown table formatter shared by DuckDB and Databricks tool modules. |
| [tools/databricks_tools.py](../tools/databricks_tools.py) | Optional Databricks REST layer | Pure-stdlib Databricks Statement Execution API 2.0 client with `sql:restricted-query` OAuth M2M token caching, auto-refresh, bounded polling, and 3-part Unity Catalog table validation (`retail.bronze.jira_issues_raw`). |
| [scripts/verify_databricks_tools.py](../scripts/verify_databricks_tools.py) | Databricks tool verifier | Offline mocked test runner verifying OAuth refresh, `401` retry, polling, 3-part table validation, and SQL guardrails. |
| [.env.example](../.env.example) | Env config template | Placeholder template for Groq + Databricks runtime variables (never commit real `.env`). |
| [requirements-agent.txt](../requirements-agent.txt) | Headless tool deps | Minimal dependencies (`duckdb`, `pandas`, `tabulate`) for running `tools/db_tools.py` without `streamlit` or `openai`. |
| [managed_agent/](../managed_agent/README.md) | Managed Agents API starter | Templates for registering the agent via the Agents/Interactions API and optionally connecting a Databricks Managed MCP Server via the Credentials API. |

## Exported Database Tables

From `export_to_duckdb.py`:

- `Sales.SalesOrderHeader`
- `Sales.SalesOrderDetail`
- `Sales.SalesTerritory`
- `Sales.Customer`
- `Production.Product`
- `Production.ProductSubcategory`
- `Production.ProductCategory`
- `Person.Person`

## Runtime Configuration

| Variable | Default | Sources |
| :--- | :--- | :--- |
| `GROQ_API_KEY` | *(required)* | Env var, then `st.secrets` |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` | Env var |
| `LLM_MODEL` | `openai/gpt-oss-20b` | Env var, then `st.secrets` |
| `CLI_PROMPT` | `Ask an AdventureWorks question > ` | Env var |

## Known Architectural Risks / Tech Debt

- **Shared global memory:** `conversation_history` in `agents/analyst_agent.py` is a module-level global list shared across all Streamlit users/sessions, and clicking **Clear Chat History** in `streamlit_app.py` clears `st.session_state.messages` without calling `reset_memory()`. See [specs/features/session-scoped-memory.md](features/session-scoped-memory.md). *(Managed Agents API isolates sessions server-side automatically.)*
- **Unbounded history growth:** `conversation_history` grows indefinitely within a process without trimming older turns or tool outputs.
- **Sandbox isolation for DuckDB:** If `adventureworks.duckdb` is mounted inside a Managed Agents Linux sandbox with bash enabled, `tools/db_tools.py` guardrails are only soft/instruction-enforced. Prefer **Databricks Managed MCP** (with Unity Catalog read-only grants) or an external MCP server for hard enforcement.
