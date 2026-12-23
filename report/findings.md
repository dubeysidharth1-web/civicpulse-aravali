# CivicPulse Aravali — Week 4 Final Findings Report

**Prepared for:** Col. Arvind Rathee (Retd.), Head of Contracts, Aravali Estates Facility Services Private Limited (AEFS)  
**Review Period:** November 2025 – October 2026 (`2025-11` to `2026-10`)  
**Warehouse Source:** `data/processed/civicpulse.duckdb` via `src/modeling/measures.py`

Over the past 12 months, AEFS completed nearly 9 out of 10 maintenance requests (**88.14%**; `22,408` of `25,422` requests, `measures.get_request_volume()`), yet missed agreed SLA deadlines often enough to face **₹3,955,400 in net payable penalties** after monthly contract caps saved **₹180,800** on **₹4,136,200** in gross breaches (`measures.get_monthly_site_penalty_statement()`). Across the 14 contracted sites, overall SLA compliance stands at **67.84%** including `ON HOLD` tickets and **71.21%** when `ON HOLD` tickets are excluded (`measures.get_sla_compliance()`). Renewal risk is concentrated at **Manesar Hills** (**₹525,300** net; **53.19%** SLA) and **Lake Vista** (**₹457,100** net; **58.69%** SLA), while **Orchid Gardens** hit its ₹30,000 monthly penalty cap in **6 out of 12 months** (`measures.get_monthly_site_penalty_statement()`). Because the contract targets file does not list individual expiry dates, the two March renewal contracts should be checked directly against the ranked 14-site risk profile below—and the fastest way to cut penalties before March is fixing emergency dispatch for flat-level power outages (`NO POWER IN FLAT`), which alone caused **₹1,635,500** (`53.6%`) of all P1 emergency penalties (`measures.get_p1_emergency_requests()`).

---

## 1. Headline Performance & Traceability

| Metric | Verified Value | Exact Traceability (`civicpulse.duckdb` / `measures.py`) |
| :--- | ---: | :--- |
| **Validated Requests Raised** | **25,422** | `measures.get_request_volume()` -> `SELECT COUNT(*) FROM fact_requests` |
| **Completed Requests** | **22,408** (`88.14%`) | `measures.get_request_volume()` -> `COUNT(*) FILTER (WHERE is_completed)` |
| **Open Backlog (as of `2026-10-31`)** | **3,014** (`1,197` `ON HOLD`) | `measures.get_open_backlog_stats()` -> `COUNT(*) FILTER (WHERE NOT is_completed)` |
| **Time to Complete (Median / P90)** | **9.02 hrs / 72.27 hrs** | `measures.get_resolution_time_stats()` -> `PERCENTILE_CONT(0.50 / 0.90)` over `resolution_hrs` |
| **SLA Compliance (Incl. Hold)** | **67.84%** (`16,563 / 24,414`) | `measures.get_sla_compliance()` -> contracted requests (`sla_target_hrs IS NOT NULL`) |
| **SLA Compliance (Excl. Hold)** | **71.21%** (`16,563 / 23,259`) | `measures.get_sla_compliance()` -> contracted requests with `status != 'ON HOLD'` |
| **Total SLA Breaches** | **4,950** (`822` P1 / `2,456` P2 / `1,672` P3) | `measures.get_monthly_site_penalty_statement()` -> `SUM(total_breaches)` |
| **12-Month Gross Penalty** | **₹4,136,200** | `measures.get_monthly_site_penalty_statement()` -> `SUM(gross_penalty_rs)` |
| **Monthly Cap Savings** | **₹180,800** (`12` capped site-months) | `measures.get_monthly_site_penalty_statement()` -> `SUM(cap_savings_rs)` |
| **12-Month Net Payable Penalty** | **₹3,955,400** | `measures.get_monthly_site_penalty_statement()` -> `SUM(net_payable_penalty_rs)` |
| **Quarantined / Unallocated Rows** | **6,300** / **1,008** | `SELECT COUNT(*) FROM quarantine_requests` / `WHERE site_name = 'UNALLOCATED'` in `fact_requests` |

---

## 2. Site SLA Performance & Renewal Risk

Performance varies by **23.3 percentage points** across the 14 contracted sites (`53.19%` at `MANESAR HILLS` vs. `76.52%` at `MAPLE RESIDENCY`, `measures.get_sla_compliance(group_by=["site_name"])`). Just five sites—`MANESAR HILLS` (**₹525,300**), `LAKE VISTA` (**₹457,100**), `EMERALD ENCLAVE` (**₹444,800**), `ARAVALI HEIGHTS` (**₹370,000**), and `ORCHID GARDENS` (**₹317,300**)—generate **₹2,114,500** (**53.46%**) of AEFS's 12-month net payable penalty (`measures.get_monthly_site_penalty_statement()`).

![Contracted Site SLA Compliance Including vs Excluding Hold](charts/01_sla_compliance_by_site.png)

Monthly penalty caps saved **₹180,800** across **12 of 168 site-months** (`measures.get_monthly_site_penalty_statement()`), led by `ORCHID GARDENS` (capped in **6 months**: `2026-02` through `2026-05`, `2026-07`, and `2026-08`, saving **₹117,600**), `LAKE VISTA` (2 months: `2026-07`–`2026-08`, saving **₹40,100**), `MANESAR HILLS` (2 months: `2026-07`–`2026-08`, saving **₹10,600**), `CEDAR CREST` (`2026-07`, saving **₹9,000**), and `TULIP TERRACE` (`2026-07`, saving **₹3,500**). Note also that four `WORKING`-basis sites (`SILVER OAKS` ₹299,100, `PALM COURT` ₹256,700, `MAPLE RESIDENCY` ₹142,500, `GREEN MEADOWS` ₹111,400; **₹809,700** combined) are currently evaluated on elapsed clock hours (`sql/fact_requests.sql`) pending formal shift-calendar rules.

