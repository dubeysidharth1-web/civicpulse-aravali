# Phase 2 Week 1 — Clean Clone & Phase 1 Verification Check

**Verified On:** `2026-12-28`  
**Repository:** `dubeysidharth1-web/civicpulse-aravali`  
**Branch:** `main` (base commit `e44ceda`)  
**Verified By:** Sidharth Shanker Dubey  
**Python Environment:** `.venv` — Python `3.13.9`, `duckdb 2.0.1`, `pandas 3.1.1`, `pyarrow 26.0.1`, `pytest 9.2.0`

---

## 1. Summary

Phase 1 ingestion, DuckDB star-schema warehouse build, automated tests, and single-source-of-truth KPI figures in `src/modeling/measures.py` were verified end-to-end before starting Phase 2 ML work.

| Verification Check | Status | Result |
| :--- | :---: | :--- |
| Ingestion pipeline (`src/ingestion/pipeline.py`) | **PASS** | `25,422` clean requests, `6,300` quarantined, `31,722` total rows accounted |
| Warehouse build (`src/modeling/build_warehouse.py`) | **PASS** | All 2 staging views and 5 SQL models built cleanly |
| Automated test suite (`tests/test_warehouse_and_measures.py`) | **PASS** | **`6/6 passed in 2.37s`** |
| KPI reconciliation (`src/modeling/measures.py`) | **PASS** | **67.84%** SLA (incl. hold), **₹3,955,400** net payable penalty |

---

## 2. Exact Commands Executed (PowerShell)

> **Important Note on Re-running `pipeline.py`:** Because `data/processed/civicpulse.duckdb` is tracked in Git for Streamlit Cloud (`66bd30c`) and contains a materialized `fact_requests` **table** created by `build_warehouse.py`, running `src/ingestion/pipeline.py` directly on an existing warehouse fails at `rebuild_duckdb()` with:
> `_duckdb.CatalogException: Existing object "fact_requests" is of type Table, trying to replace with type View`.  
> Removing `data/processed/civicpulse.duckdb` first allows a clean end-to-end rebuild. (Follow-up hardening item: drop `fact_requests` table/view safely inside `rebuild_duckdb()`.)

```powershell
# 1. Remove pre-existing materialized DuckDB file (required on re-run after build_warehouse.py)
Remove-Item data\processed\civicpulse.duckdb -ErrorAction SilentlyContinue

# 2. Run Phase 1 ingestion pipeline (reads 12 monthly raw CSVs + targets, strips PII, quarantines invalid rows)
.venv\Scripts\python.exe src\ingestion\pipeline.py

# 3. Build DuckDB star-schema warehouse models
.venv\Scripts\python.exe src\modeling\build_warehouse.py

# 4. Run automated warehouse & metric reconciliation tests
.venv\Scripts\python.exe -m pytest -v tests\test_warehouse_and_measures.py
```

---

## 3. Step-by-Step Verified Output

### 3.1 Ingestion Pipeline (`src/ingestion/pipeline.py`)
All 12 monthly CSVs (`AEFS_requests_2025_11.csv` through `AEFS_requests_2026_10.csv`) ingested cleanly:

| Source File | Rows Read | Loaded | Quarantined | Time (s) |
| :--- | ---: | ---: | ---: | ---: |
| `AEFS_requests_2025_11.csv` | 2,321 | 1,882 | 439 | 2.218 |
| `AEFS_requests_2025_12.csv` | 2,297 | 1,802 | 495 | 1.614 |
| `AEFS_requests_2026_01.csv` | 2,326 | 1,844 | 482 | 1.655 |
| `AEFS_requests_2026_02.csv` | 2,193 | 1,765 | 428 | 1.908 |
| `AEFS_requests_2026_03.csv` | 2,112 | 1,695 | 417 | 1.524 |
| `AEFS_requests_2026_04.csv` | 2,693 | 2,161 | 532 | 1.698 |
| `AEFS_requests_2026_05.csv` | 2,843 | 2,278 | 565 | 1.519 |
| `AEFS_requests_2026_06.csv` | 2,331 | 1,880 | 451 | 1.291 |
| `AEFS_requests_2026_07.csv` | 3,904 | 3,196 | 708 | 2.247 |
| `AEFS_requests_2026_08.csv` | 4,006 | 3,186 | 820 | 2.126 |
| `AEFS_requests_2026_09.csv` | 2,256 | 1,800 | 456 | 1.603 |
| `AEFS_requests_2026_10.csv` | 2,440 | 1,933 | 507 | 1.715 |
| **Total** | **31,722** | **25,422** | **6,300** | — |

