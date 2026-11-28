"""Shared helpers: DuckDB over data/raw/orders.parquet, plus the SQL runner."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "data" / "raw" / "orders.parquet"
SQL = ROOT / "sql"


def connect():
    """In-memory DuckDB with the `raw` view and the `orders` and `promise_curve` tables."""
    if not PARQUET.exists():
        raise SystemExit("Run `python src/prepare_data.py` first.")
    con = duckdb.connect()
    con.sql(f"CREATE VIEW raw AS SELECT * FROM '{PARQUET}'")
    run_file(con, "02_orders.sql")
    run_file(con, "04_promise_scenarios.sql")
    return con


def statements(name):
    """Split a SQL file into statements, ignoring `--` comments (which may contain semicolons)."""
    text = "\n".join(line.split("--", 1)[0] for line in (SQL / name).read_text().splitlines())
    return [s.strip() for s in text.split(";") if s.strip()]


def run_file(con, name):
    out = []
    for stmt in statements(name):
        rel = con.sql(stmt)
        if rel is not None and list(rel.columns) != ["Count"]:
            out.append(rel.df())
    return out
