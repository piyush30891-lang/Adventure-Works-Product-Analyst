# Architecture — AdventureWorks SQL Analyst Agent

## System Overview

```mermaid
flowchart LR
    U[User] --> UI["streamlit_app.py (Chat UI, Lock, 1000-char cap)"]
    CLI[Developer CLI] --> AG
    UI --> AG["agents/analyst_agent.py (ReAct Tool-Calling Loop)"]
    AG <--> LLM["OpenAI-Compatible LLM API (Default: Groq)"]
    AG --> T["tools/db_tools.py (Read-Only Guardrails)"]
    T --> DB[("adventureworks.duckdb (Local Snapshot)")]
    MSSQL[("MSSQL AdventureWorks2022 (Offline)")] --> EXP["export_to_duckdb.py"]
    EXP --> DB
```

## Components

| Path | Responsibility | Key Details |
| :--- | :--- | :--- |
| [streamlit_app.py](../streamlit_app.py) | Web chat UI | Caches a `threading.Lock` (`timeout=30`), renders sidebar sample prompts, enforces 1,000-char input limit, stores display history in `st.session_state.messages`, displays elapsed time. |
| [agents/analyst_agent.py](../agents/analyst_agent.py) | ReAct agent & LLM client | Reads `GROQ_API_KEY`, `LLM_BASE_URL` (default Groq), `LLM_MODEL` (default `openai/gpt-oss-20b`), `CLI_PROMPT` with `st.secrets` fallback. Runs up to `max_iterations=8` tool-calling steps at `temperature=0.0`, `max_tokens=1024`, `timeout=30.0`. Also includes an interactive CLI entrypoint. |
| [tools/db_tools.py](../tools/db_tools.py) | Read-only DuckDB layer | Maintains shared read-only DuckDB connection (`_SHARED_CON`) with `enable_external_access = false`, caches `list_tables()` output, validates table names, filters SQL keywords/statements, returns Markdown tables (capped at 25 rows for query output). |
| `adventureworks.duckdb` | Static data snapshot | Self-contained DuckDB file (~12 MB) containing 8 `AdventureWorks2022` tables across `Sales`, `Production`, and `Person`. |
| [export_to_duckdb.py](../export_to_duckdb.py) | Offline snapshot builder | Uses DuckDB community `mssql` extension + env vars (`MSSQL_HOST`, `MSSQL_PORT`, `MSSQL_DB`, `MSSQL_USER`, `MSSQL_PASSWORD`) to refresh `adventureworks.duckdb`. |
| [Dockerfile](../Dockerfile) | Container build | `python:3.11-slim`, installs `requirements.txt`, exposes port `8501`, runs `streamlit_app.py`. |
| [docker-compose.yml](../docker-compose.yml) | Local multi-container stack | Runs `ollama`, `sql-agent` (using `.env`), and Cloudflare `tunnel` (`cloudflared`). |
| [.devcontainer/devcontainer.json](../.devcontainer/devcontainer.json) | Codespaces / Dev Container | Python 3.11 Bookworm image, installs `requirements.txt`, auto-starts Streamlit on port `8501`. |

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

- **Shared global memory:** `conversation_history` in `agents/analyst_agent.py` is a module-level global list shared across all Streamlit users/sessions, and clicking **Clear Chat History** in `streamlit_app.py` clears `st.session_state.messages` without calling `reset_memory()`. See [specs/features/session-scoped-memory.md](features/session-scoped-memory.md).
- **Import-time key check:** `agents/analyst_agent.py` raises `ValueError` at import time if `GROQ_API_KEY` is missing, which prevents importing helper schemas without setting a dummy key.
- **Unbounded history growth:** `conversation_history` grows indefinitely within a process without trimming older turns or tool outputs.
