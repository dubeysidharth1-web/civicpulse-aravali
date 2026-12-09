# CivicPulse Aravali — Service Analytics Measure Definitions & Business Rules

**Prepared for:** Aravali Estates Facility Services (AEFS)  
**Coverage Window:** `2025-11` through `2026-10` (`2025-11-01 00:36:00` to `2026-10-31 22:34:00` raised timestamps)  
**Single Source of Truth:** `src/modeling/measures.py` querying `data/processed/civicpulse.duckdb`

---

## 1. Purpose & Governance

This document formally records the agreed KPI definitions, warehouse business rules, and edge-case treatments implemented in `src/modeling/measures.py` and the underlying DuckDB star schema (`sql/dim_category.sql`, `sql/dim_site.sql`, `sql/dim_calendar.sql`, `sql/fact_requests.sql`, `sql/daily_site_summary.sql`). Every executive dashboard metric, penalty statement, and validation check draws from these single-source definitions so reported figures reconcile identically across all outputs.

---

## 2. Data Ingestion & Edge-Case Handling Rules

Before metrics are calculated, raw monthly AEFS exports (`data/raw/AEFS_requests_20*.csv`) pass through `src/ingestion/pipeline.py`:

### 2.1 PII Stripping
- Raw columns `RESIDENT` and `MOBILE` are dropped immediately upon CSV read (`df = raw_df.drop(columns=["RESIDENT", "MOBILE"], errors="ignore")`) prior to standardization or Parquet persistence.
- No resident names or phone numbers exist anywhere in `requests_clean.parquet`, `requests_quarantine.parquet`, or `civicpulse.duckdb`.

### 2.2 Site Normalization & Unallocated Requests
- Raw `SITE` strings are trimmed, uppercased, and mapped via `SITE_MAP` in `src/ingestion/pipeline.py`:
  - `"ARAVALI HTS S-57"` → `"ARAVALI HEIGHTS"`
  - `"GROVE"` → `"THE GROVE"`
  - `"PALM COURT S-65"` → `"PALM COURT"`
- Requests with blank/missing `SITE` values (`""` or `"NAN"`) are retained in `fact_requests` under `site_name = 'UNALLOCATED'` (`1,008` validated requests).
- In `dim_site`, `'UNALLOCATED'` is flagged `is_contracted = FALSE` with `NULL` SLA target hours and `NULL` penalty rates, so unallocated tickets remain visible in **Volume**, **Time-to-Complete**, and **Open Backlog** counts, while being excluded from **Contract SLA Compliance** and **Penalty Statements** (`WHERE sla_target_hrs IS NOT NULL`).

### 2.3 Category Standardization, Priority Mapping & Quarantine Rules
- Raw `CATEGORY` values are mapped via `CATEGORY_CLEAN_MAP` into 15 standardized maintenance categories across 3 SLA tiers (`P1` = Emergency, `P2` = Urgent, `P3` = Routine), ignoring inconsistent raw `PRIORITY` labels (`High`, `Urgent`, blanks, etc.).
- Non-valid records (`6,300` rows total) are quarantined to `requests_quarantine.parquet` with explicit reason codes and excluded from `fact_requests`:
  - `OUT_OF_SCOPE_CATEGORY`: `5,105` rows (`AMENITY BOOKING`, `VISITOR PASS`)
  - `DUPLICATE_REQ_NO`: `815` rows (duplicate `REQ_NO` across channels/reloads)
  - `COMPLETED_BEFORE_RAISED`: `251` rows (`completed_ts < raised_ts`)
  - `TEST_ROW`: `129` rows (`CATEGORY = 'TEST'`)

### 2.4 `ON HOLD` Status Treatment
- AEFS raw exports provide `STATUS` (`OPEN`, `ASSIGNED`, `ON HOLD`, `COMPLETED`) without separate hold start/end timestamps.
- In `fact_requests`, all `ON HOLD` tickets (`1,197` total; `1,155` at contracted sites) have `completed_ts IS NULL` (`is_completed = FALSE`).
- Consequently, `get_sla_compliance` reports **both** views side-by-side:
  - **Including Hold (`sla_share_incl_hold_pct`):** Keeps `ON HOLD` tickets in the contracted-request denominator (`completed_within_sla / all contracted requests`).
  - **Excluding Hold (`sla_share_excl_hold_pct`):** Excludes `ON HOLD` tickets from the denominator (`completed_within_sla / contracted requests where status != 'ON HOLD'`).
  - For operational completeness, **Share of Completed (`sla_share_of_completed_pct`)** is also tracked (`completed_within_sla / completed contracted requests`).

