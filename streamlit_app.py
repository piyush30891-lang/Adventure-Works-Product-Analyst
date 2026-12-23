import threading
import time
import streamlit as st

# Swap to `from workflow import run_workflow as ask_agent` if using the 3-agent pipeline
from agents.analyst_agent import (
    ask_agent,
    get_backend_summary,
    get_data_backend,
    reset_memory,
)

st.set_page_config(
    page_title="Products & Data AI Analyst ",
    page_icon="📊",
    layout="wide",
)


@st.cache_resource
def get_agent_lock() -> threading.Lock:
    return threading.Lock()


agent_lock = get_agent_lock()

DUCKDB_INFO = get_backend_summary("duckdb")
DATABRICKS_INFO = get_backend_summary("databricks")

BACKEND_OPTIONS = {
    f"DuckDB ({DUCKDB_INFO['target']})": "duckdb",
    f"Databricks ({DATABRICKS_INFO['target']})": "databricks",
}
OPTION_LABELS = list(BACKEND_OPTIONS.keys())
DEFAULT_BACKEND = get_data_backend()
DEFAULT_INDEX = 1 if DEFAULT_BACKEND == "databricks" else 0


def _welcome_message(backend: str, target: str) -> list[dict]:
    if backend == "databricks":
        return [
            {
                "role": "assistant",
                "content": (
                    f"Connected to **Databricks `{target}`** (read-only via `sql:restricted-query`). "
                    "Ask a question or pick a sample prompt from the sidebar."
                ),
            }
        ]
    return [
        {
            "role": "assistant",
            "content": (
                f"Connected to **DuckDB `{target}`** (read-only). "
                "Ask a question or pick a sample prompt from the sidebar."
            ),
        }
    ]


with st.sidebar:
    st.title("📊 Data Analyst AI")
    selected_label = st.radio(
        "Data Source",
        options=OPTION_LABELS,
        index=DEFAULT_INDEX,
        key="data_source_radio",
    )
    selected_backend = BACKEND_OPTIONS[selected_label]
    is_databricks = selected_backend == "databricks"
    target_label = (
        DATABRICKS_INFO["target"] if is_databricks else DUCKDB_INFO["target"]
    )

    st.caption(
        f"Read-Only Databricks SQL ({target_label})"
        if is_databricks
        else "Read-Only DuckDB Snapshot"
    )
    st.divider()
    st.subheader("Sample Questions")
    if is_databricks:
        sample_prompts = [
            f"Inspect the schema of {target_label} and summarize the available columns.",
            f"How many rows are currently in {target_label}?",
            f"Show a 5-row sample from {target_label}.",
        ]
    else:
        sample_prompts = [
            "Rank all sales territories by total SubTotal revenue and total order count.",
            "Show the top 5 best-selling products by total LineTotal revenue.",
            "What are the top 5 product subcategories by total product count?",
        ]
    for prompt in sample_prompts:
        if st.button(prompt, use_container_width=True):
            st.session_state["prefill_prompt"] = prompt

    st.divider()
    if st.button("Clear Chat History", use_container_width=True):
        if "messages_by_backend" in st.session_state:
            st.session_state.messages_by_backend[selected_backend] = _welcome_message(
                selected_backend, target_label
            )
        if agent_lock.acquire(timeout=5):
            try:
                reset_memory(selected_backend)
            finally:
                agent_lock.release()
        st.rerun()

if "messages_by_backend" not in st.session_state:
    st.session_state.messages_by_backend = {}

if st.session_state.get("active_backend") != selected_backend:
    st.session_state.active_backend = selected_backend
    if agent_lock.acquire(timeout=5):
        try:
            reset_memory(selected_backend)
        finally:
            agent_lock.release()

if selected_backend not in st.session_state.messages_by_backend:
    st.session_state.messages_by_backend[selected_backend] = _welcome_message(
        selected_backend, target_label
    )

active_messages = st.session_state.messages_by_backend[selected_backend]

st.header(
    f"Databricks SQL Analyst ({target_label})"
    if is_databricks
    else "AdventureWorks2022 SQL Analyst"
)
st.caption("Ask natural-language analytical questions. All queries execute in read-only mode.")

for message in active_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

user_input = st.chat_input(
    f"Ask a question about {target_label}..."
    if is_databricks
    else "Ask a question about AdventureWorks..."
)
if "prefill_prompt" in st.session_state:
    user_input = st.session_state.pop("prefill_prompt")

if user_input:
    if len(user_input) > 1000:
        st.error("Input exceeds the 1,000-character limit.")
    else:
        active_messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):
            if not agent_lock.acquire(timeout=30):
                reply = "⚠️ The agent is currently busy processing another query. Please try again in a few seconds."
                st.warning(reply)
            else:
                try:
                    start = time.time()
                    with st.spinner(
                        "Inspecting Databricks schema & running read-only SQL..."
                        if is_databricks
                        else "Discovering schema & running SQL analysis..."
                    ):
                        reply = ask_agent(user_input, backend=selected_backend)
                    elapsed = time.time() - start
                    st.markdown(reply)
                    st.caption(f"Completed in {elapsed:.1f}s")
                except Exception as exc:
                    reply = f"Execution error: {exc}"
                    st.error(reply)
                finally:
                    agent_lock.release()

        active_messages.append({"role": "assistant", "content": reply})
