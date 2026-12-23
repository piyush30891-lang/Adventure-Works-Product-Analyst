import json
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def _read_setting(name: str, default: str = "") -> str:
    value = os.getenv(name, "").strip()
    if value:
        return value
    try:
        import streamlit as st
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default.strip()


def get_data_backend() -> str:
    """Return active data backend: 'duckdb' (default) or 'databricks'."""
    backend = _read_setting("DATA_BACKEND", "duckdb").lower()
    if backend not in {"duckdb", "databricks"}:
        raise ValueError(
            f"Unsupported DATA_BACKEND={backend!r}. Use 'duckdb' or 'databricks'."
        )
    return backend


DATA_BACKEND = get_data_backend()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").strip()
MODEL_NAME = os.getenv("LLM_MODEL", "openai/gpt-oss-20b").strip()
CLI_PROMPT = os.getenv("CLI_PROMPT", "Ask a question > ")

_CLIENT = None


def _get_runtime_client() -> tuple[object, str]:
    """Lazily resolve GROQ_API_KEY/LLM_MODEL and construct the OpenAI client."""
    global GROQ_API_KEY, MODEL_NAME, _CLIENT

    if _CLIENT is not None:
        return _CLIENT, MODEL_NAME

    api_key = _read_setting("GROQ_API_KEY", GROQ_API_KEY)
    model_name = _read_setting("LLM_MODEL", MODEL_NAME)
    base_url = _read_setting("LLM_BASE_URL", LLM_BASE_URL)

    if not api_key:
        raise ValueError(
            'GROQ_API_KEY is missing. Add GROQ_API_KEY = "gsk_..." in Streamlit Cloud -> Settings -> Secrets and reboot the app.'
        )

    from openai import OpenAI

    GROQ_API_KEY = api_key
    MODEL_NAME = model_name
    _CLIENT = OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=30.0,
    )
    return _CLIENT, MODEL_NAME


def _build_duckdb_config() -> tuple[str, list[dict], dict, str]:
    from tools.db_tools import DB_PATH as DUCKDB_PATH, get_table_schema, list_tables, run_readonly_sql

    tools_schema = [
        {
            "type": "function",
            "function": {
                "name": "list_tables",
                "description": "List all schemas and tables in AdventureWorks (e.g., Sales.SalesOrderHeader, Production.Product). Call this first when you do not know which table holds the data.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_table_schema",
                "description": "Get exact column names and data types for a schema-qualified table (e.g., Sales.SalesOrderHeader).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table_name": {
                            "type": "string",
                            "description": "Schema and table name, such as Sales.SalesOrderHeader or Production.Product",
                        }
                    },
                    "required": ["table_name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_readonly_sql",
                "description": "Execute a DuckDB SELECT query against <schema>.<table_name> and return real rows. Always call this tool rather than writing SQL in your text reply.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sql_query": {
                            "type": "string",
                            "description": "Valid DuckDB SELECT SQL query referencing <schema>.<table_name>",
                        }
                    },
                    "required": ["sql_query"],
                },
            },
        },
    ]
    tool_map = {
        "list_tables": list_tables,
        "get_table_schema": get_table_schema,
        "run_readonly_sql": run_readonly_sql,
    }
    system_prompt = """You are a Product Data Analyst.
Mission: Product Data Analyst for AdventureWorks. Answer questions about the dataset using SQL queries executed via the provided tools. Do not make up data or guess column names.

Strict Execution Rules:
1. Call `list_tables` first if you do not yet know the exact schema and table name (e.g., Sales.SalesOrderHeader, Production.Product).
2. Call `get_table_schema` on relevant tables before writing SQL. Never guess column names.
3. Reference tables in SQL as `<schema>.<table_name>` (for example: `Sales.SalesOrderHeader`) and wrap column names in double quotes. Do NOT use a `target_db.` prefix.
4. NEVER print raw SQL without executing it via `run_readonly_sql` first.
5. Base every number strictly on SQL results and keep answers concise and structured.
"""
    return system_prompt, tools_schema, tool_map, DUCKDB_PATH


