"""Single-source-of-truth operational and SLA metrics over CivicPulse DuckDB warehouse.

Every core KPI is defined once in this module so downstream validation, ML features,
reports, and dashboards share identical definitions and aggregations.

Notes on source data assumptions:
- Hold handling: Raw AEFS exports expose ``STATUS = 'ON HOLD'`` without separate
  hold start/end timestamps. Accordingly, SLA compliance *including hold* includes
  ``ON HOLD`` tickets in the contracted-request denominator, whereas *excluding hold*
  removes ``ON HOLD`` tickets from the denominator.
- Penalty statement: ``AEFS_report_formats.pdf`` is not present in the workspace;
  ``get_monthly_site_penalty_statement`` uses ``fact_requests.is_sla_breached``
  (completed requests exceeding ``sla_target_hrs`` on elapsed clock hours) and caps
  each site's monthly gross penalty at ``dim_site.monthly_cap_rs``.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Sequence

import duckdb
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT_DIR / "data" / "processed" / "civicpulse.duckdb"

ALLOWED_GROUP_COLS = {
    "site_name",
    "request_month",
    "mapped_priority",
    "category_name",
    "source_channel",
}


def get_connection(
    db_path: Path | str = DEFAULT_DB_PATH,
    read_only: bool = True,
) -> duckdb.DuckDBPyConnection:
    """Opens a DuckDB connection to the CivicPulse warehouse."""
    resolved = Path(db_path)
    if not resolved.exists():
        raise FileNotFoundError(f"DuckDB warehouse not found: {resolved}")
    return duckdb.connect(str(resolved), read_only=read_only)


def _validate_group_by(group_by: Sequence[str] | None) -> list[str]:
    """Validates dimension columns requested for grouping."""
    if not group_by:
        return []
    cols = list(dict.fromkeys(group_by))
    invalid = [c for c in cols if c not in ALLOWED_GROUP_COLS]
    if invalid:
        raise ValueError(
            f"Unsupported group_by column(s): {invalid}. Allowed: {sorted(ALLOWED_GROUP_COLS)}"
        )
    return cols


def _build_filter_clause(
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    table_alias: str = "f",
) -> tuple[str, list[object]]:
    """Builds parameterized WHERE conditions for common dimensional filters."""
    clauses: list[str] = []
    params: list[object] = []
    prefix = f"{table_alias}." if table_alias else ""

    if site_name is not None:
        clauses.append(f"{prefix}site_name = ?")
        params.append(site_name)
    if request_month is not None:
        clauses.append(f"{prefix}request_month = ?")
        params.append(request_month)
    if mapped_priority is not None:
        clauses.append(f"{prefix}mapped_priority = ?")
        params.append(mapped_priority)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _execute_df(
    sql: str,
    params: Sequence[object] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Executes a SQL query using an existing connection or a managed read-only one."""
    owns_con = con is None
    conn = get_connection(db_path=db_path, read_only=True) if owns_con else con
    try:
        return conn.execute(sql, list(params or [])).df()
    finally:
        if owns_con:
            conn.close()