![12-Month Penalty Exposure by Site Net Payable vs Cap Savings](charts/02_penalty_vs_cap_by_site.png)

---

## 3. Seasonality, Open Backlog & P1 Emergency Hotspots

### 3.1 Monsoon Volume Surge (`2026-07` & `2026-08`)
Non-monsoon volume averaged `~1,800–2,280` requests per month (`₹244k–₹377k` net penalty), before surging over **70%** in July (`3,196` requests; **₹440,750** net) and August (`3,186` requests; **₹486,600** net)—two months that alone produced **₹927,350** (`23.45%` of annual net penalties) and triggered **8 of the 12** monthly caps (`measures.get_request_volume(group_by=["request_month"])`, `measures.get_monthly_site_penalty_statement()`).

![Monthly Service Volume Monsoon Surge and SLA Trend](charts/03_monthly_volume_and_sla_trend.png)

### 3.2 Open Backlog & `ON HOLD` Drag (`3,014` Open Tickets)
As of `2026-10-31 22:34:00`, **3,014 requests** remain open (`median age 3,972.03 hrs`, `P90 7,742.05 hrs`, `measures.get_open_backlog_stats()`): **1,197 `ON HOLD`** (`39.71%`), **1,064 `OPEN`** (`35.30%`), and **753 `ASSIGNED`** (`24.98%`). Because AEFS exports lack hold start/end timestamps, the `1,155` contracted `ON HOLD` tickets reduce overall SLA compliance by **3.37 percentage points** (`67.84%` incl. hold vs. `71.21%` excl. hold; `76.99%` among completed contracted tickets, `measures.get_sla_compliance()`).

![Open Backlog Breakdown by Priority and Status](charts/04_open_backlog_by_status.png)

### 3.3 P1 Emergency Root Cause (`NO POWER IN FLAT`)
P1 emergencies account for **₹3,052,500** (**73.80%**) of AEFS's ₹4,136,200 gross penalties (`822` P1 breaches vs. `2,456` P2 at ₹928,050 and `1,672` P3 at ₹155,650, `measures.get_monthly_site_penalty_statement()`). While technicians resolve `LIFT STUCK` (`1.18 hrs` median), `LIFT NOT WORKING` (`1.42 hrs`), and `POWER FAILURE` (`1.43 hrs`) well inside the 2–4 hour P1 window, **`NO POWER IN FLAT`** averages **5.98 hrs median** (`P90 25.35 hrs`, only **20.51%** SLA incl. hold), generating **454 breaches** and **₹1,635,500** (`53.58%` of all P1 penalties, `measures.get_p1_emergency_requests()`, `measures.get_resolution_time_stats(mapped_priority="P1")`).

![P1 Emergency Hotspot NO POWER IN FLAT](charts/05_p1_breaches_by_category.png)

---

## 4. Data Quality & Governance

Ingestion validation gates (`src/ingestion/pipeline.py`) stripped all resident PII (`RESIDENT`, `MOBILE` verified absent via `tests/test_warehouse_and_measures.py`) and quarantined **6,300 non-conforming rows** (`SELECT quarantine_reason, COUNT(*) FROM quarantine_requests GROUP BY 1`): **5,105** `OUT_OF_SCOPE_CATEGORY` (`AMENITY BOOKING`, `VISITOR PASS`), **815** `DUPLICATE_REQ_NO`, **251** `COMPLETED_BEFORE_RAISED`, and **129** `TEST_ROW`. An additional **1,008 valid rows** (`77` P1, `252` P2, `679` P3; `113` open) arrived with blank `SITE` fields (`UNALLOCATED` in `fact_requests`) and were excluded from contracted SLA & penalty billing.

![Data Quality Quarantine Breakdown](charts/06_quarantine_breakdown.png)

---

## 5. Three High-Impact Recommendations for Q1–Q2

1. **Fix `NO POWER IN FLAT` Emergency Dispatch Routing (Estimated Saving: ₹800,000–₹1,050,000/yr):**  
   Configure automatic P1 escalation for `ELECTRICAL - NO POWER IN FLAT` so flat-level outages receive the same emergency dispatch as `POWER FAILURE` (`1.43 hrs` median vs. `5.98 hrs`). Lifting `NO POWER IN FLAT` SLA compliance from **20.51%** to **60%** eliminates ~275 P1 breaches (`~₹1.0M` annualized savings across `₹1,635,500` current exposure).
2. **Execute Site Turnarounds at Top-Penalty Estates & Pre-Stage Monsoon Standby Capacity (Estimated Saving: ₹450,000–₹650,000/yr):**  
   Prioritize shift staffing and P1/P2 triage audits at `MANESAR HILLS` (**₹525,300** net) and `LAKE VISTA` (**₹457,100** net), renegotiate `ORCHID GARDENS`'s `₹30,000` cap / SLA tier (`6/12` months capped) alongside codified `WORKING`-hours calendars (`₹809,700` combined exposure across 4 sites), and pre-contract temporary electrical/plumbing teams before July–August (`₹927,350` penalty spike in 2 months).
3. **Mandate `ON HOLD` Timestamps, `SITE` Capture, and Backlog Closure Sweep (`3,014` Open Tickets):**  
   Add `HOLD_START_TS`/`HOLD_END_TS` and `HOLD_REASON` to AEFS exports so client-caused delays (`1,197` `ON HOLD` tickets driving `-3.37 pp` SLA drag) can be contractually paused, run a Q1 closure sprint on the `223` open P1 tickets, and enforce mandatory `SITE` + chronological timestamp validation in the intake portal to eliminate `1,008` `UNALLOCATED` tickets and `6,300` quarantined rows.
