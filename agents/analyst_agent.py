import json
import os
import sys
from openai import OpenAI

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from tools.db_tools import (
    DB_PATH,
    get_table_schema,
    list_tables,
    run_readonly_sql,
)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").strip()
MODEL_NAME = os.getenv("LLM_MODEL", "openai/gpt-oss-20b").strip()
CLI_PROMPT = os.getenv("CLI_PROMPT", "Ask an AdventureWorks question > ")

if not GROQ_API_KEY:
    try:
        import streamlit as st
        GROQ_API_KEY = str(st.secrets.get("GROQ_API_KEY", "")).strip()
        MODEL_NAME = str(st.secrets.get("LLM_MODEL", MODEL_NAME)).strip()
    except Exception:
        pass

if not GROQ_API_KEY:
    raise ValueError(
        'GROQ_API_KEY is missing. Add GROQ_API_KEY = "gsk_..." in Streamlit Cloud -> Settings -> Secrets and reboot the app.'
    )

client = OpenAI(
    base_url=LLM_BASE_URL,
    api_key=GROQ_API_KEY,
    timeout=30.0,
)

TOOLS_SCHEMA = [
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

TOOL_MAP = {
    "list_tables": list_tables,
    "get_table_schema": get_table_schema,
    "run_readonly_sql": run_readonly_sql,
}

SYSTEM_PROMPT = """You are a Product Data Analyst.
Mission: Product Data Analyst for AdventureWorks. Answer questions about the dataset using SQL queries executed via the provided tools. Do not make up data or guess column names.

Strict Execution Rules:
1. Call `list_tables` first if you do not yet know the exact schema and table name (e.g., Sales.SalesOrderHeader, Production.Product).
2. Call `get_table_schema` on relevant tables before writing SQL. Never guess column names.
3. Reference tables in SQL as `<schema>.<table_name>` (for example: `Sales.SalesOrderHeader`) and wrap column names in double quotes. Do NOT use a `target_db.` prefix.
4. NEVER print raw SQL without executing it via `run_readonly_sql` first.
5. Base every number strictly on SQL results and keep answers concise and structured.
"""

# Persistent conversation memory across turns
conversation_history = [{"role": "system", "content": SYSTEM_PROMPT}]


def reset_memory() -> None:
    global conversation_history
    conversation_history = [{"role": "system", "content": SYSTEM_PROMPT}]


def ask_agent(user_question: str, max_iterations: int = 8) -> str:
    conversation_history.append({"role": "user", "content": user_question})

    for step in range(1, max_iterations + 1):
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=conversation_history,
            tools=TOOLS_SCHEMA,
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

            tool_fn = TOOL_MAP.get(fn_name)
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
    print(f"Product Data Analyst Ready | Model: {MODEL_NAME} | Database: {DB_PATH}")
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