**Quarantine Reason Breakdown:**

| Reason Code | Row Count |
| :--- | ---: |
| `OUT_OF_SCOPE_CATEGORY` | 5,105 |
| `DUPLICATE_REQ_NO` | 815 |
| `COMPLETED_BEFORE_RAISED` | 251 |
| `TEST_ROW` | 129 |
| **Total Quarantined** | **6,300** |

### 3.2 Warehouse Build (`src/modeling/build_warehouse.py`)

| Object | Type | Source | Verified Rows |
| :--- | :--- | :--- | ---: |
| `stg_requests` | `VIEW` | `requests_clean.parquet` | 25,422 |
| `stg_targets` | `VIEW` | `dim_targets.parquet` | 14 |
| `dim_category` | `TABLE` | `sql/dim_category.sql` | 15 |
| `dim_site` | `TABLE` | `sql/dim_site.sql` | 15 |
| `dim_calendar` | `TABLE` | `sql/dim_calendar.sql` | 423 |
| `fact_requests` | `TABLE` | `sql/fact_requests.sql` | 25,422 |
| `daily_site_summary` | `TABLE` | `sql/daily_site_summary.sql` | 5,475 |

### 3.3 Test Suite (`pytest -v tests/test_warehouse_and_measures.py`)
Result: **`6 passed in 2.37s`**

- `test_warehouse_row_counts_and_uniqueness` — **PASSED**
- `test_zero_pii_leakage` — **PASSED**
- `test_volume_and_backlog_reconciliation` — **PASSED**
- `test_resolution_time_invariants` — **PASSED**
- `test_sla_compliance_percentages` — **PASSED**
- `test_monthly_penalty_cap_math` — **PASSED**

---

## 4. Verified Phase 1 Baseline Figures

Re-verified directly via `src/modeling/measures.py` against the freshly rebuilt `data/processed/civicpulse.duckdb`:

| Metric | Verified Value | Details |
| :--- | ---: | :--- |
| **Validated Requests** | **25,422** | `22,408` completed (`88.14%`), `3,014` open (`1,064` `OPEN`, `753` `ASSIGNED`, `1,197` `ON HOLD`) |
| **Quarantined Rows** | **6,300** | Zero silent drops (`25,422 + 6,300 = 31,722`) |
| **SLA Compliance (Incl. Hold)** | **67.84%** | `16,563 / 24,414` contracted requests |
| **SLA Compliance (Excl. Hold)** | **71.21%** | `16,563 / 23,259` contracted requests excluding `ON HOLD` (`76.99%` of completed) |
| **Net Payable Penalty Exposure** | **₹3,955,400** | Gross **₹4,136,200** minus **₹180,800** cap savings (`12` of `168` site-months capped; `4,950` breaches) |
| **Time to Complete (All Completed)** | **9.02 h median / 72.27 h P90** | Mean `30.31 h` (`P1`: `2.33 h` / `13.81 h`, `P2`: `10.52 h` / `92.68 h`, `P3`: `10.03 h` / `71.81 h`) |
| **Raised Request Window** | `2025-11-01` to `2026-10-31` | `365` days; `5,110` contracted site-days averaging `4.78` requests/day (range `0–18`) |

---

## 5. Phase 2 Environment Readiness Note

Checked installed packages in `.venv`:

- **Already installed:** `scikit-learn`, `fastapi`, `uvicorn`, `streamlit`, `altair`, `prefect`
- **To be installed & pinned in `requirements.txt` for Phase 2:** `lightgbm`, `mlflow`

**Sign-off Status:** **PASS — Phase 1 baseline verified; safe to proceed with Phase 2 feature engineering and modeling.**
