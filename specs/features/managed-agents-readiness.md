# Feature Spec: Managed Agents API Readiness & Databricks MCP Option

- **Status:** Verified (stub-tested; live DuckDB pending venv)
- **Owner:** piyush30891-lang
- **Branch:** `rel_Antigravity_30-12`
- **Related Specs:** [constitution.md](../constitution.md), [architecture.md](../architecture.md), [tools-contract.md](../tools-contract.md), [evals.md](../evals.md)

## 1. Problem / Goal

Prepare branch `rel_Antigravity_30-12` to be used cleanly with Google Cloud's **Managed Agents API** (Antigravity harness via the Agents and Interactions APIs), with an optional **Databricks Managed MCP Server** target for governed SQL execution while keeping local DuckDB (`adventureworks.duckdb`) as the default.

Specifically, address the readiness gaps identified on the branch:
1. No Managed Agents API starter config/registration template or Databricks MCP wiring guide.
2. `.agents/skills/` only contains developer-workflow skills (no runtime analyst skill).
3. Stale `logistics-agent/` repo path references across 4 skill files.
4. Windows/PowerShell-only snippet in `verify-sql-security/SKILL.md` incompatible with Linux sandboxes.
5. `requirements.txt` mixes headless tool deps with UI/client deps (`streamlit`, `openai`), and `agents/analyst_agent.py` raises `ValueError` at import time when `GROQ_API_KEY` is missing.
6. Keyword filtering in `tools/db_tools.py` uses trailing-space substrings (`"DROP "`, `"COPY "`, etc.) that miss newline/tab whitespace variants (`DROP\nTABLE`).

## 2. Non-Goals

- Implementing [session-scoped-memory.md](session-scoped-memory.md) for Streamlit/CLI (separate spec).
- Replacing DuckDB in `tools/db_tools.py` with `databricks-sql-connector`.
- Modifying `adventureworks.duckdb`, `streamlit_app.py`, `Dockerfile`, or `docker-compose.yml`.
- Committing real credentials, PATs, or OAuth secrets.

## 3. Requirements

- [x] R1: Update `specs/constitution.md`, `specs/architecture.md`, `specs/tools-contract.md`, `specs/evals.md`, and `AGENTS.md` to reflect Managed Agents API readiness, Databricks Managed MCP (optional target), hardened SQL guardrails, and lazy `GROQ_API_KEY` validation.
- [x] R2: Replace stale `logistics-agent/` references in `.agents/skills/` with repository-root references (`Adventure-Works-Product-Analyst` / repo root).
- [x] R3: Add cross-platform `scripts/verify_sql_security.py` and update `.agents/skills/verify-sql-security/SKILL.md` to invoke it via `bash`.
- [x] R4: Add `.agents/skills/adventureworks-analyst/SKILL.md` for runtime grounded analytics (supporting both local DuckDB via `tools/db_tools.py` and optional Databricks Managed MCP).
- [x] R5: Add `requirements-agent.txt` containing only headless DuckDB tool dependencies (`duckdb`, `pandas`, `tabulate`), leaving `requirements.txt` unchanged for Streamlit/Docker.
- [x] R6: Harden `tools/db_tools.py` keyword filtering using regex word-boundary patterns so newline/tab whitespace cannot bypass blocked keywords (`S-13`–`S-15`).
- [x] R7: Make `GROQ_API_KEY` validation in `agents/analyst_agent.py` lazy (checked when building the client / calling `ask_agent`), preserving the exact `ValueError` message (`U-02`) while allowing safe imports (`U-05`).
- [x] R8: Add `managed_agent/` starter templates (`agent-config.example.json`, `register_agent.py`, `README.md`) documenting Agents API / Interactions API registration and optional Databricks Managed MCP + Credentials API configuration.

## 4. Technical Design

- **Specs & Docs:**
  - `specs/features/managed-agents-readiness.md` (new)
  - `specs/constitution.md` — add optional Databricks Managed MCP note under read-only & architecture principles.
  - `specs/architecture.md` — add new files, Databricks Managed MCP diagram/note, and update import-time key check risk note.
  - `specs/tools-contract.md` — document regex word-boundary SQL guardrail and Databricks Managed MCP contract notes.
  - `specs/evals.md` — add `S-13`–`S-15` (whitespace/comment SQL bypass checks) and `U-05` (lazy import without `GROQ_API_KEY`).
  - `AGENTS.md` — list `adventureworks-analyst` skill and mention `scripts/verify_sql_security.py` and `managed_agent/`.
