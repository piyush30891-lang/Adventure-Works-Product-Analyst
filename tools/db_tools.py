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