def get_request_volume(
    group_by: Sequence[str] | None = None,
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 1: Request volume broken down into raised, completed, and open counts."""
    dims = _validate_group_by(group_by)
    where_sql, params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        mapped_priority=mapped_priority,
        table_alias="",
    )

    select_dims = ", ".join(dims) + ", " if dims else ""
    group_sql = f"GROUP BY {', '.join(dims)}" if dims else ""
    order_sql = f"ORDER BY {', '.join(dims)}" if dims else ""

    sql = f"""
        SELECT
            {select_dims}
            COUNT(*)::BIGINT AS requests_raised,
            COUNT(*) FILTER (WHERE is_completed)::BIGINT AS requests_completed,
            COUNT(*) FILTER (WHERE NOT is_completed)::BIGINT AS requests_open,
            COUNT(*) FILTER (WHERE status = 'OPEN')::BIGINT AS status_open_count,
            COUNT(*) FILTER (WHERE status = 'ASSIGNED')::BIGINT AS status_assigned_count,
            COUNT(*) FILTER (WHERE status = 'ON HOLD')::BIGINT AS status_on_hold_count,
            ROUND(100.0 * COUNT(*) FILTER (WHERE is_completed) / NULLIF(COUNT(*), 0), 2) AS completion_rate_pct
        FROM fact_requests
        {where_sql}
        {group_sql}
        {order_sql}
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def get_resolution_time_stats(
    group_by: Sequence[str] | None = None,
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 2: Median and 90th percentile time-to-complete (hours) over completed requests."""
    dims = _validate_group_by(group_by)
    where_sql, params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        mapped_priority=mapped_priority,
        table_alias="",
    )
    completed_filter = "WHERE is_completed" if not where_sql else f"{where_sql} AND is_completed"

    select_dims = ", ".join(dims) + ", " if dims else ""
    group_sql = f"GROUP BY {', '.join(dims)}" if dims else ""
    order_sql = f"ORDER BY {', '.join(dims)}" if dims else ""

    sql = f"""
        SELECT
            {select_dims}
            COUNT(*)::BIGINT AS completed_requests,
            ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY resolution_hrs), 2) AS median_ttc_hrs,
            ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY resolution_hrs), 2) AS p90_ttc_hrs,
            ROUND(AVG(resolution_hrs), 2) AS mean_ttc_hrs
        FROM fact_requests
        {completed_filter}
        {group_sql}
        {order_sql}
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def get_open_backlog_stats(
    as_of_ts: datetime | str | None = None,
    group_by: Sequence[str] | None = None,
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 3: Open backlog count and age (hours) relative to ``as_of_ts``.

    When ``as_of_ts`` is omitted, defaults to ``MAX(raised_ts)`` in ``fact_requests``
    so backlog ages remain reproducible for the latest ingested data snapshot.
    """
    dims = _validate_group_by(group_by)
    where_sql, filter_params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        mapped_priority=mapped_priority,
        table_alias="",
    )
    open_filter = "WHERE NOT is_completed" if not where_sql else f"{where_sql} AND NOT is_completed"

    select_dims = ", ".join(dims) + ", " if dims else ""
    group_sql = f"GROUP BY {', '.join(dims)}" if dims else ""
    order_sql = f"ORDER BY {', '.join(dims)}" if dims else ""

    as_of_expr = "CAST(? AS TIMESTAMP)" if as_of_ts is not None else "(SELECT MAX(raised_ts) FROM fact_requests)"
    params: list[object] = []
    if as_of_ts is not None:
        as_of_value = as_of_ts.isoformat(sep=" ") if isinstance(as_of_ts, datetime) else str(as_of_ts)
        params.append(as_of_value)
    params.extend(filter_params)

    sql = f"""
        WITH ref AS (
            SELECT {as_of_expr} AS as_of_ts
        ),
        open_items AS (
            SELECT
                f.*,
                r.as_of_ts,
                GREATEST(DATE_DIFF('second', f.raised_ts, r.as_of_ts) / 3600.0, 0.0) AS age_hrs
            FROM fact_requests f
            CROSS JOIN ref r
            {open_filter.replace('WHERE ', 'WHERE ', 1)}
        )
        SELECT
            {select_dims}
            MAX(as_of_ts) AS as_of_ts,
            COUNT(*)::BIGINT AS open_backlog_count,
            COUNT(*) FILTER (WHERE status = 'ON HOLD')::BIGINT AS on_hold_count,
            ROUND(AVG(age_hrs), 2) AS avg_backlog_age_hrs,
            ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY age_hrs), 2) AS median_backlog_age_hrs,
            ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY age_hrs), 2) AS p90_backlog_age_hrs,
            ROUND(MAX(age_hrs), 2) AS max_backlog_age_hrs
        FROM open_items
        {group_sql}
        {order_sql}
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def get_sla_compliance(
    group_by: Sequence[str] | None = None,
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 4: Share of contracted requests completed within SLA (including & excluding hold).

    Evaluated over requests belonging to contracted sites (``sla_target_hrs IS NOT NULL``):
    - ``sla_share_incl_hold_pct``: completed within SLA / all contracted requests.
    - ``sla_share_excl_hold_pct``: completed within SLA / contracted requests with ``status != 'ON HOLD'``.
    - ``sla_share_of_completed_pct``: completed within SLA / completed contracted requests.
    """
    dims = _validate_group_by(group_by)
    where_sql, params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        mapped_priority=mapped_priority,
        table_alias="",
    )
    sla_filter = (
        "WHERE sla_target_hrs IS NOT NULL"
        if not where_sql
        else f"{where_sql} AND sla_target_hrs IS NOT NULL"
    )

    select_dims = ", ".join(dims) + ", " if dims else ""
    group_sql = f"GROUP BY {', '.join(dims)}" if dims else ""
    order_sql = f"ORDER BY {', '.join(dims)}" if dims else ""

    sql = f"""
        SELECT
            {select_dims}
            COUNT(*)::BIGINT AS contracted_requests_incl_hold,
            COUNT(*) FILTER (WHERE status != 'ON HOLD')::BIGINT AS contracted_requests_excl_hold,
            COUNT(*) FILTER (WHERE status = 'ON HOLD')::BIGINT AS on_hold_requests,
            COUNT(*) FILTER (WHERE is_completed)::BIGINT AS completed_contracted_requests,
            COUNT(*) FILTER (WHERE is_completed AND NOT is_sla_breached)::BIGINT AS completed_within_sla,
            ROUND(
                100.0 * COUNT(*) FILTER (WHERE is_completed AND NOT is_sla_breached)
                / NULLIF(COUNT(*), 0),
                2
            ) AS sla_share_incl_hold_pct,
            ROUND(
                100.0 * COUNT(*) FILTER (WHERE is_completed AND NOT is_sla_breached)
                / NULLIF(COUNT(*) FILTER (WHERE status != 'ON HOLD'), 0),
                2
            ) AS sla_share_excl_hold_pct,
            ROUND(
                100.0 * COUNT(*) FILTER (WHERE is_completed AND NOT is_sla_breached)
                / NULLIF(COUNT(*) FILTER (WHERE is_completed), 0),
                2
            ) AS sla_share_of_completed_pct
        FROM fact_requests
        {sla_filter}
        {group_sql}
        {order_sql}
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def get_monthly_site_penalty_statement(
    request_month: str | None = None,
    site_name: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 5: Monthly penalty statement per contracted site with monthly cap applied.

    Computes P1/P2/P3 SLA breach counts and gross penalties for each contracted site
    and month, then caps ``net_payable_penalty_rs`` at ``dim_site.monthly_cap_rs``.
    """
    clauses: list[str] = []
    params: list[object] = []
    if request_month is not None:
        clauses.append("m.request_month = ?")
        params.append(request_month)
    if site_name is not None:
        clauses.append("s.site_name = ?")
        params.append(site_name)

    extra_filter = f"AND {' AND '.join(clauses)}" if clauses else ""

    sql = f"""
        WITH active_months AS (
            SELECT DISTINCT request_month
            FROM fact_requests
        ),
        breach_agg AS (
            SELECT
                request_month,
                site_name,
                COUNT(*)::BIGINT AS total_requests,
                COUNT(*) FILTER (WHERE is_completed)::BIGINT AS completed_requests,
                COUNT(*) FILTER (WHERE is_sla_breached AND mapped_priority = 'P1')::BIGINT AS p1_breaches,
                COUNT(*) FILTER (WHERE is_sla_breached AND mapped_priority = 'P2')::BIGINT AS p2_breaches,
                COUNT(*) FILTER (WHERE is_sla_breached AND mapped_priority = 'P3')::BIGINT AS p3_breaches,
                COUNT(*) FILTER (WHERE is_sla_breached)::BIGINT AS total_breaches,
                COALESCE(SUM(penalty_rate_rs) FILTER (WHERE is_sla_breached AND mapped_priority = 'P1'), 0)::BIGINT AS p1_penalty_rs,
                COALESCE(SUM(penalty_rate_rs) FILTER (WHERE is_sla_breached AND mapped_priority = 'P2'), 0)::BIGINT AS p2_penalty_rs,
                COALESCE(SUM(penalty_rate_rs) FILTER (WHERE is_sla_breached AND mapped_priority = 'P3'), 0)::BIGINT AS p3_penalty_rs,
                COALESCE(SUM(penalty_rate_rs) FILTER (WHERE is_sla_breached), 0)::BIGINT AS gross_penalty_rs
            FROM fact_requests
            WHERE sla_target_hrs IS NOT NULL
            GROUP BY request_month, site_name
        )
        SELECT
            m.request_month,
            s.site_name,
            s.hours_basis,
            COALESCE(b.total_requests, 0)::BIGINT AS total_requests,
            COALESCE(b.completed_requests, 0)::BIGINT AS completed_requests,
            COALESCE(b.p1_breaches, 0)::BIGINT AS p1_breaches,
            COALESCE(b.p2_breaches, 0)::BIGINT AS p2_breaches,
            COALESCE(b.p3_breaches, 0)::BIGINT AS p3_breaches,
            COALESCE(b.total_breaches, 0)::BIGINT AS total_breaches,
            COALESCE(b.p1_penalty_rs, 0)::BIGINT AS p1_penalty_rs,
            COALESCE(b.p2_penalty_rs, 0)::BIGINT AS p2_penalty_rs,
            COALESCE(b.p3_penalty_rs, 0)::BIGINT AS p3_penalty_rs,
            COALESCE(b.gross_penalty_rs, 0)::BIGINT AS gross_penalty_rs,
            s.monthly_cap_rs::BIGINT AS monthly_cap_rs,
            LEAST(COALESCE(b.gross_penalty_rs, 0), s.monthly_cap_rs)::BIGINT AS net_payable_penalty_rs,
            GREATEST(COALESCE(b.gross_penalty_rs, 0) - s.monthly_cap_rs, 0)::BIGINT AS cap_savings_rs,
            (COALESCE(b.gross_penalty_rs, 0) > s.monthly_cap_rs) AS is_cap_applied
        FROM active_months m
        CROSS JOIN dim_site s
        LEFT JOIN breach_agg b
            ON m.request_month = b.request_month
            AND s.site_name = b.site_name
        WHERE s.is_contracted
        {extra_filter}
        ORDER BY m.request_month, s.site_name
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def _run_cli_verification() -> None:
    """Runs all 5 core measures, validates invariants, and prints sample outputs."""
    con = get_connection(read_only=True)
    try:
        print("=== 1. Overall Request Volume ===")
        vol_overall = get_request_volume(con=con)
        print(vol_overall.to_string(index=False))
        assert int(vol_overall.loc[0, "requests_raised"]) == (
            int(vol_overall.loc[0, "requests_completed"]) + int(vol_overall.loc[0, "requests_open"])
        )

        print("\n=== 1b. Request Volume by Priority ===")
        vol_prio = get_request_volume(group_by=["mapped_priority"], con=con)
        print(vol_prio.to_string(index=False))

        print("\n=== 2. Time to Complete (Hours) by Priority ===")
        ttc_prio = get_resolution_time_stats(group_by=["mapped_priority"], con=con)
        print(ttc_prio.to_string(index=False))
        assert (ttc_prio["p90_ttc_hrs"] >= ttc_prio["median_ttc_hrs"]).all()

        print("\n=== 3. Open Backlog Count & Age (Overall) ===")
        backlog_overall = get_open_backlog_stats(con=con)
        print(backlog_overall.to_string(index=False))
        assert int(backlog_overall.loc[0, "open_backlog_count"]) == int(
            vol_overall.loc[0, "requests_open"]
        )

        print("\n=== 4. SLA Compliance Share (Incl. vs Excl. Hold) ===")
        sla_overall = get_sla_compliance(con=con)
        print(sla_overall.to_string(index=False))
        assert float(sla_overall.loc[0, "sla_share_excl_hold_pct"]) >= float(
            sla_overall.loc[0, "sla_share_incl_hold_pct"]
        )

        print("\n=== 4b. SLA Compliance by Priority ===")
        sla_prio = get_sla_compliance(group_by=["mapped_priority"], con=con)
        print(sla_prio.to_string(index=False))

        print("\n=== 5. Monthly Site Penalty Statement (Sample: 2026-10) ===")
        penalties_oct = get_monthly_site_penalty_statement(request_month="2026-10", con=con)
        print(penalties_oct.to_string(index=False))
        assert (penalties_oct["net_payable_penalty_rs"] <= penalties_oct["monthly_cap_rs"]).all()
        assert (
            penalties_oct["net_payable_penalty_rs"] + penalties_oct["cap_savings_rs"]
            == penalties_oct["gross_penalty_rs"]
        ).all()

        penalties_all = get_monthly_site_penalty_statement(con=con)
        capped_rows = int(penalties_all["is_cap_applied"].sum())
        total_gross = int(penalties_all["gross_penalty_rs"].sum())
        total_net = int(penalties_all["net_payable_penalty_rs"].sum())
        print(
            f"\n[OK] All measure checks passed | statement_rows={len(penalties_all)} "
            f"| capped_site_months={capped_rows} | gross_rs={total_gross:,} | net_rs={total_net:,}"
        )
    finally:
        con.close()


if __name__ == "__main__":
    _run_cli_verification()