- **Skills & Scripts:**
  - `.agents/skills/sdd-feature/SKILL.md` — replace `logistics-agent`.
  - `.agents/skills/evaluate-agent/SKILL.md` — replace `logistics-agent/`.
  - `.agents/skills/ship-streamlit-release/SKILL.md` — replace `logistics-agent` and note `scripts/verify_sql_security.py`.
  - `.agents/skills/verify-sql-security/SKILL.md` — replace `logistics-agent/` and PowerShell inline script with `bash` calling `python scripts/verify_sql_security.py`.
  - `.agents/skills/adventureworks-analyst/SKILL.md` (new) — runtime analyst workflow skill.
  - `scripts/verify_sql_security.py` (new) — deterministic runner for `S-01`–`S-15`.
- **Application & Packaging:**
  - `tools/db_tools.py` — replace trailing-space substring check with regex word-boundary / function-prefix check (`FORBIDDEN_SQL_PATTERN`).
  - `agents/analyst_agent.py` — resolve `GROQ_API_KEY`, `MODEL_NAME`, and `OpenAI` client lazily via `_get_config_and_client()` inside `ask_agent()` and CLI entrypoint.
  - `requirements-agent.txt` (new) — `duckdb>=2.0.0`, `pandas>=2.2.0`, `tabulate>=0.9.0`.
  - `managed_agent/README.md`, `managed_agent/agent-config.example.json`, `managed_agent/register_agent.py` (new).
- **Security & secrets check:**
  - DuckDB stays `read_only=True` with `SET enable_external_access = false;`.
  - Databricks integration uses least-privilege Service Principal (OAuth M2M) stored server-side in Managed Agents **Credentials API** with `trusted_domains`, never committed or passed as raw sandbox env vars.

## 5. Implementation Tasks

1. [x] Draft `specs/features/managed-agents-readiness.md`.
2. [x] Update `specs/constitution.md`, `specs/architecture.md`, `specs/tools-contract.md`, `specs/evals.md`, and `AGENTS.md`.
3. [x] Update existing `.agents/skills/*/SKILL.md` files and add `.agents/skills/adventureworks-analyst/SKILL.md`.
4. [x] Add `scripts/verify_sql_security.py` and `requirements-agent.txt`.
5. [x] Update `tools/db_tools.py` and `agents/analyst_agent.py`.
6. [x] Add `managed_agent/` starter files (`README.md`, `agent-config.example.json`, `register_agent.py`).
7. [x] Run verification checks and record results below.

## 6. Test Plan & Acceptance Criteria

- [x] `python -m py_compile` passes on all modified/added Python files.
- [x] `scripts/verify_sql_security.py` passes `S-01`–`S-15` (verified with in-memory `duckdb` stub; re-run with `requirements-agent.txt` installed to test live `adventureworks.duckdb`).
- [x] Importing `agents.analyst_agent` without `GROQ_API_KEY` succeeds (`U-05`).
- [x] Calling `ask_agent(...)` without `GROQ_API_KEY` raises `ValueError` referencing Streamlit Cloud Secrets (`U-02`).
- [x] No stale `logistics-agent` references remain in `.agents/skills/`.
- [x] No secrets or credentials appear in `git diff`.

## 7. Verification Log

| Date | Check | Result | Notes |
| :--- | :--- | :--- | :--- |
| 2026-12-23 | Stale path scan (`.agents/skills/`) | Pass | Zero occurrences of `logistics-agent` |
| 2026-12-23 | `managed_agent/agent-config.example.json` JSON parse | Pass | Valid JSON |
| 2026-12-23 | `python -m py_compile` (all 6 `.py` files) | Pass | Python 3.13.17, exit `0` |
| 2026-12-23 | `managed_agent.register_agent.build_agent_payload()` | Pass | Verified inline sources + missing credential ID error + `trusted_domains` |
| 2026-12-23 | `scripts/verify_sql_security.py` (`S-01`–`S-15`) | Pass (stub) | 15/15 passed using in-memory `duckdb` stub (`duckdb`/`pandas`/`tabulate` not installed in global Python) |
| 2026-12-23 | `agents.analyst_agent` lazy import (`U-05` & `U-02`) | Pass (stub) | Imported 3 tools without `GROQ_API_KEY`; `ask_agent()` raised expected `ValueError` |
| 2026-12-23 | Databricks config (`retail.jira_issues_raw`) | Pass | Verified JSON, `py_compile`, URL normalization, `trusted_domains`, optional UC Functions MCP, and missing-credential guard |
| 2026-12-23 | Fix UC 3-part name (`retail.bronze.jira_issues_raw`) | Pass | Zero stale `retail.jira_issues_raw` refs; JSON, `py_compile`, and `build_agent_payload()` passed for `retail.bronze.jira_issues_raw` |