def _build_databricks_config() -> tuple[str, list[dict], dict, str]:
    from tools.databricks_tools import (
        get_table_schema,
        get_target_config,
        list_tables,
        run_readonly_sql,
    )

    cfg = get_target_config()
    namespace = f"{cfg['catalog']}.{cfg['schema']}"
    target_table = f"{namespace}.{cfg['table']}" if cfg["table"] else namespace

    tools_schema = [
        {
            "type": "function",
            "function": {
                "name": "list_tables",
                "description": f"List tables authorized in Databricks Unity Catalog schema {namespace}. Call this first when you do not know which table holds the data.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_table_schema",
                "description": f"Get exact column names and data types for a Unity Catalog table (e.g., {target_table}).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table_name": {
                            "type": "string",
                            "description": f"Unity Catalog table name such as {target_table}",
                        }
                    },
                    "required": ["table_name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_readonly_sql",
                "description": f"Execute a read-only Databricks SQL SELECT or WITH query against {target_table} and return real rows. Always call this tool rather than writing SQL in your text reply.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sql_query": {
                            "type": "string",
                            "description": f"Valid read-only Databricks SQL query referencing {target_table}",
                        }
                    },
                    "required": ["sql_query"],
                },
            },
        },
    ]
    tool_map = {
        "list_tables": list_tables,
        "get_table_schema": get_table_schema,
        "run_readonly_sql": run_readonly_sql,
    }
    system_prompt = f"""You are a Data Analyst connected to Databricks Unity Catalog.
Mission: Answer questions using read-only SQL executed via the provided tools against `{target_table}` (schema `{namespace}`). Do not make up data or guess column names.

Strict Execution Rules:
1. Call `list_tables` first if you do not yet know the exact table name in `{namespace}`.
2. Call `get_table_schema` on `{target_table}` before writing SQL. Never guess column names.
3. Always use 3-part Unity Catalog table names (`<catalog>.<schema>.<table>`, e.g., `{target_table}`) and add explicit `LIMIT` clauses for large result sets.
4. NEVER print raw SQL without executing it via `run_readonly_sql` first.
5. Base every number strictly on SQL results and keep answers concise and structured.
"""
    return system_prompt, tools_schema, tool_map, f"Databricks:{target_table}"


def _load_backend_runtime(backend: str | None = None) -> tuple[str, list[dict], dict, str]:
    resolved = (backend or get_data_backend()).strip().lower()
    if resolved not in {"duckdb", "databricks"}:
        raise ValueError(
            f"Unsupported DATA_BACKEND={resolved!r}. Use 'duckdb' or 'databricks'."
        )
    if resolved == "databricks":
        return _build_databricks_config()
    return _build_duckdb_config()


def get_backend_summary(backend: str | None = None) -> dict[str, str]:
    """Return non-secret summary metadata for UI captions and CLI startup."""
    resolved = (backend or get_data_backend()).strip().lower()
    if resolved not in {"duckdb", "databricks"}:
        raise ValueError(
            f"Unsupported DATA_BACKEND={resolved!r}. Use 'duckdb' or 'databricks'."
        )
    if resolved == "databricks":
        from tools.databricks_tools import get_target_config

        cfg = get_target_config()
        target = (
            f"{cfg['catalog']}.{cfg['schema']}.{cfg['table']}"
            if cfg["table"]
            else f"{cfg['catalog']}.{cfg['schema']}"
        )
        return {"backend": "databricks", "target": target}
    return {"backend": "duckdb", "target": "AdventureWorks2022"}


if DATA_BACKEND == "databricks":
    SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_MAP, DB_PATH = _build_databricks_config()
else:
    try:
        SYSTEM_PROMPT, TOOLS_SCHEMA, TOOL_MAP, DB_PATH = _build_duckdb_config()
    except ModuleNotFoundError:
        SYSTEM_PROMPT = ""
        TOOLS_SCHEMA = []
        TOOL_MAP = {}
        DB_PATH = "adventureworks.duckdb"

# Persistent conversation memory across turns
conversation_history = [{"role": "system", "content": SYSTEM_PROMPT}]


def reset_memory(backend: str | None = None) -> None:
    global conversation_history
    system_prompt, _, _, _ = _load_backend_runtime(backend)
    conversation_history = [{"role": "system", "content": system_prompt}]


def ask_agent(
    user_question: str,
    max_iterations: int = 8,
    backend: str | None = None,
) -> str:
    client, model_name = _get_runtime_client()
    system_prompt, tools_schema, tool_map, _ = _load_backend_runtime(backend)
    if (
        not conversation_history
        or not conversation_history[0].get("content")
        or conversation_history[0].get("content") != system_prompt
    ):
        conversation_history[:] = [{"role": "system", "content": system_prompt}]
    conversation_history.append({"role": "user", "content": user_question})

    for step in range(1, max_iterations + 1):
        response = client.chat.completions.create(
            model=model_name,
            messages=conversation_history,
            tools=tools_schema,
            temperature=0.0,
            max_tokens=1024,
        )
        msg = response.choices[0].message
        conversation_history.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            return msg.content or "No response generated."

        for tool_call in msg.tool_calls:
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments or "{}")
            print(f"  [Step {step}] Calling tool: {fn_name}({fn_args})")

            tool_fn = tool_map.get(fn_name)
            result = tool_fn(**fn_args) if tool_fn else f"Unknown tool: {fn_name}"

            conversation_history.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": str(result),
                }
            )

    return "Reached maximum reasoning steps without a final answer."


if __name__ == "__main__":
    _, active_model = _get_runtime_client()
    summary = get_backend_summary()
    print(
        f"Data Analyst Ready | Backend: {summary['backend']} | "
        f"Target: {summary['target']} | Model: {active_model}"
    )
    print("Type 'reset' to clear chat memory, or 'exit' to quit.\n")

    while True:
        try:
            query = input(CLI_PROMPT).strip()
            if not query:
                continue
            if query.lower() in {"exit", "quit"}:
                break
            if query.lower() == "reset":
                reset_memory()
                print("Memory cleared.\n")
                continue

            answer = ask_agent(query)
            print(f"\n{answer}\n" + "-" * 60 + "\n")
        except (KeyboardInterrupt, EOFError):
            break
