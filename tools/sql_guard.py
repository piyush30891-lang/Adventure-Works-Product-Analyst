"""Pure-stdlib read-only SQL guardrails and Markdown table formatting.

Shared by both local DuckDB (tools/db_tools.py) and Databricks Statement
Execution API (tools/databricks_tools.py) so neither backend diverges.
"""

from __future__ import annotations

import re
from typing import Sequence

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(?:DROP|DELETE|UPDATE|INSERT|ALTER|EXEC|EXECUTE|MERGE|TRUNCATE|"
    r"CREATE|GRANT|REVOKE|ATTACH|DETACH|COPY|EXPORT|IMPORT|INSTALL|LOAD|"
    r"PRAGMA|CALL|SET)\b"
    r"|DUCKDB_"
    r"|READ_CSV|READ_PARQUET|READ_JSON|READ_TEXT|READ_BLOB"
    r"|\bGLOB\s*\("
    r"|\bGETENV\s*\(",
    re.IGNORECASE,
)


def validate_readonly_sql(sql_query: str) -> tuple[str | None, str | None]:
    """Validate that sql_query is a single read-only SELECT/WITH statement.

    Returns (sanitized_sql, None) when valid, or (None, error_message) when rejected.
    """
    raw = sql_query.strip().rstrip(";").strip()
    if ";" in raw:
        return None, "Error: Multiple SQL statements are not allowed."

    cleaned = raw.upper()
    if not (cleaned.startswith("SELECT") or cleaned.startswith("WITH")):
        return None, "Error: Only read-only SELECT or CTE (WITH) queries are allowed."

    if FORBIDDEN_SQL_PATTERN.search(cleaned):
        return None, "Error: Restricted SQL keyword or system function blocked."

    return raw, None


def _format_cell(value: object) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    return text.replace("|", "\\|")


def format_markdown_table(
    columns: Sequence[str],
    rows: Sequence[Sequence[object]],
    max_rows: int = 25,
) -> str:
    """Format tabular rows as a bounded GitHub-flavored Markdown table."""
    if not rows:
        return "Query executed successfully, but returned 0 rows."

    headers = [_format_cell(c) for c in columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows[:max_rows]:
        cells = [_format_cell(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
