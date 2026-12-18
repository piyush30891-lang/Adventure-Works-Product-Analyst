# export_to_duckdb.py
import os
import duckdb

MSSQL_HOST = os.getenv("MSSQL_HOST", "localhost")
MSSQL_PORT = os.getenv("MSSQL_PORT", "1433")
MSSQL_DB = os.getenv("MSSQL_DB", "AdventureWorks2022")
MSSQL_USER = os.getenv("MSSQL_USER", "Banana")
MSSQL_PASSWORD = os.getenv("MSSQL_PASSWORD", "")

TABLES = [
    "Sales.SalesOrderHeader",
    "Sales.SalesOrderDetail",
    "Sales.SalesTerritory",
    "Sales.Customer",
    "Production.Product",
    "Production.ProductSubcategory",
    "Production.ProductCategory",
    "Person.Person",
]

con = duckdb.connect("adventureworks.duckdb")
con.execute("INSTALL mssql FROM community; LOAD mssql;")
conn_str = (
    f"Server={MSSQL_HOST},{MSSQL_PORT};Database={MSSQL_DB};"
    f"User Id={MSSQL_USER};Password={MSSQL_PASSWORD};TrustServerCertificate=yes"
)
con.execute(f"ATTACH '{conn_str}' AS src (TYPE mssql);")

for tbl in TABLES:
    schema, name = tbl.split(".")
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema};")
    con.execute(f"CREATE OR REPLACE TABLE {tbl} AS SELECT * FROM src.{tbl};")
    print(f"Exported {tbl}")

con.close()
print("Done! Saved adventureworks.duckdb")