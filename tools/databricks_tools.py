"""Read-only Databricks SQL tools via Statement Execution API 2.0 (pure stdlib).

Uses OAuth M2M (client_credentials, default scope: sql:restricted-query) with
in-memory token caching, automatic refresh before expiry, single retry on HTTP
401, and shared SQL read-only guardrails from tools/sql_guard.py.
"""

from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from tools.sql_guard import format_markdown_table, validate_readonly_sql

DEFAULT_WORKSPACE_HOST = "dbc-a6e7b0d5-b3bb.cloud.databricks.com"
DEFAULT_CATALOG = "retail"
DEFAULT_SCHEMA = "bronze"
DEFAULT_TABLE = "jira_issues_raw"
DEFAULT_OAUTH_SCOPE = "sql:restricted-query"

MAX_ROWS = 25
POLL_INTERVAL_SECONDS = 1.0
MAX_POLL_SECONDS = 60.0
TOKEN_REFRESH_BUFFER_SECONDS = 60.0

IDENT_PART_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")

_TOKEN_LOCK = threading.Lock()
_CACHED_TOKEN: str | None = None
_TOKEN_EXPIRES_AT: float = 0.0


def _get_setting(name: str, default: str = "") -> str:
    """Read a setting from env vars first, then Streamlit secrets."""
    value = os.getenv(name, "").strip()
    if value:
        return value
    try:
        import streamlit as st
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default.strip()


def _normalize_host_url(raw_host: str) -> str:
    """Normalize a workspace hostname or URL to https://<hostname> without path/creds."""
    cleaned = raw_host.strip().rstrip("/")
    if not cleaned:
        raise ValueError("DATABRICKS_HOST is missing.")
    if "://" in cleaned:
        parsed = urllib.parse.urlparse(cleaned)
        if parsed.scheme.lower() != "https":
            raise ValueError("DATABRICKS_HOST must use https://.")
        if parsed.username or parsed.password:
            raise ValueError("DATABRICKS_HOST must not include embedded credentials.")
        host = parsed.netloc
    else:
        host = cleaned.split("/", 1)[0]
    if not host or any(ch.isspace() for ch in host):
        raise ValueError("DATABRICKS_HOST is invalid.")
    return f"https://{host}"


def get_target_config() -> dict[str, str]:
    """Return non-secret Databricks target settings (safe to display in UI/logs)."""
    raw_host = _get_setting("DATABRICKS_HOST") or _get_setting(
        "DATABRICKS_WORKSPACE_HOST", DEFAULT_WORKSPACE_HOST
    )
    catalog = _get_setting("DATABRICKS_CATALOG", DEFAULT_CATALOG)
    schema = _get_setting("DATABRICKS_SCHEMA", DEFAULT_SCHEMA)
    table = _get_setting("DATABRICKS_TABLE", DEFAULT_TABLE)
    scope = _get_setting("DATABRICKS_OAUTH_SCOPE", DEFAULT_OAUTH_SCOPE)
    return {
        "host_url": _normalize_host_url(raw_host),
        "catalog": catalog,
        "schema": schema,
        "table": table,
        "scope": scope,
        "warehouse_id": _get_setting("DATABRICKS_WAREHOUSE_ID"),
    }


def _get_credentials() -> tuple[str, str, str, str, str]:
    cfg = get_target_config()
    warehouse_id = cfg["warehouse_id"]
    client_id = _get_setting("DATABRICKS_CLIENT_ID")
    client_secret = _get_setting("DATABRICKS_CLIENT_SECRET")

    missing = [
        name
        for name, val in [
            ("DATABRICKS_WAREHOUSE_ID", warehouse_id),
            ("DATABRICKS_CLIENT_ID", client_id),
            ("DATABRICKS_CLIENT_SECRET", client_secret),
        ]
        if not val
    ]
    if missing:
        raise ValueError(
            f"Missing Databricks settings: {', '.join(missing)}. "
            "Configure them in environment variables or Streamlit Cloud Secrets."
        )
    return cfg["host_url"], warehouse_id, client_id, client_secret, cfg["scope"]


def reset_token_cache() -> None:
    """Clear the cached OAuth M2M access token."""
    global _CACHED_TOKEN, _TOKEN_EXPIRES_AT
    with _TOKEN_LOCK:
        _CACHED_TOKEN = None
        _TOKEN_EXPIRES_AT = 0.0


