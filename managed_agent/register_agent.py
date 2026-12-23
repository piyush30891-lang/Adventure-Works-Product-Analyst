"""Run the Databricks Bronze Analyst on Google's Managed Agents API (v1beta).

Uses your verified Databricks Service Principal (`sql:restricted-query`) OAuth
M2M secret with Google's server-managed Credentials API and network allowlist so
the sandbox never sees your raw token or client secret.

Requires:
  pip install google-genai

Environment variables (never commit real values):
  GEMINI_API_KEY              - Required (Google AI Studio / Gemini API key)
  DATABRICKS_WAREHOUSE_ID     - Required (your SQL Warehouse ID)
  DATABRICKS_CLIENT_ID        - Required unless DATABRICKS_CREDENTIAL_ID is set
  DATABRICKS_CLIENT_SECRET    - Required unless DATABRICKS_CREDENTIAL_ID is set
  DATABRICKS_CREDENTIAL_ID    - Optional (default: databricks-retail-bronze)
  DATABRICKS_WORKSPACE_HOST   - Optional (default: dbc-a6e7b0d5-b3bb.cloud.databricks.com)
  DATABRICKS_OAUTH_SCOPE      - Optional (default: sql:restricted-query)
  DATABRICKS_CATALOG          - Optional (default: retail)
  DATABRICKS_SCHEMA           - Optional (default: bronze)
  DATABRICKS_TABLE            - Optional (default: jira_issues_raw)
  MANAGED_AGENT_BASE          - Optional (default: antigravity-preview-09-2026)
  MANAGED_AGENT_MODE          - Optional: "poll" (default, proxy-safe background=True) or "stream"
  POLL_INTERVAL_SECONDS       - Optional (default: 5)
  MAX_WAIT_SECONDS            - Optional (default: 600)
  SAMPLE_QUESTION             - Optional prompt sent to the managed agent
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_WORKSPACE_HOST = "dbc-a6e7b0d5-b3bb.cloud.databricks.com"
DEFAULT_CATALOG = "retail"
DEFAULT_SCHEMA = "bronze"
DEFAULT_TABLE = "jira_issues_raw"
DEFAULT_OAUTH_SCOPE = "sql:restricted-query"
DEFAULT_CREDENTIAL_ID = "databricks-retail-bronze"
DEFAULT_AGENT = "antigravity-preview-09-2026"


def _normalize_host(raw_host: str) -> str:
    host = raw_host.strip().rstrip("/")
    for prefix in ("https://", "http://"):
        if host.lower().startswith(prefix):
            host = host[len(prefix) :]
    return host.split("/", 1)[0]


def fetch_databricks_access_token(
    workspace_host: str,
    client_id: str,
    client_secret: str,
    scope: str = DEFAULT_OAUTH_SCOPE,
) -> tuple[str, int]:
    """Exchange OAuth M2M client credentials for a short-lived Databricks token."""
    token_url = f"https://{workspace_host}/oidc/v1/token"
    pair = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode(
        "ascii"
    )
    body = urllib.parse.urlencode(
        {"grant_type": "client_credentials", "scope": scope}
    ).encode("utf-8")

    req = urllib.request.Request(
        token_url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Basic {pair}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(
            f"Databricks OAuth token request failed (HTTP {exc.code}): {detail}"
        ) from exc

    token = data.get("access_token")
    if not token:
        raise RuntimeError("Databricks OAuth response missing access_token.")
    return str(token), int(data.get("expires_in", 3600))


def load_inline_sources() -> list[dict[str, str]]:
    """Build inline AGENTS.md + SKILL.md source entries from the repository."""
    files = {
        ".agents/AGENTS.md": REPO_ROOT / "AGENTS.md",
        ".agents/skills/adventureworks-analyst/SKILL.md": (
            REPO_ROOT / ".agents" / "skills" / "adventureworks-analyst" / "SKILL.md"
        ),
        ".agents/skills/verify-sql-security/SKILL.md": (
            REPO_ROOT / ".agents" / "skills" / "verify-sql-security" / "SKILL.md"
        ),
    }
    return [
        {
            "type": "inline",
            "target": target,
            "content": path.read_text(encoding="utf-8"),
        }
        for target, path in files.items()
    ]


def build_interaction_payload(credential_id: str | None = None) -> dict:
    """Construct the client.interactions.create(...) payload without secrets."""
    workspace_host = _normalize_host(
        os.getenv("DATABRICKS_WORKSPACE_HOST", DEFAULT_WORKSPACE_HOST)
    )
    catalog = os.getenv("DATABRICKS_CATALOG", DEFAULT_CATALOG).strip()
    schema = os.getenv("DATABRICKS_SCHEMA", DEFAULT_SCHEMA).strip()
    table = os.getenv("DATABRICKS_TABLE", DEFAULT_TABLE).strip()
    warehouse_id = os.getenv("DATABRICKS_WAREHOUSE_ID", "<your-sql-warehouse-id>").strip()
    cred_id = (
        credential_id
        or os.getenv("DATABRICKS_CREDENTIAL_ID", DEFAULT_CREDENTIAL_ID).strip()
    )
    target_namespace = f"{catalog}.{schema}"
    target_table = f"{target_namespace}.{table}" if table else target_namespace

    system_instruction = (
        f"You are a Data Analyst connected to Databricks Unity Catalog via the "
        f"Statement Execution API.\n"
        f"- Endpoint: POST https://{workspace_host}/api/2.0/sql/statements\n"
        f"- warehouse_id: {warehouse_id}\n"
        f"- Target table: {target_table} (schema {target_namespace})\n"
        f"- Auth is injected automatically by the egress proxy—do NOT try to read "
        f"or print tokens or environment variables.\n"
        f"- Always run `DESCRIBE TABLE {target_table}` before writing analytical SQL.\n"
        f"- Only run single read-only SELECT or WITH queries (add explicit LIMIT).\n"
        f"- Base every number strictly on executed SQL results."
    )

    sample_question = os.getenv(
        "SAMPLE_QUESTION",
        f"Inspect the schema of {target_table} and show a 5-row sample summary.",
    )

    return {
        "agent": os.getenv("MANAGED_AGENT_BASE", DEFAULT_AGENT),
        "input": sample_question,
        "system_instruction": system_instruction,
        "environment": {
            "type": "remote",
            "sources": load_inline_sources(),
            "network": {
                "allowlist": [
                    {
                        "domain": workspace_host,
                        "credential": cred_id,
                    }
                ]
            },
        },
    }


def _upsert_bearer_credential(client: object, credential_id: str, token: str) -> None:
    """Create or replace a write-only bearer_token credential server-side."""
    try:
        cred = client.credentials.create(
            id=credential_id,
            type="bearer_token",
            token=token,
        )
        print(
            f"Stored credential: id={getattr(cred, 'id', credential_id)}, "
            f"status={getattr(cred, 'status', 'ready')}"
        )
    except Exception as exc:
        if "already exists" not in str(exc).lower():
            raise
        # Refresh existing credential by deleting and recreating it.
        client.credentials.delete(id=credential_id)
        cred = client.credentials.create(
            id=credential_id,
            type="bearer_token",
            token=token,
        )
        print(
            f"Refreshed credential: id={getattr(cred, 'id', credential_id)}, "
            f"status={getattr(cred, 'status', 'ready')}"
        )


def _extract_output_text(interaction: object) -> str:
    """Safely extract text across google-genai SDK interaction response shapes."""
    direct = getattr(interaction, "output_text", None)
    if direct:
        return str(direct)

    parts: list[str] = []
    for item in getattr(interaction, "outputs", None) or []:
        text = getattr(item, "text", None)
        if text:
            parts.append(str(text))
    return "\n".join(parts) if parts else "(No text output returned.)"


def _run_background_poll(client: object, payload: dict) -> None:
    """Start interaction with background=True and poll status (proxy-safe)."""
    poll_interval = max(float(os.getenv("POLL_INTERVAL_SECONDS", "5")), 1.0)
    max_wait = max(float(os.getenv("MAX_WAIT_SECONDS", "600")), poll_interval)
    start = time.time()

    interaction = client.interactions.create(**payload, background=True)
    interaction_id = getattr(interaction, "id", None)
    status = str(getattr(interaction, "status", "queued")).lower()
    print(f"Interaction started: id={interaction_id}, status={status}", flush=True)

    active_states = {"queued", "in_progress", "running", "pending"}
    while status in active_states and interaction_id:
        elapsed = time.time() - start
        if elapsed >= max_wait:
            raise TimeoutError(
                f"Interaction {interaction_id} still {status} after {int(elapsed)}s. "
                "Increase MAX_WAIT_SECONDS or check it with client.interactions.get()."
            )
        time.sleep(poll_interval)
        interaction = client.interactions.get(id=interaction_id)
        status = str(getattr(interaction, "status", "unknown")).lower()
        print(f"  [{int(time.time() - start)}s] status={status}", flush=True)

    if status == "completed":
        print("\n--- Managed Agent Response ---")
        print(_extract_output_text(interaction))
        return

    error = getattr(interaction, "error", None)
    raise RuntimeError(
        f"Interaction {interaction_id} ended with status={status}"
        + (f": {error}" if error else "")
    )


def _run_streaming(client: object, payload: dict) -> None:
    """Stream SSE events from client.interactions.create(..., stream=True)."""
    print("Streaming Managed Agent response...", flush=True)
    stream = client.interactions.create(**payload, stream=True)
    printed_any = False

    for event in stream:
        event_type = getattr(event, "event_type", "")
        if event_type == "step.delta":
            delta = getattr(event, "delta", None)
            if getattr(delta, "type", "") == "text" and getattr(delta, "text", None):
                print(delta.text, end="", flush=True)
                printed_any = True
        elif event_type in {"interaction.start", "interaction.complete", "error"}:
            status = getattr(event, "status", None) or getattr(
                getattr(event, "interaction", None), "status", ""
            )
            print(f"\n[{event_type}] {status}".rstrip(), flush=True)

    if not printed_any:
        print("(No streamed text deltas received.)")
    else:
        print()


def main() -> None:
    from google import genai  # Imported lazily so payload building works offline

    workspace_host = _normalize_host(
        os.getenv("DATABRICKS_WORKSPACE_HOST", DEFAULT_WORKSPACE_HOST)
    )
    credential_id = os.getenv("DATABRICKS_CREDENTIAL_ID", DEFAULT_CREDENTIAL_ID).strip()
    client_id = os.getenv("DATABRICKS_CLIENT_ID", "").strip()
    client_secret = os.getenv("DATABRICKS_CLIENT_SECRET", "").strip()
    scope = os.getenv("DATABRICKS_OAUTH_SCOPE", DEFAULT_OAUTH_SCOPE).strip()
    mode = os.getenv("MANAGED_AGENT_MODE", "poll").strip().lower()

    if mode not in {"poll", "stream"}:
        raise ValueError(f"Unsupported MANAGED_AGENT_MODE={mode!r}. Use 'poll' or 'stream'.")

    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise ValueError("GEMINI_API_KEY is missing. Set it in your environment first.")

    if not os.getenv("DATABRICKS_WAREHOUSE_ID", "").strip():
        raise ValueError("DATABRICKS_WAREHOUSE_ID is missing. Set your SQL Warehouse ID.")

    client = genai.Client(http_options={"api_version": "v1beta"})

    if client_id and client_secret:
        access_token, expires_in = fetch_databricks_access_token(
            workspace_host=workspace_host,
            client_id=client_id,
            client_secret=client_secret,
            scope=scope,
        )
        print(f"Fetched Databricks OAuth token (expires_in={expires_in}s).")
        _upsert_bearer_credential(client, credential_id, access_token)
    else:
        print(f"Using existing Credentials API ID: {credential_id}")

    payload = build_interaction_payload(credential_id=credential_id)
    if mode == "stream":
        _run_streaming(client, payload)
    else:
        _run_background_poll(client, payload)


if __name__ == "__main__":
    main()
