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

from datetime import date, datetime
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


def _normalize_date_param(value: date | datetime | str | None) -> str | None:
    """Converts a date/datetime/string value to ISO YYYY-MM-DD."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _merge_single_and_seq(single: str | None, seq: Sequence[str] | None) -> list[str]:
    """Combines optional single-value and sequence filters into a deduplicated list."""
    items: list[str] = []
    if single is not None:
        items.append(single)
    if seq:
        items.extend(seq)
    return list(dict.fromkeys(items))


def _build_filter_clause(
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
    table_alias: str = "f",
) -> tuple[str, list[object]]:
    """Builds parameterized WHERE conditions for common dimensional and date filters."""
    clauses: list[str] = []
    params: list[object] = []
    prefix = f"{table_alias}." if table_alias else ""

    sites = _merge_single_and_seq(site_name, site_names)
    if sites:
        placeholders = ", ".join(["?"] * len(sites))
        clauses.append(f"{prefix}site_name IN ({placeholders})")
        params.extend(sites)

    if category_names:
        cats = list(dict.fromkeys(category_names))
        placeholders = ", ".join(["?"] * len(cats))
        clauses.append(f"{prefix}category_name IN ({placeholders})")
        params.extend(cats)

    priorities = _merge_single_and_seq(mapped_priority, mapped_priorities)
    if priorities:
        placeholders = ", ".join(["?"] * len(priorities))
        clauses.append(f"{prefix}mapped_priority IN ({placeholders})")
        params.extend(priorities)

    if request_month is not None:
        clauses.append(f"{prefix}request_month = ?")
        params.append(request_month)

    start_iso = _normalize_date_param(start_date)
    if start_iso is not None:
        clauses.append(f"{prefix}raised_date >= CAST(? AS DATE)")
        params.append(start_iso)

    end_iso = _normalize_date_param(end_date)
    if end_iso is not None:
        clauses.append(f"{prefix}raised_date <= CAST(? AS DATE)")
        params.append(end_iso)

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


def get_filter_options(
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> dict[str, object]:
    """Returns available date bounds and dimension values for interactive filters."""
    bounds = _execute_df(
        "SELECT MIN(raised_date) AS min_date, MAX(raised_date) AS max_date FROM fact_requests;",
        db_path=db_path,
        con=con,
    )
    sites = _execute_df(
        "SELECT site_name FROM dim_site ORDER BY is_contracted DESC, site_name;",
        db_path=db_path,
        con=con,
    )["site_name"].tolist()
    categories = _execute_df(
        "SELECT category_name FROM dim_category ORDER BY mapped_priority, category_name;",
        db_path=db_path,
        con=con,
    )["category_name"].tolist()
    priorities = _execute_df(
        "SELECT DISTINCT mapped_priority FROM dim_category ORDER BY mapped_priority;",
        db_path=db_path,
        con=con,
    )["mapped_priority"].tolist()
    months = _execute_df(
        "SELECT DISTINCT request_month FROM fact_requests ORDER BY request_month;",
        db_path=db_path,
        con=con,
    )["request_month"].tolist()

    return {
        "min_date": pd.to_datetime(bounds.loc[0, "min_date"]).date(),
        "max_date": pd.to_datetime(bounds.loc[0, "max_date"]).date(),
        "sites": sites,
        "categories": categories,
        "priorities": priorities,
        "months": months,
    }


def get_request_volume(
    group_by: Sequence[str] | None = None,
    site_name: str | None = None,
    request_month: str | None = None,
    mapped_priority: str | None = None,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 1: Request volume broken down into raised, completed, and open counts."""
    dims = _validate_group_by(group_by)
    where_sql, params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        mapped_priority=mapped_priority,
        start_date=start_date,
        end_date=end_date,
        site_names=site_names,
        category_names=category_names,
        mapped_priorities=mapped_priorities,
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
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 2: Median and 90th percentile time-to-complete (hours) over completed requests."""
    dims = _validate_group_by(group_by)
    where_sql, params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        mapped_priority=mapped_priority,
        start_date=start_date,
        end_date=end_date,
        site_names=site_names,
        category_names=category_names,
        mapped_priorities=mapped_priorities,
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
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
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
        start_date=start_date,
        end_date=end_date,
        site_names=site_names,
        category_names=category_names,
        mapped_priorities=mapped_priorities,
        table_alias="f",
    )
    open_filter = (
        "WHERE NOT f.is_completed" if not where_sql else f"{where_sql} AND NOT f.is_completed"
    )

    select_dims = ", ".join(dims) + ", " if dims else ""
    group_sql = f"GROUP BY {', '.join(dims)}" if dims else ""
    order_sql = f"ORDER BY {', '.join(dims)}" if dims else ""

    as_of_expr = (
        "CAST(? AS TIMESTAMP)"
        if as_of_ts is not None
        else "(SELECT MAX(raised_ts) FROM fact_requests)"
    )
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
            {open_filter}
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
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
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
        start_date=start_date,
        end_date=end_date,
        site_names=site_names,
        category_names=category_names,
        mapped_priorities=mapped_priorities,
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
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Metric 5: Monthly penalty statement per contracted site with monthly cap applied.

    Computes P1/P2/P3 SLA breach counts and gross penalties for each contracted site
    and month, then caps ``net_payable_penalty_rs`` at ``dim_site.monthly_cap_rs``.
    """
    req_where_sql, req_params = _build_filter_clause(
        site_name=site_name,
        request_month=request_month,
        start_date=start_date,
        end_date=end_date,
        site_names=site_names,
        category_names=category_names,
        mapped_priorities=mapped_priorities,
        table_alias="",
    )
    sla_req_filter = (
        "WHERE sla_target_hrs IS NOT NULL"
        if not req_where_sql
        else f"{req_where_sql} AND sla_target_hrs IS NOT NULL"
    )

    month_clauses: list[str] = []
    month_params: list[object] = []
    if request_month is not None:
        month_clauses.append("request_month = ?")
        month_params.append(request_month)
    start_iso = _normalize_date_param(start_date)
    if start_iso is not None:
        month_clauses.append("raised_date >= CAST(? AS DATE)")
        month_params.append(start_iso)
    end_iso = _normalize_date_param(end_date)
    if end_iso is not None:
        month_clauses.append("raised_date <= CAST(? AS DATE)")
        month_params.append(end_iso)
    month_filter = f"WHERE {' AND '.join(month_clauses)}" if month_clauses else ""

    sites = _merge_single_and_seq(site_name, site_names)
    site_params: list[object] = []
    site_filter = ""
    if sites:
        placeholders = ", ".join(["?"] * len(sites))
        site_filter = f"AND s.site_name IN ({placeholders})"
        site_params.extend(sites)

    params = [*month_params, *req_params, *site_params]

    sql = f"""
        WITH active_months AS (
            SELECT DISTINCT request_month
            FROM fact_requests
            {month_filter}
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
            {sla_req_filter}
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
        {site_filter}
        ORDER BY m.request_month, s.site_name
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def get_daily_volume_and_backlog_trend(
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    mapped_priorities: Sequence[str] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Returns daily raised/completed volume and end-of-day open backlog trend."""
    # Filter dimensional attributes across all history so cumulative backlog is exact.
    dim_where_sql, dim_params = _build_filter_clause(
        site_names=site_names,
        category_names=category_names,
        mapped_priorities=mapped_priorities,
        table_alias="",
    )

    range_clauses: list[str] = []
    range_params: list[object] = []
    start_iso = _normalize_date_param(start_date)
    if start_iso is not None:
        range_clauses.append("cal_date >= CAST(? AS DATE)")
        range_params.append(start_iso)
    end_iso = _normalize_date_param(end_date)
    if end_iso is not None:
        range_clauses.append("cal_date <= CAST(? AS DATE)")
        range_params.append(end_iso)
    range_sql = f"WHERE {' AND '.join(range_clauses)}" if range_clauses else ""

    params = [*dim_params, *range_params]

    sql = f"""
        WITH filtered AS (
            SELECT
                raised_date,
                completed_date,
                is_completed,
                is_sla_breached
            FROM fact_requests
            {dim_where_sql}
        ),
        daily_raised AS (
            SELECT
                raised_date AS cal_date,
                COUNT(*)::BIGINT AS requests_raised,
                COUNT(*) FILTER (WHERE is_sla_breached)::BIGINT AS sla_breached_cohort
            FROM filtered
            GROUP BY raised_date
        ),
        daily_completed AS (
            SELECT
                completed_date AS cal_date,
                COUNT(*)::BIGINT AS requests_completed
            FROM filtered
            WHERE is_completed
            GROUP BY completed_date
        ),
        active_cal AS (
            SELECT cal_date
            FROM dim_calendar
            WHERE cal_date <= (SELECT MAX(raised_date) FROM fact_requests)
        ),
        cumulative AS (
            SELECT
                c.cal_date,
                COALESCE(r.requests_raised, 0)::BIGINT AS requests_raised,
                COALESCE(d.requests_completed, 0)::BIGINT AS requests_completed,
                COALESCE(r.sla_breached_cohort, 0)::BIGINT AS sla_breached_cohort,
                (
                    SUM(COALESCE(r.requests_raised, 0)) OVER (ORDER BY c.cal_date)
                    - SUM(COALESCE(d.requests_completed, 0)) OVER (ORDER BY c.cal_date)
                )::BIGINT AS open_backlog_eod
            FROM active_cal c
            LEFT JOIN daily_raised r
                ON c.cal_date = r.cal_date
            LEFT JOIN daily_completed d
                ON c.cal_date = d.cal_date
        )
        SELECT *
        FROM cumulative
        {range_sql}
        ORDER BY cal_date
    """
    return _execute_df(sql, params=params, db_path=db_path, con=con)


