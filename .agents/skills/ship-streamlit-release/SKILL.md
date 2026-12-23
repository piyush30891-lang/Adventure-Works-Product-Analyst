---
name: ship-streamlit-release
description: >-
  Use when preparing a branch, pull request, Docker build, or Streamlit Cloud
  deployment for this repository.
---

# Ship Streamlit Release

Pre-PR and pre-deploy checklist for `Adventure-Works-Product-Analyst`.

## Steps

1. **Check git status & untracked files:**
   - Run `git status --short`.
   - Confirm `.env` is ignored (`git status --ignored --short`).
   - Do **not** stage `web_app.py`, `data/`, or unrelated local files unless explicitly requested.
2. **Scan staged changes for secrets:**
   - Review `git diff --cached` for API keys (`gsk_`), passwords, tokens, or hardcoded credentials.
3. **Verify Streamlit & Docker config:**
   - Confirm `requirements.txt` includes every imported runtime package (and `requirements-agent.txt` stays synced with headless DuckDB tool deps).
   - Confirm `agents/analyst_agent.py` still keeps the `os.getenv` + `st.secrets` fallback for `GROQ_API_KEY` and `LLM_MODEL`.
   - Confirm `Dockerfile` launches `streamlit_app.py` on port `8501`.
   - If Docker is available and `Dockerfile` / `docker-compose.yml` changed, run `docker build -t sql-agent-check .` to verify the image builds cleanly.
4. **Verify syntax & SQL security:**
   - Run `python -m py_compile streamlit_app.py agents/analyst_agent.py tools/db_tools.py export_to_duckdb.py scripts/verify_sql_security.py`.
   - Run `python scripts/verify_sql_security.py` (see `verify-sql-security` skill) if `tools/db_tools.py` changed.
5. **Verify specs match code:**
   - Confirm any changed behavior is reflected in `specs/features/*.md` (and `specs/architecture.md` / `specs/tools-contract.md` if applicable).
6. **Commit & open PR:**
   - Never push directly to `main` without explicit instruction.
   - Reference the spec file path and verification results in the PR description.
