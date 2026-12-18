# Feature Spec: Session-Scoped Conversation Memory

- **Status:** Draft (Example SDD Spec — not yet implemented)
- **Owner:** TBD
- **Branch:** TBD
- **Related Specs:** [constitution.md](../constitution.md), [architecture.md](../architecture.md)

## 1. Problem / Goal

Currently in `agents/analyst_agent.py`, `conversation_history` is a module-level global list shared across all Streamlit users and browser sessions. Additionally, clicking **Clear Chat History** in `streamlit_app.py` clears `st.session_state.messages` without calling `reset_memory()`, so stale LLM/tool context persists (and leaks between concurrent users).

Goal: Isolate agent conversation history per session (Streamlit `st.session_state` or caller-provided message list) while keeping the CLI experience working identically.

## 2. Non-Goals

- Adding persistent database-backed chat history across server restarts.
- Changing the SQL tools or DuckDB connection behavior.
- Changing the LLM model or system prompt rules.

## 3. Requirements

- [ ] R1: Two concurrent Streamlit sessions must not see each other's LLM message history or tool outputs.
- [ ] R2: Clicking **Clear Chat History** in `streamlit_app.py` resets both UI display history and the agent's message history for that session only.
- [ ] R3: Running `python agents/analyst_agent.py` in CLI mode continues to support multi-turn memory, `reset`, and `exit`/`quit`.
- [ ] R4: Keep `ask_agent(user_question, max_iterations=8)` backward-compatible when no explicit `history` argument is passed.

## 4. Technical Design

- **`agents/analyst_agent.py`**
  - Add optional `history: list[dict] | None = None` parameter to `ask_agent(user_question: str, max_iterations: int = 8, history: list[dict] | None = None) -> str`.
  - When `history` is provided, append turns to that caller-owned list; when `None`, fall back to module-level `conversation_history` (preserving CLI behavior).
  - Add helper `create_initial_history() -> list[dict]` returning `[{"role": "system", "content": SYSTEM_PROMPT}]`.
- **`streamlit_app.py`**
  - Initialize `st.session_state.agent_history = create_initial_history()`.
  - Pass `history=st.session_state.agent_history` into `ask_agent(...)`.
  - In **Clear Chat History**, reset both `st.session_state.messages` and `st.session_state.agent_history`.
- **Security & secrets check:**
  - Improves tenant/session isolation; no impact on DuckDB read-only guardrails or secrets.

## 5. Implementation Tasks

1. [ ] Add `create_initial_history()` and optional `history` parameter in `agents/analyst_agent.py`.
2. [ ] Update `streamlit_app.py` to manage `st.session_state.agent_history`.
3. [ ] Update `specs/architecture.md` to remove the shared global memory risk note.
4. [ ] Add verification notes below.

## 6. Test Plan & Acceptance Criteria

- [ ] CLI check: multi-turn question + `reset` behaves as before.
- [ ] Streamlit check: two separate browser tabs do not share LLM context.
- [ ] Clear Chat History resets follow-up pronoun resolution (e.g., asking a question, clearing, then asking "filter that by 2013").
- [ ] Security evals `S-01`–`S-12` in [evals.md](../evals.md) remain green.

## 7. Verification Log

| Date | Check | Result | Notes |
| :--- | :--- | :--- | :--- |
| — | Not yet implemented | Pending | Drafted as first SDD example |
