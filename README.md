# AdventureWorks SQL Analyst Agent

An interactive, read-only SQL analytics agent built with **Streamlit**, **DuckDB**, and the **Groq API**. Ask natural-language questions about the `AdventureWorks2022` dataset and get structured answers backed by live SQL execution.

## Features

- **Conversational Streamlit UI:** Chat-style interface with persistent session history, one-click sample prompts in the sidebar, and Markdown table rendering.
- **ReAct Tool-Calling Agent:** Uses a three-tool loop (`list_tables`, `get_table_schema`, `run_readonly_sql`) to discover schemas, inspect columns, and run analytical queries without guessing column names.
- **Fast, Self-Contained Data Layer:** Queries a lightweight, read-only `adventureworks.duckdb` snapshot directly—no external SQL Server instance required in the cloud.
- **Hardened SQL Execution:**
  - Read-only DuckDB connection (`read_only=True`) with `SET enable_external_access = false;` to block local filesystem and network reads.
  - Regex validation on table names (`^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$`) inside `get_table_schema`.
  - Strict keyword blacklist blocking DDL/DML, `PRAGMA`, `ATTACH`, `COPY`, `DUCKDB_*` system tables, and file-reading functions (`READ_CSV`, `READ_TEXT`, `GLOB`, `GETENV`, etc.).
  - Single-statement enforcement (blocks `;` stacked queries) and a 1,000-character input limit in the UI.
- **Low-Latency Cloud Inference:** Powered by Groq's OpenAI-compatible API endpoint.

## Tech Stack

- **UI:** Streamlit
- **Database:** DuckDB (`adventureworks.duckdb` snapshot of `AdventureWorks2022`)
- **LLM:** Groq API (`openai` Python SDK)
- **Data Handling:** Pandas, Tabulate

## Project Structure

```text
├── agents/
│   └── analyst_agent.py      # ReAct agent loop, Groq client, and tool definitions
├── tools/
│   └── db_tools.py           # Read-only DuckDB connection and SQL security guardrails
├── adventureworks.duckdb     # Static snapshot of core AdventureWorks2022 tables
├── streamlit_app.py          # Streamlit chat interface
├── requirements.txt          # Python dependencies
└── .gitignore                # Excludes .env, caches, and virtual environments
