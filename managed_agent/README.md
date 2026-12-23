# Managed Agents API Starter (Google AI Studio + Databricks `sql:restricted-query`)

Runs this repository on Google's **Managed Agents API** (`v1beta`, `antigravity-preview-09-2026`) connected to your verified read-only Databricks Bronze table:

- **Workspace:** `https://dbc-a6e7b0d5-b3bb.cloud.databricks.com`
- **Target Table:** `retail.bronze.jira_issues_raw`
- **SQL Endpoint:** `POST /api/2.0/sql/statements` (works with your **`sql:restricted-query`** Service Principal secret)
- **Credentials API ID:** `databricks-retail-bronze` (bound strictly to `dbc-a6e7b0d5-b3bb.cloud.databricks.com` via `environment.network.allowlist`)

## Run It (PowerShell)

```powershell
cd C:\Users\piyush.konher\.gemini\antigravity\scratch\Adventure-Works-Product-Analyst

# 1. Install the Google GenAI SDK
pip install -U google-genai

# 2. Set your environment variables (never commit these!)
$env:GEMINI_API_KEY = "<your-gemini-api-key>"
$env:DATABRICKS_WAREHOUSE_ID = "<your-sql-warehouse-id>"
$env:DATABRICKS_CLIENT_ID = "<your-service-principal-app-id>"
$env:DATABRICKS_CLIENT_SECRET = "<your-oauth-client-secret>"

# Optional custom question:
# $env:SAMPLE_QUESTION = "Count rows in retail.bronze.jira_issues_raw and list the columns."

# Optional mode: "poll" (default, proxy-safe background polling) or "stream" (live SSE text)
# $env:MANAGED_AGENT_MODE = "poll"
# $env:POLL_INTERVAL_SECONDS = "5"
# $env:MAX_WAIT_SECONDS = "600"

# 3. Exchange the M2M token, store it in Google's Credentials API, and run the Managed Agent
python managed_agent\register_agent.py
```

### What `register_agent.py` Does
1. Exchanges `DATABRICKS_CLIENT_ID` + `DATABRICKS_CLIENT_SECRET` at `/oidc/v1/token` (`scope=sql:restricted-query`) without printing the token.
2. Stores the short-lived bearer token server-side via `client.credentials.create(id="databricks-retail-bronze", type="bearer_token", token=...)` (refreshing it if it already exists).
3. Starts `client.interactions.create(...)` with `AGENTS.md` and `SKILL.md` inline and `environment.network.allowlist` restricted **only** to `dbc-a6e7b0d5-b3bb.cloud.databricks.com`, printing live progress via **background polling (`poll`, default)** or **SSE streaming (`stream`)**.

> **Heads-up:** Databricks M2M access tokens expire after ~1 hour. Re-running `python managed_agent\register_agent.py` automatically refreshes `databricks-retail-bronze`.
