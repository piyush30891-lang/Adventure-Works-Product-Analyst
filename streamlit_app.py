import threading
import time
import streamlit as st

# Swap to `from workflow import run_workflow as ask_agent` if using the 3-agent pipeline
from agents.analyst_agent import ask_agent

st.set_page_config(
    page_title="AdventureWorks SQL Agent",
    page_icon="📊",
    layout="wide",
)


@st.cache_resource
def get_agent_lock() -> threading.Lock:
    return threading.Lock()


agent_lock = get_agent_lock()

with st.sidebar:
    st.title("📊 AdventureWorks AI")
    st.caption("Read-Only DuckDB + MSSQL Agent")
    st.divider()
    st.subheader("Sample Questions")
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
        st.session_state.messages = []
        st.rerun()

st.header("AdventureWorks2022 SQL Analyst")
st.caption("Ask natural-language analytical questions. All queries execute in read-only mode.")

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Connected to **AdventureWorks2022**. Ask a question or pick a sample prompt from the sidebar.",
        }
    ]

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

user_input = st.chat_input("Ask a question about AdventureWorks...")
if "prefill_prompt" in st.session_state:
    user_input = st.session_state.pop("prefill_prompt")

if user_input:
    if len(user_input) > 1000:
        st.error("Input exceeds the 1,000-character limit.")
    else:
        st.session_state.messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):
            if not agent_lock.acquire(timeout=30):
                reply = "⚠️ The agent is currently busy processing another query. Please try again in a few seconds."
                st.warning(reply)
            else:
                try:
                    start = time.time()
                    with st.spinner("Discovering schema & running SQL analysis..."):
                        reply = ask_agent(user_input)
                    elapsed = time.time() - start
                    st.markdown(reply)
                    st.caption(f"Completed in {elapsed:.1f}s")
                except Exception as exc:
                    reply = f"Execution error: {exc}"
                    st.error(reply)
                finally:
                    agent_lock.release()

        st.session_state.messages.append({"role": "assistant", "content": reply})