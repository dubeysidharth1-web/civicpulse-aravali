"""Automated data quality and metric reconciliation tests for CivicPulse Aravali."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.modeling.measures import (  # noqa: E402
    DEFAULT_DB_PATH,
    get_connection,
    get_daily_volume_and_backlog_trend,
    get_monthly_site_penalty_statement,
    get_open_backlog_stats,
    get_request_volume,
    get_resolution_time_stats,
    get_sla_compliance,
)


@pytest.fixture(scope="module")
def db_con():
    """Provides a shared read-only DuckDB connection to the built warehouse."""
    assert DEFAULT_DB_PATH.exists(), f"Warehouse database missing: {DEFAULT_DB_PATH}"
    con = get_connection(db_path=DEFAULT_DB_PATH, read_only=True)
    try:
        yield con
    finally:
        con.close()


def test_warehouse_row_counts_and_uniqueness(db_con) -> None:
    """Verifies exact table row counts and zero duplicate req_no in fact_requests."""
    fact_count, distinct_req_no = db_con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT req_no) FROM fact_requests;"
    ).fetchone()
    assert fact_count == 25_422
    assert distinct_req_no == fact_count

    quarantine_count = db_con.execute(
        "SELECT COUNT(*) FROM quarantine_requests;"
    ).fetchone()[0]
    assert quarantine_count == 6_300

    assert db_con.execute("SELECT COUNT(*) FROM dim_category;").fetchone()[0] == 15
    assert db_con.execute("SELECT COUNT(*) FROM dim_site;").fetchone()[0] == 15
    assert db_con.execute("SELECT COUNT(*) FROM dim_calendar;").fetchone()[0] == 423
    assert db_con.execute("SELECT COUNT(*) FROM daily_site_summary;").fetchone()[0] == 5_475


def test_zero_pii_leakage(db_con) -> None:
    """Ensures RESIDENT and MOBILE PII columns are absent from staging, fact, and quarantine tables."""
    pii_cols = {"RESIDENT", "MOBILE"}
    for table_name in ("stg_requests", "fact_requests", "quarantine_requests"):
        cols = {
            row[0].upper()
            for row in db_con.execute(f"DESCRIBE {table_name};").fetchall()
        }
        assert cols.isdisjoint(pii_cols), f"PII column(s) found in {table_name}: {cols & pii_cols}"


def test_volume_and_backlog_reconciliation(db_con) -> None:
    """Verifies volume, status breakdown, backlog counts, and daily summary totals reconcile."""
    vol = get_request_volume(con=db_con)
    assert len(vol) == 1
    raised = int(vol.loc[0, "requests_raised"])
    completed = int(vol.loc[0, "requests_completed"])
    open_req = int(vol.loc[0, "requests_open"])

    assert raised == 25_422
    assert completed == 22_408
    assert open_req == 3_014
    assert raised == completed + open_req

    status_sum = (
        int(vol.loc[0, "status_open_count"])
        + int(vol.loc[0, "status_assigned_count"])
        + int(vol.loc[0, "status_on_hold_count"])
    )
    assert status_sum == open_req

    backlog = get_open_backlog_stats(con=db_con)
    assert int(backlog.loc[0, "open_backlog_count"]) == open_req

    summary_total = db_con.execute(
        "SELECT SUM(total_requests) FROM daily_site_summary;"
    ).fetchone()[0]
    assert int(summary_total) == raised

    trend = get_daily_volume_and_backlog_trend(con=db_con)
    assert not trend.empty
    assert int(trend["requests_raised"].sum()) == raised
    assert (trend["open_backlog_eod"] >= 0).all()


def test_resolution_time_invariants(db_con) -> None:
    """Checks median and P90 time-to-complete ordering overall and by priority."""
    ttc_all = get_resolution_time_stats(con=db_con)
    assert float(ttc_all.loc[0, "p90_ttc_hrs"]) >= float(ttc_all.loc[0, "median_ttc_hrs"])

    ttc_prio = get_resolution_time_stats(group_by=["mapped_priority"], con=db_con)
    assert set(ttc_prio["mapped_priority"]) == {"P1", "P2", "P3"}
    assert (ttc_prio["p90_ttc_hrs"] >= ttc_prio["median_ttc_hrs"]).all()


def test_sla_compliance_percentages(db_con) -> None:
    """Verifies exact SLA compliance percentages including and excluding ON HOLD tickets."""
    sla = get_sla_compliance(con=db_con)
    assert len(sla) == 1

    assert int(sla.loc[0, "contracted_requests_incl_hold"]) == 24_414
    assert int(sla.loc[0, "contracted_requests_excl_hold"]) == 23_259
    assert float(sla.loc[0, "sla_share_incl_hold_pct"]) == pytest.approx(67.84, abs=1e-2)
    assert float(sla.loc[0, "sla_share_excl_hold_pct"]) == pytest.approx(71.21, abs=1e-2)
    assert float(sla.loc[0, "sla_share_excl_hold_pct"]) >= float(
        sla.loc[0, "sla_share_incl_hold_pct"]
    )


def test_monthly_penalty_cap_math(db_con) -> None:
    """Verifies per-site monthly cap enforcement and 12-month net payable penalty total."""
    penalties = get_monthly_site_penalty_statement(con=db_con)
    assert len(penalties) == 168  # 14 contracted sites x 12 active months

    assert (penalties["net_payable_penalty_rs"] <= penalties["monthly_cap_rs"]).all()
    assert (
        penalties["net_payable_penalty_rs"]
        == penalties[["gross_penalty_rs", "monthly_cap_rs"]].min(axis=1)
    ).all()
    assert (
        penalties["net_payable_penalty_rs"] + penalties["cap_savings_rs"]
        == penalties["gross_penalty_rs"]
    ).all()

    assert int(penalties["is_cap_applied"].sum()) == 12
    assert int(penalties["gross_penalty_rs"].sum()) == 4_136_200
    assert int(penalties["net_payable_penalty_rs"].sum()) == 3_955_400
    assert int(penalties["cap_savings_rs"].sum()) == 180_800