def get_p1_emergency_requests(
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    site_names: Sequence[str] | None = None,
    category_names: Sequence[str] | None = None,
    open_or_breached_only: bool = False,
    db_path: Path | str = DEFAULT_DB_PATH,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Returns P1 Emergency request records matching dimensional and date filters."""
    where_sql, params = _build_filter_clause(
        mapped_priority="P1",
        start_date=start_date,
        end_date=end_date,
        site_names=site_names,
        category_names=category_names,
        table_alias="",
    )
    if open_or_breached_only:
        where_sql = f"{where_sql} AND (NOT is_completed OR is_sla_breached)"

    sql = f"""
        SELECT
            req_no,
            request_month,
            site_name,
            category_name,
            status,
            source_channel,
            flat_no,
            raised_ts,
            completed_ts,
            sla_target_hrs,
            hours_basis,
            resolution_hrs,
            is_completed,
            is_sla_breached,
            CASE
                WHEN is_sla_breached THEN COALESCE(penalty_rate_rs, 0)
                ELSE 0
            END::BIGINT AS penalty_incurred_rs
        FROM fact_requests
        {where_sql}
        ORDER BY raised_ts DESC, req_no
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

        trend_df = get_daily_volume_and_backlog_trend(con=con)
        assert not trend_df.empty
        assert (trend_df["open_backlog_eod"] >= 0).all()

        p1_df = get_p1_emergency_requests(con=con)
        assert len(p1_df) == int(vol_prio.loc[vol_prio["mapped_priority"] == "P1", "requests_raised"].iloc[0])

        print(
            f"\n[OK] All measure checks passed | statement_rows={len(penalties_all)} "
            f"| capped_site_months={capped_rows} | gross_rs={total_gross:,} | net_rs={total_net:,} "
            f"| trend_days={len(trend_df)} | p1_rows={len(p1_df)}"
        )
    finally:
        con.close()


if __name__ == "__main__":
    _run_cli_verification()
