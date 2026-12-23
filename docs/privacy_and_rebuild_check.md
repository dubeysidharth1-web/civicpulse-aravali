# Week 4 Release Readiness — Privacy & Clean Rebuild Verification

**Verified On:** `2026-12-23`  
**Branch:** `main`  
**Python Environment:** `.venv` (Python `3.13.9`, `pandas 3.1.1`, `duckdb 2.0.1`, `pytest 9.2.0`)

---

## 1. Zero-PII & Privacy Verification

All processed outputs, DuckDB warehouse tables/views, SQL models, reports, and dashboard code outside `data/raw/` were audited for personal data (`RESIDENT`, `MOBILE`, resident names, street addresses, and 10-digit phone numbers):

| Target Scope | Check Performed | Result |
| :--- | :--- | :--- |
| **`stg_requests`, `fact_requests`, `quarantine_requests`** | `DESCRIBE` column audit for `RESIDENT`, `MOBILE`, `PHONE`, `EMAIL`, `ADDRESS`, `NAME` | **PASS** — `0` PII columns (`12`, `21`, and `10` columns respectively) |
| **`dim_site`, `dim_category`, `daily_site_summary`** | `DESCRIBE` column audit for PII fields | **PASS** — `0` PII columns (`10`, `3`, and `14` columns respectively) |
| **`fact_requests.flat_no`** | Distinct value inspection | **PASS** — Unit/tower codes only (e.g., `1-1001`, `1-1002`), no street addresses |
| **`fact_requests` & `quarantine_requests` text columns** | DuckDB regex scan (`\b[6-9][0-9]{9}\b`) for 10-digit mobile numbers | **PASS** — `0` phone number matches |
| **`src/app/dashboard.py`** | Static scan for `RESIDENT`, `MOBILE`, and 10-digit phone patterns | **PASS** — `0` references or phone numbers |
| **Repo docs, reports, SQL, and `measures.py` (11 files)** | Regex scan across `src/app/dashboard.py`, `src/modeling/measures.py`, `sql/*.sql`, `docs/*.md`, `report/*.md` | **PASS** — `0` phone numbers found |

---

## 2. Clean DuckDB Rebuild & Test Verification

1. **Removed Warehouse File:** Deleted `data/processed/civicpulse.duckdb` (`Test-Path` returned `False`).
2. **ISO-8601 Date Parsing Hardening (`src/ingestion/pipeline.py`):** During the rebuild check under `pandas 3.1.1`, `pd.to_datetime(..., format="mixed", dayfirst=True)` was observed swapping month/day on `YYYY-MM-DDTHH:MM:SS` strings (`25,307` vs. `25,422` rows). Updated `parse_mixed_dates` in `src/ingestion/pipeline.py` to parse `^\d{4}-\d{2}-\d{2}` strings with `format="ISO8601"` before parsing remaining formats with `format="mixed", dayfirst=True`.
3. **Ingestion Pipeline Rebuild:**
   - Command: `.venv\Scripts\python.exe src\ingestion\pipeline.py`
   - Result: Exit code `0` — `25,422` clean requests loaded, `6,300` quarantined (`5,105` `OUT_OF_SCOPE_CATEGORY`, `815` `DUPLICATE_REQ_NO`, `251` `COMPLETED_BEFORE_RAISED`, `129` `TEST_ROW`), `31,722` total rows accounted.
4. **DuckDB Star-Schema Build:**
   - Command: `.venv\Scripts\python.exe src\modeling\build_warehouse.py`
   - Result: Exit code `0` — staged `stg_requests` (`25,422`) and `stg_targets` (`14`); built `dim_category` (`15`), `dim_site` (`15`), `dim_calendar` (`423`), `fact_requests` (`25,422`), and `daily_site_summary` (`5,475`).
5. **Automated Test Suite:**
   - Command: `.venv\Scripts\python.exe -m pytest -v tests\test_warehouse_and_measures.py`
   - Result: **`6 passed in 0.83s`** (`test_warehouse_row_counts_and_uniqueness`, `test_zero_pii_leakage`, `test_volume_and_backlog_reconciliation`, `test_resolution_time_invariants`, `test_sla_compliance_percentages`, `test_monthly_penalty_cap_math`).

**Release Readiness Status:** **READY** — Zero PII exposure outside `data/raw/` and clean end-to-end rebuild verified.