### 2.5 SLA Breach Evaluation & Monthly Penalty Caps
- **Resolution Time (`resolution_hrs`):** Elapsed clock hours from `raised_ts` to `completed_ts` (`ROUND(DATE_DIFF('second', raised_ts, completed_ts) / 3600.0, 2)`), computed for completed requests (`is_completed = TRUE`).
- **SLA Breach (`is_sla_breached`):** For completed requests at contracted sites (`sla_target_hrs IS NOT NULL`), `resolution_hrs > sla_target_hrs`. *(Note: `dim_site.hours_basis` preserves each site's contractual `CLOCK` vs. `WORKING` indicator from `AEFS_requests_targets.csv`; current warehouse breach flags evaluate elapsed clock hours against `sla_target_hrs`.)*
- **Monthly Penalty Cap:** For each contracted site and `request_month`, gross penalties sum `penalty_rate_rs` (`P1`/`P2`/`P3` rates from `dim_site`) across SLA-breached requests. Net payable penalty is capped per site per month via `LEAST(gross_penalty_rs, monthly_cap_rs)`, with `cap_savings_rs = GREATEST(gross_penalty_rs - monthly_cap_rs, 0)`.

---

## 3. Core Measure Definitions (`src/modeling/measures.py`)

| Measure | Function | Grain / Population | Definition / Formula |
| :--- | :--- | :--- | :--- |
| **Request Volume** | `get_request_volume` | All validated requests in `fact_requests` | `requests_raised = COUNT(*)`; `requests_completed = COUNT(*) FILTER (WHERE is_completed)`; `requests_open = COUNT(*) FILTER (WHERE NOT is_completed)` (broken down by `OPEN`, `ASSIGNED`, `ON HOLD`); `completion_rate_pct = 100 * requests_completed / requests_raised`. |
| **Time to Complete (TTC)** | `get_resolution_time_stats` | Completed requests (`is_completed = TRUE`) | `median_ttc_hrs = PERCENTILE_CONT(0.50)` of `resolution_hrs`; `p90_ttc_hrs = PERCENTILE_CONT(0.90)` of `resolution_hrs`; `mean_ttc_hrs = AVG(resolution_hrs)`. |
| **Open Backlog & Age** | `get_open_backlog_stats` | Open requests (`is_completed = FALSE`) | `open_backlog_count = COUNT(*)`; `age_hrs = GREATEST(DATE_DIFF('second', raised_ts, as_of_ts) / 3600.0, 0.0)`, where `as_of_ts` defaults to `MAX(raised_ts)` (`2026-10-31 22:34:00`). Reports average, median, P90, and max age in hours. |
| **SLA Compliance Share** | `get_sla_compliance` | Contracted requests (`sla_target_hrs IS NOT NULL`) | Numerator: `COUNT(*) FILTER (WHERE is_completed AND NOT is_sla_breached)`. Reported as % of all contracted requests (**Incl. Hold**), % excluding `status = 'ON HOLD'` (**Excl. Hold**), and % of completed contracted requests. |
| **Monthly Site Penalty Statement** | `get_monthly_site_penalty_statement` | Contracted site × active `request_month` (`14 × 12 = 168` rows) | Sums `P1`/`P2`/`P3` breaches and `penalty_rate_rs` into `gross_penalty_rs`, then applies `net_payable_penalty_rs = LEAST(gross_penalty_rs, monthly_cap_rs)` and tracks `cap_savings_rs` and `is_cap_applied`. |

---

## 4. Verified Review Figures & Reproducible SQL Queries

All figures below were executed directly against `data/processed/civicpulse.duckdb` on `2026-12-09`.

### Figure 1: Total Validated Service Volume & Open Backlog Breakdown

| Metric | Value |
| :--- | ---: |
| **Total Validated Requests Raised** | **25,422** |
| **Completed Requests** | **22,408** (`88.14%`) |
| **Open Backlog Requests (Total)** | **3,014** |
| — Status: `OPEN` | 1,064 |
| — Status: `ASSIGNED` | 753 |
| — Status: `ON HOLD` | 1,197 |

```sql
-- Figure 1: Total Validated Service Volume & Open Backlog Breakdown
SELECT
    COUNT(*)::BIGINT AS total_validated_requests,
    COUNT(*) FILTER (WHERE is_completed)::BIGINT AS completed_requests,
    COUNT(*) FILTER (WHERE NOT is_completed)::BIGINT AS open_backlog_requests,
    COUNT(*) FILTER (WHERE status = 'OPEN')::BIGINT AS open_status_count,
    COUNT(*) FILTER (WHERE status = 'ASSIGNED')::BIGINT AS assigned_status_count,
    COUNT(*) FILTER (WHERE status = 'ON HOLD')::BIGINT AS on_hold_status_count,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_completed) / NULLIF(COUNT(*), 0), 2) AS completion_rate_pct
FROM fact_requests;
```

---

### Figure 2: Overall SLA Compliance Share (Including vs. Excluding Hold)

| Metric | Value |
| :--- | ---: |
| **Total Validated Requests** | 25,422 |
| **Unallocated Requests Excluded (`sla_target_hrs IS NULL`)** | 1,008 |
| **Contracted Requests (Including Hold)** | **24,414** |
| **Contracted `ON HOLD` Requests** | 1,155 |
| **Contracted Requests (Excluding Hold)** | **23,259** |
| **Completed Contracted Requests** | 21,513 |
| **Completed Within Contract SLA** | **16,563** |
| **SLA Compliance Share — Including Hold** | **67.84%** (`16,563 / 24,414`) |
| **SLA Compliance Share — Excluding Hold** | **71.21%** (`16,563 / 23,259`) |
| **SLA Compliance Share — Completed Only (Reference)** | **76.99%** (`16,563 / 21,513`) |

```sql
-- Figure 2: Overall SLA Compliance Share Including vs. Excluding Hold
SELECT
    COUNT(*)::BIGINT AS total_validated_requests,
    COUNT(*) FILTER (WHERE sla_target_hrs IS NULL)::BIGINT AS unallocated_excluded_requests,
    COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL)::BIGINT AS contracted_requests_incl_hold,
    COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND status != 'ON HOLD')::BIGINT AS contracted_requests_excl_hold,
    COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND status = 'ON HOLD')::BIGINT AS contracted_on_hold_requests,
    COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND is_completed)::BIGINT AS completed_contracted_requests,
    COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND is_completed AND NOT is_sla_breached)::BIGINT AS completed_within_sla,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND is_completed AND NOT is_sla_breached)
        / NULLIF(COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL), 0),
        2
    ) AS sla_share_incl_hold_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND is_completed AND NOT is_sla_breached)
        / NULLIF(COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND status != 'ON HOLD'), 0),
        2
    ) AS sla_share_excl_hold_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND is_completed AND NOT is_sla_breached)
        / NULLIF(COUNT(*) FILTER (WHERE sla_target_hrs IS NOT NULL AND is_completed), 0),
        2
    ) AS sla_share_of_completed_pct
FROM fact_requests;
```

---

### Figure 3: 12-Month Gross vs. Net Capped Penalty Exposure Across All 14 Contracted Sites

| Metric | Value |
| :--- | ---: |
| **Contracted Sites** | 14 |
| **Active Months (`2025-11` to `2026-10`)** | 12 |
| **Total Evaluated Site-Months** | 168 |
| **Site-Months Where Monthly Cap Triggered** | **12** |
| **Total SLA-Breached Requests** | **4,950** |
| **12-Month Gross Penalty Exposure** | **₹4,136,200** |
| **12-Month Net Payable Penalty Exposure (After Monthly Caps)** | **₹3,955,400** |
| **Total Cap Savings** | **₹180,800** |

```sql
-- Figure 3: 12-Month Gross vs. Net Capped Penalty Exposure across all 14 contracted sites
WITH active_months AS (
    SELECT DISTINCT request_month
    FROM fact_requests
),
monthly_site_penalties AS (
    SELECT
        m.request_month,
        s.site_name,
        s.monthly_cap_rs::BIGINT AS monthly_cap_rs,
        COUNT(f.req_no) FILTER (WHERE f.is_sla_breached)::BIGINT AS breached_requests,
        COALESCE(SUM(f.penalty_rate_rs) FILTER (WHERE f.is_sla_breached), 0)::BIGINT AS gross_penalty_rs,
        LEAST(
            COALESCE(SUM(f.penalty_rate_rs) FILTER (WHERE f.is_sla_breached), 0),
            s.monthly_cap_rs
        )::BIGINT AS net_payable_penalty_rs,
        GREATEST(
            COALESCE(SUM(f.penalty_rate_rs) FILTER (WHERE f.is_sla_breached), 0) - s.monthly_cap_rs,
            0
        )::BIGINT AS cap_savings_rs,
        (COALESCE(SUM(f.penalty_rate_rs) FILTER (WHERE f.is_sla_breached), 0) > s.monthly_cap_rs) AS is_cap_applied
    FROM active_months m
    CROSS JOIN dim_site s
    LEFT JOIN fact_requests f
        ON m.request_month = f.request_month
        AND s.site_name = f.site_name
        AND f.sla_target_hrs IS NOT NULL
    WHERE s.is_contracted
    GROUP BY m.request_month, s.site_name, s.monthly_cap_rs
)
SELECT
    COUNT(DISTINCT site_name)::BIGINT AS contracted_sites,
    COUNT(DISTINCT request_month)::BIGINT AS active_months,
    COUNT(*)::BIGINT AS total_site_months,
    COUNT(*) FILTER (WHERE is_cap_applied)::BIGINT AS capped_site_months,
    SUM(breached_requests)::BIGINT AS total_breached_requests,
    SUM(gross_penalty_rs)::BIGINT AS gross_penalty_rs,
    SUM(net_payable_penalty_rs)::BIGINT AS net_payable_penalty_rs,
    SUM(cap_savings_rs)::BIGINT AS cap_savings_rs
FROM monthly_site_penalties;
```
