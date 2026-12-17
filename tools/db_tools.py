import re
import duckdb

DB_PATH = "adventureworks.duckdb"
TABLE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")

FORBIDDEN_SQL_KEYWORDS = [
    "DROP ", "DELETE ", "UPDATE ", "INSERT ", "ALTER ", "EXEC ",
    "EXECUTE ", "MERGE ", "TRUNCATE ", "CREATE ", "GRANT ", "REVOKE ",
    "ATTACH ", "DETACH ", "COPY ", "EXPORT ", "IMPORT ", "INSTALL ",
    "LOAD ", "PRAGMA", "CALL ", "SET ", "DUCKDB_", "READ_CSV",
    "READ_PARQUET", "READ_JSON", "READ_TEXT", "READ_BLOB", "GLOB(", "GETENV(",
]

_SHARED_CON: duckdb.DuckDBPyConnection | None = None
_CACHED_TABLES: str | None = None


def _get_conn() -> duckdb.DuckDBPyConnection:
    global _SHARED_CON
    if _SHARED_CON is None:
        _SHARED_CON = duckdb.connect(database=DB_PATH, read_only=True)
        _SHARED_CON.execute("SET enable_external_access = false;")
    return _SHARED_CON


def list_tables() -> str:
    """Lists all user schemas and tables in AdventureWorks (cached)."""
    global _CACHED_TABLES
    if _CACHED_TABLES is not None:
        return _CACHED_TABLES
    try:
        con = _get_conn()
        df = con.execute(
            """
            SELECT table_schema || '.' || table_name AS full_table_name
            FROM information_schema.tables
            WHERE table_schema NOT IN ('main', 'pg_catalog', 'information_schema')
            ORDER BY table_schema, table_name;
            """
        ).df()
        _CACHED_TABLES = df.to_markdown(index=False) if not df.empty else "No tables found."
        return _CACHED_TABLES
    except Exception as e:
        return f"Table Discovery Error: {str(e)}"


def get_table_schema(table_name: str) -> str:
    """Returns column names and data types for a schema-qualified table (e.g., Sales.SalesOrderHeader)."""
    clean_table = table_name.replace('"', "").replace("[", "").replace("]", "").strip()
    if "." not in clean_table:
        clean_table = f"dbo.{clean_table}"

    if not TABLE_NAME_PATTERN.match(clean_table):
        return "Schema Error: Invalid table name format. Use schema.table (letters, numbers, underscores only)."

    try:
        con = _get_conn()
        df = con.execute(f"DESCRIBE SELECT * FROM {clean_table};").df()
        return df.to_markdown(index=False)
    except Exception as e:
        return f"Schema Error: {str(e)}"


def run_readonly_sql(sql_query: str) -> str:
    """Executes a read-only SELECT or WITH query against <schema>.<table>."""
    raw = sql_query.strip().rstrip(";").strip()
    if ";" in raw:
        return "Error: Multiple SQL statements are not allowed."

    cleaned = raw.upper()
    if not (cleaned.startswith("SELECT") or cleaned.startswith("WITH")):
        return "Error: Only read-only SELECT or CTE (WITH) queries are allowed."

    if any(keyword in cleaned for keyword in FORBIDDEN_SQL_KEYWORDS):
        return "Error: Restricted SQL keyword or system function blocked."

    try:
        con = _get_conn()
        df = con.execute(raw).df()
        if df.empty:
            return "Query executed successfully, but returned 0 rows."
        return df.head(25).to_markdown(index=False)
    except Exception as e:
        return f"SQL Execution Error: {str(e)}"