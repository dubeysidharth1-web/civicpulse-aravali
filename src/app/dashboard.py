"""Executive Streamlit dashboard for CivicPulse Aravali SLA & Operations Monitoring.

Powered directly by the single-source-of-truth metric functions in
``src/modeling/measures.py`` and the DuckDB warehouse at
``data/processed/civicpulse.duckdb``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
import subprocess
import sys

import altair as alt
import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.modeling.measures import (  # noqa: E402
    DEFAULT_DB_PATH,
    get_daily_volume_and_backlog_trend,
    get_filter_options,
    get_monthly_site_penalty_statement,
    get_open_backlog_stats,
    get_p1_emergency_requests,
    get_request_volume,
    get_resolution_time_stats,
    get_sla_compliance,
)

st.set_page_config(
    page_title="CivicPulse Aravali | Executive SLA Dashboard",
    page_icon="🏢",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2rem;
        }
        div[data-testid="stMetric"] {
            background-color: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 0.6rem;
            padding: 0.75rem 0.9rem;
        }
        div[data-testid="stMetricLabel"] {
            font-size: 0.82rem;
            color: #475569;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def _to_tuple(values: list[str]) -> tuple[str, ...] | None:
    return tuple(values) if values else None


@st.cache_data(ttl=300)
def load_filter_options() -> dict[str, object]:
    return get_filter_options(db_path=DEFAULT_DB_PATH)


@st.cache_data(ttl=300)
def load_overview_kpis(
    start_iso: str,
    end_iso: str,
    sites: tuple[str, ...] | None,
    categories: tuple[str, ...] | None,
    priorities: tuple[str, ...] | None,
) -> dict[str, pd.DataFrame]:
    kwargs = {
        "start_date": start_iso,
        "end_date": end_iso,
        "site_names": sites,
        "category_names": categories,
        "mapped_priorities": priorities,
        "db_path": DEFAULT_DB_PATH,
    }
    return {
        "volume": get_request_volume(**kwargs),
        "ttc": get_resolution_time_stats(**kwargs),
        "backlog": get_open_backlog_stats(**kwargs),
        "sla": get_sla_compliance(**kwargs),
        "penalties": get_monthly_site_penalty_statement(**kwargs),
    }


@st.cache_data(ttl=300)
def load_ranked_sites(
    start_iso: str,
    end_iso: str,
    sites: tuple[str, ...] | None,
    categories: tuple[str, ...] | None,
    priorities: tuple[str, ...] | None,
) -> pd.DataFrame:
    kwargs = {
        "start_date": start_iso,
        "end_date": end_iso,
        "site_names": sites,
        "category_names": categories,
        "mapped_priorities": priorities,
        "db_path": DEFAULT_DB_PATH,
    }
    vol_df = get_request_volume(group_by=["site_name"], **kwargs)
    ttc_df = get_resolution_time_stats(group_by=["site_name"], **kwargs)
    sla_df = get_sla_compliance(group_by=["site_name"], **kwargs)
    pen_df = get_monthly_site_penalty_statement(**kwargs)

    if vol_df.empty:
        return pd.DataFrame()

    if not pen_df.empty:
        pen_site = (
            pen_df.groupby("site_name", as_index=False)
            .agg(
                hours_basis=("hours_basis", "first"),
                total_breaches=("total_breaches", "sum"),
                gross_penalty_rs=("gross_penalty_rs", "sum"),
                net_payable_penalty_rs=("net_payable_penalty_rs", "sum"),
                cap_savings_rs=("cap_savings_rs", "sum"),
                months_capped=("is_cap_applied", "sum"),
                months_evaluated=("request_month", "count"),
            )
        )
    else:
        pen_site = pd.DataFrame(
            columns=[
                "site_name",
                "hours_basis",
                "total_breaches",
                "gross_penalty_rs",
                "net_payable_penalty_rs",
                "cap_savings_rs",
                "months_capped",
                "months_evaluated",
            ]
        )

    merged = (
        vol_df.merge(
            ttc_df[["site_name", "median_ttc_hrs", "p90_ttc_hrs"]],
            on="site_name",
            how="left",
        )
        .merge(
            sla_df[["site_name", "sla_share_incl_hold_pct", "sla_share_excl_hold_pct"]],
            on="site_name",
            how="left",
        )
        .merge(pen_site, on="site_name", how="left")
    )

    for col in ("total_breaches", "gross_penalty_rs", "net_payable_penalty_rs", "cap_savings_rs", "months_capped", "months_evaluated"):
        merged[col] = merged[col].fillna(0).astype(int)

    merged["hours_basis"] = merged["hours_basis"].fillna("NON-CONTRACTED")

    def _cap_status(row: pd.Series) -> str:
        if row["hours_basis"] == "NON-CONTRACTED":
            return "Unallocated"
        capped = int(row["months_capped"])
        total_m = int(row["months_evaluated"])
        if capped > 0:
            return f"Cap Hit ({capped}/{total_m} mos)"
        return f"Within Cap (0/{total_m} mos)"

    merged["cap_status"] = merged.apply(_cap_status, axis=1)
    merged = merged.sort_values(
        by=["net_payable_penalty_rs", "sla_share_incl_hold_pct", "requests_raised"],
        ascending=[False, True, False],
    ).reset_index(drop=True)
    merged.insert(0, "rank", range(1, len(merged) + 1))
    return merged


@st.cache_data(ttl=300)
def load_daily_trends(
    start_iso: str,
    end_iso: str,
    sites: tuple[str, ...] | None,
    categories: tuple[str, ...] | None,
    priorities: tuple[str, ...] | None,
) -> pd.DataFrame:
    return get_daily_volume_and_backlog_trend(
        start_date=start_iso,
        end_date=end_iso,
        site_names=sites,
        category_names=categories,
        mapped_priorities=priorities,
        db_path=DEFAULT_DB_PATH,
    )


@st.cache_data(ttl=300)
def load_p1_section(
    start_iso: str,
    end_iso: str,
    sites: tuple[str, ...] | None,
    categories: tuple[str, ...] | None,
    open_or_breached_only: bool,
) -> dict[str, pd.DataFrame]:
    p1_kwargs = {
        "start_date": start_iso,
        "end_date": end_iso,
        "site_names": sites,
        "category_names": categories,
        "mapped_priority": "P1",
        "db_path": DEFAULT_DB_PATH,
    }
    return {
        "volume": get_request_volume(**p1_kwargs),
        "ttc": get_resolution_time_stats(**p1_kwargs),
        "sla": get_sla_compliance(**p1_kwargs),
        "requests": get_p1_emergency_requests(
            start_date=start_iso,
            end_date=end_iso,
            site_names=sites,
            category_names=categories,
            open_or_breached_only=open_or_breached_only,
            db_path=DEFAULT_DB_PATH,
        ),
    }


def _fmt_num(val: object, suffix: str = "") -> str:
    if val is None or pd.isna(val):
        return "—"
    return f"{float(val):,.2f}{suffix}"


def _render_kpi_cards(kpis: dict[str, pd.DataFrame]) -> None:
    vol = kpis["volume"]
    ttc = kpis["ttc"]
    backlog = kpis["backlog"]
    sla = kpis["sla"]
    penalties = kpis["penalties"]

    raised = int(vol.loc[0, "requests_raised"]) if not vol.empty else 0
    completed = int(vol.loc[0, "requests_completed"]) if not vol.empty else 0
    comp_rate = float(vol.loc[0, "completion_rate_pct"]) if not vol.empty and pd.notna(vol.loc[0, "completion_rate_pct"]) else 0.0

    open_cnt = int(backlog.loc[0, "open_backlog_count"]) if not backlog.empty else 0
    on_hold_cnt = int(backlog.loc[0, "on_hold_count"]) if not backlog.empty else 0
    med_age = backlog.loc[0, "median_backlog_age_hrs"] if not backlog.empty else None

    med_ttc = ttc.loc[0, "median_ttc_hrs"] if not ttc.empty else None
    p90_ttc = ttc.loc[0, "p90_ttc_hrs"] if not ttc.empty else None

    sla_incl = sla.loc[0, "sla_share_incl_hold_pct"] if not sla.empty else None
    sla_excl = sla.loc[0, "sla_share_excl_hold_pct"] if not sla.empty else None

    gross_pen = int(penalties["gross_penalty_rs"].sum()) if not penalties.empty else 0
    net_pen = int(penalties["net_payable_penalty_rs"].sum()) if not penalties.empty else 0
    saved_pen = int(penalties["cap_savings_rs"].sum()) if not penalties.empty else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Raised", f"{raised:,}", f"{comp_rate:.1f}% completed")
    c2.metric("Completed", f"{completed:,}")
    c3.metric(
        "Open Backlog",
        f"{open_cnt:,}",
        f"{on_hold_cnt:,} on hold · Med age {_fmt_num(med_age, 'h')}",
    )
    c4.metric(
        "Net Payable Penalty Exposure",
        f"₹{net_pen:,}",
        f"Gross ₹{gross_pen:,} · Cap saved ₹{saved_pen:,}",
        delta_color="off",
    )

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Median TTC", _fmt_num(med_ttc, " hrs"))
    c6.metric("P90 TTC", _fmt_num(p90_ttc, " hrs"))
    c7.metric(
        "SLA Compliance (Incl. Hold)",
        _fmt_num(sla_incl, "%"),
        "All contracted requests",
        delta_color="off",
    )
    c8.metric(
        "SLA Compliance (Excl. Hold)",
        _fmt_num(sla_excl, "%"),
        "Excludes ON HOLD tickets",
        delta_color="off",
    )


def _render_trend_charts(trend_df: pd.DataFrame) -> None:
    if trend_df.empty:
        st.info("No trend data available for the selected filters.")
        return

    chart_df = trend_df.copy()
    chart_df["cal_date"] = pd.to_datetime(chart_df["cal_date"])

    vol_long = chart_df.melt(
        id_vars=["cal_date"],
        value_vars=["requests_raised", "requests_completed"],
        var_name="series",
        value_name="count",
    )
    vol_long["series"] = vol_long["series"].replace(
        {"requests_raised": "Raised", "requests_completed": "Completed"}
    )

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("Daily Request Volume")
        vol_chart = (
            alt.Chart(vol_long)
            .mark_line(strokeWidth=2)
            .encode(
                x=alt.X("cal_date:T", title="Date"),
                y=alt.Y("count:Q", title="Requests"),
                color=alt.Color(
                    "series:N",
                    title="Metric",
                    scale=alt.Scale(domain=["Raised", "Completed"], range=["#2563eb", "#16a34a"]),
                ),
                tooltip=[
                    alt.Tooltip("cal_date:T", title="Date"),
                    alt.Tooltip("series:N", title="Series"),
                    alt.Tooltip("count:Q", title="Requests", format=","),
                ],
            )
            .properties(height=320)
            .interactive()
        )
        st.altair_chart(vol_chart, width="stretch")

    with col_right:
        st.subheader("End-of-Day Open Backlog Trend")
        backlog_chart = (
            alt.Chart(chart_df)
            .mark_area(line={"color": "#dc2626", "strokeWidth": 2}, color="#fecaca", opacity=0.45)
            .encode(
                x=alt.X("cal_date:T", title="Date"),
                y=alt.Y("open_backlog_eod:Q", title="Open Backlog (EOD)"),
                tooltip=[
                    alt.Tooltip("cal_date:T", title="Date"),
                    alt.Tooltip("open_backlog_eod:Q", title="Open Backlog", format=","),
                    alt.Tooltip("requests_raised:Q", title="Raised on Day", format=","),
                    alt.Tooltip("requests_completed:Q", title="Completed on Day", format=","),
                ],
            )
            .properties(height=320)
            .interactive()
        )
        st.altair_chart(backlog_chart, width="stretch")


def _ensure_warehouse_db() -> None:
    """Ensures civicpulse.duckdb exists, auto-building from raw/parquet sources if missing."""
    if DEFAULT_DB_PATH.exists():
        return

    processed_dir = ROOT_DIR / "data" / "processed"
    raw_dir = ROOT_DIR / "data" / "raw"
    req_parquet = processed_dir / "requests_clean.parquet"
    tgt_parquet = processed_dir / "dim_targets.parquet"
    raw_csvs = sorted(raw_dir.glob("AEFS_requests_20*.csv"))
    raw_targets = raw_dir / "AEFS_requests_targets.csv"

    with st.spinner("Building CivicPulse warehouse database..."):
        if not (req_parquet.exists() and tgt_parquet.exists()):
            if raw_csvs and raw_targets.exists():
                subprocess.run(
                    [sys.executable, str(ROOT_DIR / "src" / "ingestion" / "pipeline.py")],
                    cwd=str(ROOT_DIR),
                    check=True,
                )
            else:
                st.error(
                    f"Warehouse database not found at `{DEFAULT_DB_PATH}`, and source files "
                    "are unavailable to rebuild it. Ensure `data/processed/civicpulse.duckdb` "
                    "is committed or run `src/ingestion/pipeline.py` and "
                    "`src/modeling/build_warehouse.py`."
                )
                st.stop()

        from src.modeling.build_warehouse import build_warehouse

        build_warehouse()


def main() -> None:
    st.title("CivicPulse Aravali — Executive SLA & Operations Dashboard")
    st.caption(
        "Single-source metrics powered by `src/modeling/measures.py` and `civicpulse.duckdb`."
    )

    _ensure_warehouse_db()

    opts = load_filter_options()
    min_date: date = opts["min_date"]  # type: ignore[assignment]
    max_date: date = opts["max_date"]  # type: ignore[assignment]

    with st.sidebar:
        st.header("Filters")
        picked_dates = st.date_input(
            "Date Range (Raised Date)",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(picked_dates, tuple) and len(picked_dates) == 2:
            start_date, end_date = picked_dates
        elif isinstance(picked_dates, tuple) and len(picked_dates) == 1:
            start_date = end_date = picked_dates[0]
        else:
            start_date = end_date = picked_dates  # type: ignore[assignment]

        selected_sites = st.multiselect(
            "Site / Area",
            options=opts["sites"],  # type: ignore[arg-type]
            default=[],
            placeholder="All sites",
        )
        selected_categories = st.multiselect(
            "Category",
            options=opts["categories"],  # type: ignore[arg-type]
            default=[],
            placeholder="All categories",
        )
        selected_priorities = st.multiselect(
            "Priority Tier",
            options=opts["priorities"],  # type: ignore[arg-type]
            default=[],
            placeholder="All priorities",
        )

        st.divider()
        st.caption(
            f"**Window:** {start_date.isoformat()} to {end_date.isoformat()}\n\n"
            f"**Sites:** {len(selected_sites) if selected_sites else 'All'} · "
            f"**Categories:** {len(selected_categories) if selected_categories else 'All'} · "
            f"**Priorities:** {len(selected_priorities) if selected_priorities else 'All'}"
        )

    start_iso = start_date.isoformat()
    end_iso = end_date.isoformat()
    sites_t = _to_tuple(selected_sites)
    cats_t = _to_tuple(selected_categories)
    prios_t = _to_tuple(selected_priorities)

    kpis = load_overview_kpis(start_iso, end_iso, sites_t, cats_t, prios_t)
    _render_kpi_cards(kpis)

    tab_overview, tab_penalty_p1 = st.tabs(
        ["Executive Overview", "Monthly Site Penalty Statement & P1 Emergency"]
    )

    with tab_overview:
        st.subheader("Ranked Sites Performance & Penalty Exposure")
        ranked_df = load_ranked_sites(start_iso, end_iso, sites_t, cats_t, prios_t)
        if ranked_df.empty:
            st.warning("No requests match the selected sidebar filters.")
        else:
            display_cols = [
                "rank",
                "site_name",
                "hours_basis",
                "requests_raised",
                "requests_completed",
                "requests_open",
                "median_ttc_hrs",
                "p90_ttc_hrs",
                "sla_share_incl_hold_pct",
                "sla_share_excl_hold_pct",
                "total_breaches",
                "gross_penalty_rs",
                "net_payable_penalty_rs",
                "cap_savings_rs",
                "cap_status",
            ]
            st.dataframe(
                ranked_df[display_cols],
                width="stretch",
                hide_index=True,
                column_config={
                    "rank": st.column_config.NumberColumn("Rank", format="%d"),
                    "site_name": "Site / Area",
                    "hours_basis": "SLA Basis",
                    "requests_raised": st.column_config.NumberColumn("Raised", format="%d"),
                    "requests_completed": st.column_config.NumberColumn("Completed", format="%d"),
                    "requests_open": st.column_config.NumberColumn("Open", format="%d"),
                    "median_ttc_hrs": st.column_config.NumberColumn("Median TTC (h)", format="%.2f"),
                    "p90_ttc_hrs": st.column_config.NumberColumn("P90 TTC (h)", format="%.2f"),
                    "sla_share_incl_hold_pct": st.column_config.NumberColumn("SLA % (Incl. Hold)", format="%.2f%%"),
                    "sla_share_excl_hold_pct": st.column_config.NumberColumn("SLA % (Excl. Hold)", format="%.2f%%"),
                    "total_breaches": st.column_config.NumberColumn("Breaches", format="%d"),
                    "gross_penalty_rs": st.column_config.NumberColumn("Gross Penalty (₹)", format="₹%d"),
                    "net_payable_penalty_rs": st.column_config.NumberColumn("Net Payable (₹)", format="₹%d"),
                    "cap_savings_rs": st.column_config.NumberColumn("Cap Savings (₹)", format="₹%d"),
                    "cap_status": "Monthly Cap Status",
                },
            )

        st.divider()
        trend_df = load_daily_trends(start_iso, end_iso, sites_t, cats_t, prios_t)
        _render_trend_charts(trend_df)

    with tab_penalty_p1:
        st.subheader("Monthly Site Penalty Statement (with Monthly Cap Applied)")
        pen_df = kpis["penalties"]

        if pen_df.empty:
            st.info("No contracted site penalty rows match the selected filters.")
        else:
            stmt_months = ["All Months"] + sorted(pen_df["request_month"].unique().tolist())
            chosen_month = st.selectbox("Filter Statement by Month", options=stmt_months)
            filtered_pen = (
                pen_df if chosen_month == "All Months" else pen_df[pen_df["request_month"] == chosen_month]
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Statement Rows", f"{len(filtered_pen):,}")
            m2.metric("Gross Penalty", f"₹{int(filtered_pen['gross_penalty_rs'].sum()):,}")
            m3.metric("Net Payable Penalty", f"₹{int(filtered_pen['net_payable_penalty_rs'].sum()):,}")
            m4.metric(
                "Site-Months Capped",
                f"{int(filtered_pen['is_cap_applied'].sum()):,}",
                f"Saved ₹{int(filtered_pen['cap_savings_rs'].sum()):,}",
                delta_color="off",
            )

            st.dataframe(
                filtered_pen,
                width="stretch",
                hide_index=True,
                column_config={
                    "request_month": "Month",
                    "site_name": "Site",
                    "hours_basis": "SLA Basis",
                    "total_requests": st.column_config.NumberColumn("Total Req", format="%d"),
                    "completed_requests": st.column_config.NumberColumn("Completed", format="%d"),
                    "p1_breaches": st.column_config.NumberColumn("P1 Breaches", format="%d"),
                    "p2_breaches": st.column_config.NumberColumn("P2 Breaches", format="%d"),
                    "p3_breaches": st.column_config.NumberColumn("P3 Breaches", format="%d"),
                    "total_breaches": st.column_config.NumberColumn("Total Breaches", format="%d"),
                    "p1_penalty_rs": st.column_config.NumberColumn("P1 Penalty", format="₹%d"),
                    "p2_penalty_rs": st.column_config.NumberColumn("P2 Penalty", format="₹%d"),
                    "p3_penalty_rs": st.column_config.NumberColumn("P3 Penalty", format="₹%d"),
                    "gross_penalty_rs": st.column_config.NumberColumn("Gross Penalty", format="₹%d"),
                    "monthly_cap_rs": st.column_config.NumberColumn("Monthly Cap", format="₹%d"),
                    "net_payable_penalty_rs": st.column_config.NumberColumn("Net Payable", format="₹%d"),
                    "cap_savings_rs": st.column_config.NumberColumn("Cap Savings", format="₹%d"),
                    "is_cap_applied": "Cap Applied",
                },
            )

            st.download_button(
                label="Download Monthly Penalty Statement (CSV)",
                data=filtered_pen.to_csv(index=False).encode("utf-8"),
                file_name=f"monthly_site_penalty_statement_{chosen_month.lower().replace(' ', '_')}.csv",
                mime="text/csv",
            )

        st.divider()
        st.subheader("P1 Emergency Requests Tracker")
        if selected_priorities and "P1" not in selected_priorities:
            st.info("Priority filter currently excludes `P1`. Select `P1` (or clear Priority filter) to inspect P1 Emergency requests.")
        else:
            only_actionable = st.checkbox(
                "Show Open or SLA-Breached P1 Requests Only",
                value=True,
            )
            p1_data = load_p1_section(start_iso, end_iso, sites_t, cats_t, only_actionable)
            p1_vol = p1_data["volume"]
            p1_ttc = p1_data["ttc"]
            p1_sla = p1_data["sla"]
            p1_reqs = p1_data["requests"]

            p1_raised = int(p1_vol.loc[0, "requests_raised"]) if not p1_vol.empty else 0
            p1_open = int(p1_vol.loc[0, "requests_open"]) if not p1_vol.empty else 0
            p1_med_ttc = p1_ttc.loc[0, "median_ttc_hrs"] if not p1_ttc.empty else None
            p1_sla_incl = p1_sla.loc[0, "sla_share_incl_hold_pct"] if not p1_sla.empty else None
            p1_sla_excl = p1_sla.loc[0, "sla_share_excl_hold_pct"] if not p1_sla.empty else None

            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("P1 Raised", f"{p1_raised:,}")
            k2.metric("P1 Open", f"{p1_open:,}")
            k3.metric("P1 Median TTC", _fmt_num(p1_med_ttc, " hrs"))
            k4.metric("P1 SLA % (Incl. Hold)", _fmt_num(p1_sla_incl, "%"))
            k5.metric("P1 SLA % (Excl. Hold)", _fmt_num(p1_sla_excl, "%"))

            if p1_reqs.empty:
                st.info("No P1 Emergency requests match the active filters.")
            else:
                st.dataframe(
                    p1_reqs,
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "req_no": "Request No",
                        "request_month": "Month",
                        "site_name": "Site",
                        "category_name": "Category",
                        "status": "Status",
                        "source_channel": "Channel",
                        "flat_no": "Flat",
                        "raised_ts": "Raised At",
                        "completed_ts": "Completed At",
                        "sla_target_hrs": st.column_config.NumberColumn("SLA Target (h)", format="%d"),
                        "hours_basis": "Basis",
                        "resolution_hrs": st.column_config.NumberColumn("Resolution (h)", format="%.2f"),
                        "is_completed": "Completed",
                        "is_sla_breached": "SLA Breached",
                        "penalty_incurred_rs": st.column_config.NumberColumn("Penalty (₹)", format="₹%d"),
                    },
                )
                st.download_button(
                    label="Download P1 Emergency Requests (CSV)",
                    data=p1_reqs.to_csv(index=False).encode("utf-8"),
                    file_name="p1_emergency_requests.csv",
                    mime="text/csv",
                )


if __name__ == "__main__":
    main()
