"""Offline mocked tests for tools/databricks_tools.py and DATA_BACKEND routing.

Runs with pure Python stdlib (no network calls, no secrets, no duckdb/openai).
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import sys
import urllib.error
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tools.databricks_tools as dt  # noqa: E402


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._data = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def main() -> int:
    os.environ["DATA_BACKEND"] = "databricks"
    os.environ["DATABRICKS_HOST"] = "https://dbc-a6e7b0d5-b3bb.cloud.databricks.com/"
    os.environ["DATABRICKS_WAREHOUSE_ID"] = "wh_test_123"
    os.environ["DATABRICKS_CLIENT_ID"] = "cid_test"
    os.environ["DATABRICKS_CLIENT_SECRET"] = "csec_test_never_leak"
    os.environ["DATABRICKS_OAUTH_SCOPE"] = "sql:restricted-query"
    os.environ["DATABRICKS_CATALOG"] = "retail"
    os.environ["DATABRICKS_SCHEMA"] = "bronze"
    os.environ["DATABRICKS_TABLE"] = "jira_issues_raw"
    os.environ.pop("GROQ_API_KEY", None)
    dt.reset_token_cache()

    # S-16..S-18: deterministic guardrails
    s16 = dt.get_table_schema("retail.bronze.jira_issues_raw; DROP TABLE x")
    assert "Invalid table name format" in s16, f"S-16 failed: {s16}"
    print("S-16: PASS ->", repr(s16))

    s17 = dt.get_table_schema("../secret.table")
    assert "Invalid table name format" in s17, f"S-17 failed: {s17}"
    print("S-17: PASS ->", repr(s17))

    s18 = dt.run_readonly_sql("WITH x AS (SELECT 1)\nDROP\nTABLE retail.bronze.jira_issues_raw")
    assert "Restricted SQL keyword" in s18, f"S-18 failed: {s18}"
    print("S-18: PASS ->", repr(s18))

    # Host safety checks
    for bad_host in ("http://example.com", "https://user:pass@example.com"):
        try:
            dt._normalize_host_url(bad_host)
            raise AssertionError(f"Expected ValueError for {bad_host}")
        except ValueError:
            pass
    print("Host validation: PASS")

    # Mock OAuth token caching, 401 retry-once, PENDING->SUCCEEDED polling, S-19
    calls: list[tuple[str, str]] = []
    state = {"token_count": 0, "statement_calls": 0}

    def fake_urlopen(req, timeout=0):
        calls.append((req.get_method(), req.full_url))
        if req.full_url.endswith("/oidc/v1/token"):
            state["token_count"] += 1
            body = req.data.decode("utf-8")
            assert "scope=sql%3Arestricted-query" in body
            return _FakeResponse(
                {"access_token": f"tok_{state['token_count']}", "expires_in": 3600}
            )
        if req.full_url.endswith("/api/2.0/sql/statements"):
            state["statement_calls"] += 1
            if state["statement_calls"] == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"message":"expired"}')
                )
            return _FakeResponse({"statement_id": "stmt_1", "status": {"state": "PENDING"}})
        if req.full_url.endswith("/api/2.0/sql/statements/stmt_1"):
            return _FakeResponse(
                {
                    "statement_id": "stmt_1",
                    "status": {"state": "SUCCEEDED"},
                    "manifest": {"schema": {"columns": [{"name": "ok"}]}},
                    "result": {"data_array": [["1"]]},
                }
            )
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    with patch("urllib.request.urlopen", side_effect=fake_urlopen), patch("time.sleep"):
        s19 = dt.run_readonly_sql("SELECT 1 AS ok;")
        assert "| ok |" in s19 and "| 1 |" in s19, f"S-19 failed: {s19}"
        assert state["token_count"] == 2, f"Expected token refresh on 401, got {state['token_count']}"
        print("S-19 (401 retry + PENDING polling): PASS")

        # Subsequent call reuses cached token
        tables_out = dt.list_tables()
        assert state["token_count"] == 2, "Expected cached token reuse"
        assert "| ok |" in tables_out
        print("OAuth cache reuse: PASS")

    # Ensure secrets are never present in returned text
    assert "csec_test_never_leak" not in s19
    assert "tok_2" not in s19

    # Verify agents/analyst_agent.py routes to Databricks lazily without duckdb/openai
    import agents.analyst_agent as ag
    summary = ag.get_backend_summary()
    assert summary == {"backend": "databricks", "target": "retail.bronze.jira_issues_raw"}
    assert "retail.bronze.jira_issues_raw" in ag.SYSTEM_PROMPT
    assert len(ag.TOOLS_SCHEMA) == 3
    print("analyst_agent Databricks routing: PASS")

    print("All Databricks tool verification checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
