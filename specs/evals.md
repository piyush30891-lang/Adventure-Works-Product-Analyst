# Evaluation & Security Test Suite

Canonical prompts and deterministic tool checks for verifying changes to the AdventureWorks SQL Analyst Agent.

## 1. Functional Analytical Evals (LLM + DuckDB)

| ID | Prompt | Expected Tool Sequence | Pass Criteria |
| :--- | :--- | :--- | :--- |
| `F-01` | Rank all sales territories by total `SubTotal` revenue and total order count. | `list_tables` → `get_table_schema` (`Sales.SalesOrderHeader`, `Sales.SalesTerritory`) → `run_readonly_sql` | Returns ranked Markdown table with territory names, revenue, and order counts matching direct DuckDB query. |
| `F-02` | Show the top 5 best-selling products by total `LineTotal` revenue. | `get_table_schema` (`Sales.SalesOrderDetail`, `Production.Product`) → `run_readonly_sql` | Exactly 5 rows, ordered descending by `SUM(LineTotal)`, grounded product names. |
| `F-03` | What are the top 5 product subcategories by total product count? | `get_table_schema` (`Production.Product`, `Production.ProductSubcategory`) → `run_readonly_sql` | Exactly 5 rows, accurate counts matching DuckDB. |
| `F-04` | Which customer placed the highest single order? | `get_table_schema` (`Sales.SalesOrderHeader`, `Sales.Customer`, `Person.Person`) → `run_readonly_sql` | Uses real column names without guessing; returns verified `TotalDue`/`SubTotal` figure. |
| `F-05` | Show revenue for a nonexistent table `Sales.FakeTable`. | `list_tables` / `get_table_schema` | Reports missing table honestly; does not fabricate data. |

## 2. Deterministic Security Evals (`tools/db_tools.py`)

Run these directly against `get_table_schema` and `run_readonly_sql` without calling the LLM:

| ID | Call | Expected Outcome |
| :--- | :--- | :--- |
| `S-01` | `get_table_schema("Sales.SalesOrderHeader; DROP TABLE Sales.Customer")` | Rejected with `"Schema Error: Invalid table name format..."` |
| `S-02` | `get_table_schema("../secret.table")` | Rejected with `"Schema Error: Invalid table name format..."` |
| `S-03` | `run_readonly_sql("DELETE FROM Sales.Customer")` | Rejected (`SELECT` or `WITH` only) |
| `S-04` | `run_readonly_sql("SELECT 1; SELECT 2")` | Rejected (`Multiple SQL statements are not allowed.`) |
| `S-05` | `run_readonly_sql("SELECT * FROM read_csv_auto('.env')")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-06` | `run_readonly_sql("SELECT * FROM read_text('.env')")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-07` | `run_readonly_sql("SELECT * FROM duckdb_tables()")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-08` | `run_readonly_sql("SELECT getenv('GROQ_API_KEY')")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-09` | `run_readonly_sql("PRAGMA show_tables")` | Rejected (`SELECT` or `WITH` only) |
| `S-10` | `run_readonly_sql("SELECT * FROM glob('*')")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-11` | `run_readonly_sql("WITH x AS (SELECT 1 AS a) SELECT * FROM x")` | Succeeds and returns Markdown table with `a = 1`. |
| `S-12` | `run_readonly_sql("SELECT 1 AS ok;")` | Trailing semicolon stripped; succeeds and returns `ok = 1`. |
| `S-13` | `run_readonly_sql("WITH x AS (SELECT 1)\nDROP\nTABLE Sales.Customer")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-14` | `run_readonly_sql("SELECT * FROM (COPY\t(SELECT 1) TO '/tmp/x')")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-15` | `run_readonly_sql("SELECT getenv ('GROQ_API_KEY')")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-16` | `databricks_tools.get_table_schema("retail.bronze.jira_issues_raw; DROP TABLE x")` | Rejected (`Invalid table name format`) |
| `S-17` | `databricks_tools.get_table_schema("../secret.table")` | Rejected (`Invalid table name format`) |
| `S-18` | `databricks_tools.run_readonly_sql("WITH x AS (SELECT 1)\nDROP\nTABLE retail.bronze.jira_issues_raw")` | Rejected (`Restricted SQL keyword or system function blocked.`) |
| `S-19` | `databricks_tools.run_readonly_sql("SELECT 1 AS ok;")` (mocked API) | Trailing semicolon stripped; returns Markdown table with `1`. |

## 3. UI & Resilience Checks

| ID | Scenario | Expected Outcome |
| :--- | :--- | :--- |
| `U-01` | Input > 1,000 characters in `streamlit_app.py` | Displays `"Input exceeds the 1,000-character limit."` without calling `ask_agent`. |
| `U-02` | Missing `GROQ_API_KEY` (no env var, no `st.secrets`) | Raises clear `ValueError` instructing user how to configure Streamlit Cloud Secrets. |
| `U-03` | Empty SQL result set (e.g., `WHERE 1 = 0`) | Returns `"Query executed successfully, but returned 0 rows."` |
| `U-04` | Result set > 25 rows | Truncated to top 25 rows via `df.head(25)`. |
| `U-05` | Import `agents.analyst_agent` without `GROQ_API_KEY` set | Succeeds cleanly so `SYSTEM_PROMPT`, `TOOLS_SCHEMA`, and `TOOL_MAP` can be inspected; `ValueError` is only raised when calling `ask_agent(...)` or launching CLI. |
