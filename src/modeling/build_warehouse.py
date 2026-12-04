from pathlib import Path
import duckdb

ROOT_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
SQL_DIR = ROOT_DIR / "sql"

DB_PATH = PROCESSED_DIR / "civicpulse.duckdb"
REQUESTS_PARQUET = PROCESSED_DIR / "requests_clean.parquet"
TARGETS_PARQUET = PROCESSED_DIR / "dim_targets.parquet"

MODEL_ORDER = [
    "dim_category.sql",
    "dim_site.sql",
    "dim_calendar.sql",
    "fact_requests.sql",
    "daily_site_summary.sql",
]


def stage_sources(con: duckdb.DuckDBPyConnection) -> None:
    """Stages cleaned Parquet files as stg_requests and stg_targets views in DuckDB."""
    sources = {
        "stg_requests": REQUESTS_PARQUET,
        "stg_targets": TARGETS_PARQUET,
    }
    for view_name, parquet_path in sources.items():
        if not parquet_path.exists():
            raise FileNotFoundError(f"Missing staging parquet file: {parquet_path}")
        posix_path = parquet_path.as_posix().replace("'", "''")
        con.execute(f"DROP TABLE IF EXISTS {view_name};")
        con.execute(
            f"CREATE OR REPLACE VIEW {view_name} AS SELECT * FROM read_parquet('{posix_path}');"
        )
        row_count = con.execute(f"SELECT COUNT(*) FROM {view_name};").fetchone()[0]
        print(f"[STAGED] {view_name}: {row_count} rows")


def run_sql_models(con: duckdb.DuckDBPyConnection) -> None:
    """Executes warehouse SQL model files in dependency order."""
    for sql_file in MODEL_ORDER:
        sql_path = SQL_DIR / sql_file
        if not sql_path.exists():
            raise FileNotFoundError(f"Missing SQL model file: {sql_path}")

        table_name = sql_path.stem
        # Drop any pre-existing view (e.g. fact_requests view from ingestion) before CREATE OR REPLACE TABLE
        con.execute(f"DROP VIEW IF EXISTS {table_name};")

        sql_text = sql_path.read_text(encoding="utf-8")
        con.execute(sql_text)

        row_count = con.execute(f"SELECT COUNT(*) FROM {table_name};").fetchone()[0]
        print(f"[BUILT]  {table_name}: {row_count} rows (from {sql_file})")


def build_warehouse() -> None:
    """Stages raw cleaned Parquet sources and builds all DuckDB warehouse models."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    try:
        stage_sources(con)
        run_sql_models(con)
    finally:
        con.close()
    print(f"\n[OK] Warehouse build complete: {DB_PATH}")


if __name__ == "__main__":
    build_warehouse()
