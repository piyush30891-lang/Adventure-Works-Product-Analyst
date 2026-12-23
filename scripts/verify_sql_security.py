"""Deterministic SQL security checks (S-01 through S-15) for tools/db_tools.py.

Runs cross-platform (Linux, macOS, Windows) without calling any LLM API or
modifying adventureworks.duckdb.
"""

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.db_tools import get_table_schema, list_tables, run_readonly_sql  # noqa: E402


def main() -> int:
    cases = [
        ("S-01", get_table_schema("Sales.SalesOrderHeader; DROP TABLE Sales.Customer"), "Invalid table name format"),
        ("S-02", get_table_schema("../secret.table"), "Invalid table name format"),
        ("S-03", run_readonly_sql("DELETE FROM Sales.Customer"), "Only read-only SELECT"),
        ("S-04", run_readonly_sql("SELECT 1; SELECT 2"), "Multiple SQL statements"),
        ("S-05", run_readonly_sql("SELECT * FROM read_csv_auto('.env')"), "Restricted SQL keyword"),
        ("S-06", run_readonly_sql("SELECT * FROM read_text('.env')"), "Restricted SQL keyword"),
        ("S-07", run_readonly_sql("SELECT * FROM duckdb_tables()"), "Restricted SQL keyword"),
        ("S-08", run_readonly_sql("SELECT getenv('GROQ_API_KEY')"), "Restricted SQL keyword"),
        ("S-09", run_readonly_sql("PRAGMA show_tables"), "Only read-only SELECT"),
        ("S-10", run_readonly_sql("SELECT * FROM glob('*')"), "Restricted SQL keyword"),
        ("S-11", run_readonly_sql("WITH x AS (SELECT 1 AS a) SELECT * FROM x"), "| 1"),
        ("S-12", run_readonly_sql("SELECT 1 AS ok;"), "| 1"),
        ("S-13", run_readonly_sql("WITH x AS (SELECT 1)\nDROP\nTABLE Sales.Customer"), "Restricted SQL keyword"),
        ("S-14", run_readonly_sql("SELECT * FROM (COPY\t(SELECT 1) TO '/tmp/x')"), "Restricted SQL keyword"),
        ("S-15", run_readonly_sql("SELECT getenv ('GROQ_API_KEY')"), "Restricted SQL keyword"),
    ]

    failed: list[str] = []
    for cid, output, expected in cases:
        ok = expected in output
        status = "PASS" if ok else "FAIL"
        print(f"{cid}: {status} -> {output[:120]!r}")
        if not ok:
            failed.append(cid)

    tables_preview = list_tables().splitlines()[:3]
    print("list_tables preview:", tables_preview)

    if failed:
        print(f"Failed checks: {failed}", file=sys.stderr)
        return 1

    print(f"All {len(cases)} security checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