def _get_access_token(force_refresh: bool = False) -> str:
    """Return a valid Databricks OAuth M2M access token (cached and auto-refreshed)."""
    global _CACHED_TOKEN, _TOKEN_EXPIRES_AT

    now = time.time()
    with _TOKEN_LOCK:
        if (
            not force_refresh
            and _CACHED_TOKEN is not None
            and now < _TOKEN_EXPIRES_AT
        ):
            return _CACHED_TOKEN

        host_url, _, client_id, client_secret, scope = _get_credentials()
        token_url = f"{host_url}/oidc/v1/token"
        basic_raw = f"{client_id}:{client_secret}".encode("utf-8")
        basic_b64 = base64.b64encode(basic_raw).decode("ascii")
        body = urllib.parse.urlencode(
            {
                "grant_type": "client_credentials",
                "scope": scope,
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            token_url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Basic {basic_b64}",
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

        access_token = data.get("access_token")
        if not access_token:
            raise RuntimeError("Databricks OAuth response missing access_token.")

        expires_in = float(data.get("expires_in", 3600))
        _CACHED_TOKEN = str(access_token)
        _TOKEN_EXPIRES_AT = time.time() + max(
            expires_in - TOKEN_REFRESH_BUFFER_SECONDS, 10.0
        )
        return _CACHED_TOKEN


def _api_request(
    method: str,
    path: str,
    payload: dict | None = None,
    _retried_401: bool = False,
) -> dict:
    """Execute an authenticated JSON request against Databricks REST API."""
    host_url, _, _, _, _ = _get_credentials()
    token = _get_access_token(force_refresh=_retried_401)
    url = f"{host_url}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=45.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 401 and not _retried_401:
            reset_token_cache()
            return _api_request(method, path, payload=payload, _retried_401=True)
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(
            f"Databricks API request failed (HTTP {exc.code}): {detail}"
        ) from exc


def _execute_statement(statement: str, row_limit: int = MAX_ROWS) -> str:
    """Run a SQL statement on the configured SQL Warehouse and return Markdown."""
    _, warehouse_id, _, _, _ = _get_credentials()
    response = _api_request(
        "POST",
        "/api/2.0/sql/statements",
        payload={
            "warehouse_id": warehouse_id,
            "statement": statement,
            "wait_timeout": "30s",
            "disposition": "INLINE",
            "format": "JSON_ARRAY",
            "row_limit": row_limit,
        },
    )

    statement_id = response.get("statement_id")
    status = response.get("status", {})
    state = status.get("state", "")
    deadline = time.time() + MAX_POLL_SECONDS

    while state in {"PENDING", "RUNNING"} and statement_id and time.time() < deadline:
        time.sleep(POLL_INTERVAL_SECONDS)
        response = _api_request("GET", f"/api/2.0/sql/statements/{statement_id}")
        status = response.get("status", {})
        state = status.get("state", "")

    if state != "SUCCEEDED":
        err_msg = status.get("error", {}).get("message") or f"Statement state: {state}"
        return f"SQL Execution Error: {err_msg}"

    columns = [
        col.get("name", "")
        for col in response.get("manifest", {}).get("schema", {}).get("columns", [])
    ]
    rows = response.get("result", {}).get("data_array") or []
    return format_markdown_table(columns, rows, max_rows=row_limit)


def _normalize_table_name(table_name: str) -> str | None:
    """Validate and normalize a 1-, 2-, or 3-part Unity Catalog table identifier."""
    cfg = get_target_config()
    cleaned = (
        table_name.replace('"', "")
        .replace("[", "")
        .replace("]", "")
        .replace("`", "")
        .strip()
    )
    if not cleaned:
        return None

    parts = cleaned.split(".")
    if len(parts) == 1:
        parts = [cfg["catalog"], cfg["schema"], parts[0]]
    elif len(parts) == 2:
        parts = [cfg["catalog"], parts[0], parts[1]]
    elif len(parts) != 3:
        return None

    if not all(IDENT_PART_PATTERN.match(part) for part in parts):
        return None
    return ".".join(parts)


def list_tables() -> str:
    """List authorized tables in the configured Unity Catalog schema."""
    try:
        cfg = get_target_config()
        if not (
            IDENT_PART_PATTERN.match(cfg["catalog"])
            and IDENT_PART_PATTERN.match(cfg["schema"])
        ):
            return "Table Discovery Error: Invalid DATABRICKS_CATALOG or DATABRICKS_SCHEMA."
        return _execute_statement(f"SHOW TABLES IN {cfg['catalog']}.{cfg['schema']}")
    except Exception as exc:
        return f"Table Discovery Error: {exc}"


def get_table_schema(table_name: str) -> str:
    """Return column names and data types for a Unity Catalog table."""
    try:
        clean_table = _normalize_table_name(table_name)
    except Exception as exc:
        return f"Schema Error: {exc}"

    if clean_table is None:
        return (
            "Schema Error: Invalid table name format. "
            "Use catalog.schema.table (letters, numbers, underscores only)."
        )

    try:
        return _execute_statement(f"DESCRIBE TABLE {clean_table}", row_limit=100)
    except Exception as exc:
        return f"Schema Error: {exc}"


def run_readonly_sql(sql_query: str) -> str:
    """Execute a read-only SELECT or WITH query on Databricks SQL Warehouse."""
    raw, error = validate_readonly_sql(sql_query)
    if error is not None or raw is None:
        return error or "Error: Invalid SQL query."

    try:
        return _execute_statement(raw, row_limit=MAX_ROWS)
    except Exception as exc:
        return f"SQL Execution Error: {exc}"
