# CivicPulse Aravali — Warehouse Architecture & Data Quality Design

**Database:** `data/processed/civicpulse.duckdb`  
**Ingestion Pipeline:** `src/ingestion/pipeline.py`  
**Warehouse Builder & SQL Models:** `src/modeling/build_warehouse.py`, `sql/*.sql`  
**Schema Verified Against Live DuckDB:** `2026-12-09`

---

## Architecture Overview

1. **Ingestion & Quarantine (`src/ingestion/pipeline.py`):** Reads monthly AEFS CSV exports (`data/raw/AEFS_requests_20*.csv`) and contract SLA targets (`data/raw/AEFS_requests_targets.csv`), immediately drops PII columns (`RESIDENT`, `MOBILE`), standardizes sites/categories/timestamps, routes non-conforming rows to `requests_quarantine.parquet`, writes validated rows to `requests_clean.parquet`, and appends execution audit metrics to `run_logs.parquet`.
2. **Staging (`src/modeling/build_warehouse.py`):** Exposes `requests_clean.parquet` as `stg_requests` and `dim_targets.parquet` as `stg_targets` in DuckDB, alongside ingestion views `quarantine_requests` and `etl_run_logs`.
3. **Star Schema & Marts (`sql/*.sql`):** Executes five ordered SQL models (`dim_category`, `dim_site`, `dim_calendar`, `fact_requests`, `daily_site_summary`) to materialize analytical tables in `civicpulse.duckdb`.

---

## Tables

### 1. `stg_requests`
- **Object Type:** `VIEW` (backed by `data/processed/requests_clean.parquet`)
- **Verified Row Count:** `25,422`
- **Grain:** One row per validated, deduplicated maintenance request (`REQ_NO`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `REQ_NO` | `VARCHAR` | Standardized uppercase unique request identifier. |
| `raised_ts` | `TIMESTAMP_NS` | Parsed request raised timestamp. |
| `completed_ts` | `TIMESTAMP_NS` | Parsed request completion timestamp (`NULL` if still open). |
| `CATEGORY_CLEAN` | `VARCHAR` | Standardized maintenance category from `CATEGORY_CLEAN_MAP`. |
| `PRIORITY_MAPPED` | `VARCHAR` | Standardized SLA priority tier (`P1`, `P2`, or `P3`). |
| `SITE_CLEAN` | `VARCHAR` | Normalized site name (`SITE_MAP`) or `'UNALLOCATED'`. |
| `STATUS_CLEAN` | `VARCHAR` | Standardized uppercase status (`OPEN`, `ASSIGNED`, `ON HOLD`, `COMPLETED`). |
| `SOURCE_CLEAN` | `VARCHAR` | Standardized intake channel (`APP`, `HELPDESK`, `SITE OFFICE`). |
| `FLAT_CLEAN` | `VARCHAR` | Standardized uppercase flat/unit identifier. |
| `PRIORITY` | `VARCHAR` | Raw source priority value preserved for auditability. |
| `source_file` | `VARCHAR` | Originating raw CSV filename for idempotent reloads. |
| `request_month` | `VARCHAR` | `YYYY-MM` period derived from `raised_ts`. |

---

### 2. `stg_targets`
- **Object Type:** `VIEW` (backed by `data/processed/dim_targets.parquet`)
- **Verified Row Count:** `14`
- **Grain:** One row per contracted AEFS residential/commercial site (`SITE`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `SITE` | `VARCHAR` | Uppercase contracted site name. |
| `P1_HRS` | `BIGINT` | Contractual P1 Emergency SLA target in hours. |
| `P2_HRS` | `BIGINT` | Contractual P2 Urgent SLA target in hours. |
| `P3_HRS` | `BIGINT` | Contractual P3 Routine SLA target in hours. |
| `HOURS_BASIS` | `VARCHAR` | Contractual SLA measurement basis (`CLOCK` or `WORKING`). |
| `P1_RATE` | `BIGINT` | Per-breach penalty rate in INR for P1 requests. |
| `P2_RATE` | `BIGINT` | Per-breach penalty rate in INR for P2 requests. |
| `P3_RATE` | `BIGINT` | Per-breach penalty rate in INR for P3 requests. |
| `MONTHLY_CAP_RS` | `BIGINT` | Maximum monthly payable penalty cap in INR for the site. |

---

### 3. `quarantine_requests`
- **Object Type:** `VIEW` (backed by `data/processed/requests_quarantine.parquet`)
- **Verified Row Count:** `6,300`
- **Grain:** One row per quarantined raw record rejected by ingestion row-checks (PII columns stripped prior to write).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `REQ_NO` | `VARCHAR` | Raw request number (trimmed/uppercased). |
| `RAISED_ON` | `VARCHAR` | Raw raised timestamp string from source CSV. |
| `COMPLETED_ON` | `VARCHAR` | Raw completed timestamp string from source CSV. |
| `CATEGORY` | `VARCHAR` | Raw category string from source CSV. |
| `SITE` | `VARCHAR` | Raw site string from source CSV. |
| `STATUS` | `VARCHAR` | Raw status string from source CSV. |
| `SOURCE` | `VARCHAR` | Raw channel string from source CSV. |
| `FLAT` | `VARCHAR` | Raw flat/unit string from source CSV. |
| `quarantine_reason` | `VARCHAR` | First failing row-check reason code (see Section `Row-Check Reason Codes`). |
| `source_file` | `VARCHAR` | Originating raw CSV filename. |

---

### 4. `etl_run_logs`
- **Object Type:** `VIEW` (backed by `data/processed/run_logs.parquet`)
- **Verified Row Count:** `25`
- **Grain:** One row per monthly file ingestion execution.

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `run_timestamp` | `VARCHAR` | ISO-8601 execution timestamp (seconds precision). |
| `file_name` | `VARCHAR` | Basename of the ingested CSV file. |
| `rows_read` | `BIGINT` | Total raw rows read from the CSV file. |
| `rows_loaded` | `BIGINT` | Validated rows written to `requests_clean.parquet`. |
| `rows_set_aside` | `BIGINT` | Rejected rows routed to `requests_quarantine.parquet`. |
| `time_taken_sec` | `DOUBLE` | Wall-clock ingestion duration in seconds. |

---

### 5. `dim_category`
- **Object Type:** `BASE TABLE` (built by `sql/dim_category.sql`)
- **Verified Row Count:** `15`
- **Grain:** One row per unique standardized maintenance category (`category_name`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `category_name` | `VARCHAR` | Standardized maintenance category name. |
| `mapped_priority` | `VARCHAR` | Agreed SLA priority tier (`P1`, `P2`, `P3`). |
| `priority_label` | `VARCHAR` | Human-readable priority label (`Emergency`, `Urgent`, `Routine`). |

---

### 6. `dim_site`
- **Object Type:** `BASE TABLE` (built by `sql/dim_site.sql`)
- **Verified Row Count:** `15` (`14` contracted sites + `UNALLOCATED`)
- **Grain:** One row per unique standardized site (`site_name`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `site_name` | `VARCHAR` | Standardized site name (or `'UNALLOCATED'`). |
| `is_contracted` | `BOOLEAN` | `TRUE` if site exists in `stg_targets`; `FALSE` for `'UNALLOCATED'`. |
| `p1_sla_hrs` | `BIGINT` | Contracted P1 SLA target hours (`NULL` if uncontracted). |
| `p2_sla_hrs` | `BIGINT` | Contracted P2 SLA target hours (`NULL` if uncontracted). |
| `p3_sla_hrs` | `BIGINT` | Contracted P3 SLA target hours (`NULL` if uncontracted). |
| `hours_basis` | `VARCHAR` | Contractual SLA basis (`CLOCK` or `WORKING`; `NULL` if uncontracted). |
| `p1_penalty_rate_rs` | `BIGINT` | P1 SLA breach penalty rate in INR (`NULL` if uncontracted). |
| `p2_penalty_rate_rs` | `BIGINT` | P2 SLA breach penalty rate in INR (`NULL` if uncontracted). |
| `p3_penalty_rate_rs` | `BIGINT` | P3 SLA breach penalty rate in INR (`NULL` if uncontracted). |
| `monthly_cap_rs` | `BIGINT` | Monthly penalty cap in INR (`NULL` if uncontracted). |

---

### 7. `dim_calendar`
- **Object Type:** `BASE TABLE` (built by `sql/dim_calendar.sql`)
- **Verified Row Count:** `423` (`2025-11-01` through `2026-12-28`)
- **Grain:** One row per calendar date (`cal_date`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `cal_date` | `DATE` | Calendar date across full raised-to-completed activity span. |
| `year_num` | `INTEGER` | Four-digit calendar year. |
| `month_num` | `INTEGER` | Month number (`1`–`12`). |
| `year_month` | `VARCHAR` | Year-month string (`YYYY-MM`). |
| `month_name` | `VARCHAR` | Full English month name. |
| `quarter_num` | `INTEGER` | Calendar quarter (`1`–`4`). |
| `day_of_month` | `INTEGER` | Day of month (`1`–`31`). |
| `day_of_week` | `INTEGER` | ISO day of week (`1` = Monday, `7` = Sunday). |
| `day_name` | `VARCHAR` | Full English weekday name. |
| `is_weekend` | `BOOLEAN` | `TRUE` for Saturday/Sunday (`day_of_week IN (6, 7)`). |

---

### 8. `fact_requests`
- **Object Type:** `BASE TABLE` (built by `sql/fact_requests.sql`)
- **Verified Row Count:** `25,422`
- **Grain:** One row per unique valid maintenance request (`req_no`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `req_no` | `VARCHAR` | Unique validated request identifier. |
| `raised_ts` | `TIMESTAMP_NS` | Request raised timestamp. |
| `completed_ts` | `TIMESTAMP_NS` | Request completion timestamp (`NULL` if open). |
| `raised_date` | `DATE` | Calendar date derived from `raised_ts`. |
| `completed_date` | `DATE` | Calendar date derived from `completed_ts`. |
| `request_month` | `VARCHAR` | `YYYY-MM` cohort month from `raised_ts`. |
| `site_name` | `VARCHAR` | Foreign key to `dim_site.site_name`. |
| `category_name` | `VARCHAR` | Foreign key to `dim_category.category_name`. |
| `mapped_priority` | `VARCHAR` | Standardized SLA priority (`P1`, `P2`, `P3`). |
| `priority_label` | `VARCHAR` | Priority label (`Emergency`, `Urgent`, `Routine`). |
| `raw_priority` | `VARCHAR` | Original raw priority string from CSV export. |
| `status` | `VARCHAR` | Standardized request status (`OPEN`, `ASSIGNED`, `ON HOLD`, `COMPLETED`). |
| `source_channel` | `VARCHAR` | Intake channel (`APP`, `HELPDESK`, `SITE OFFICE`). |
| `flat_no` | `VARCHAR` | Standardized flat/unit reference. |
| `source_file` | `VARCHAR` | Originating raw CSV filename. |
| `is_completed` | `BOOLEAN` | `TRUE` when `completed_ts IS NOT NULL`. |
| `sla_target_hrs` | `BIGINT` | Applicable contractual SLA hours for `(site_name, mapped_priority)`. |
| `hours_basis` | `VARCHAR` | Site contractual SLA hours basis (`CLOCK` or `WORKING`). |
| `penalty_rate_rs` | `BIGINT` | Applicable INR penalty per breach for `(site_name, mapped_priority)`. |
| `resolution_hrs` | `DOUBLE` | Elapsed clock hours from `raised_ts` to `completed_ts` (rounded to 2 decimals). |
| `is_sla_breached` | `BOOLEAN` | `TRUE` if completed and `resolution_hrs > sla_target_hrs`; `NULL` if open or uncontracted. |

---

### 9. `daily_site_summary`
- **Object Type:** `BASE TABLE` (built by `sql/daily_site_summary.sql`)
- **Verified Row Count:** `5,475` (`365` days in raised-request window × `15` sites)
- **Grain:** One row per calendar date (`summary_date`, `2025-11-01` to `2026-10-31`) and site (`site_name`).

| Column | DuckDB Type | Description |
| :--- | :--- | :--- |
| `summary_date` | `DATE` | Calendar date within the raised-request window. |
| `year_month` | `VARCHAR` | Year-month string (`YYYY-MM`). |
| `is_weekend` | `BOOLEAN` | `TRUE` if `summary_date` falls on Saturday or Sunday. |
| `site_name` | `VARCHAR` | Site identifier (`dim_site.site_name`). |
| `is_contracted` | `BOOLEAN` | `TRUE` for contracted sites; `FALSE` for `'UNALLOCATED'`. |
| `total_requests` | `BIGINT` | Total requests raised on `summary_date` at `site_name`. |
| `p1_requests` | `BIGINT` | P1 Emergency requests raised on `summary_date`. |
| `p2_requests` | `BIGINT` | P2 Urgent requests raised on `summary_date`. |
| `p3_requests` | `BIGINT` | P3 Routine requests raised on `summary_date`. |
| `completed_requests` | `BIGINT` | Raised-cohort requests that have a completion timestamp. |
| `open_requests` | `BIGINT` | Raised-cohort requests currently open (`NOT is_completed`). |
| `sla_breached_requests` | `BIGINT` | Raised-cohort requests breaching contract SLA hours. |
| `avg_resolution_hrs` | `DOUBLE` | Mean `resolution_hrs` across completed requests raised on `summary_date`. |
| `estimated_penalty_rs` | `HUGEINT` | Uncapped sum of `penalty_rate_rs` for SLA-breached requests raised on `summary_date`. |

---

## Row-Check Reason Codes

Every raw row read in `ingest_month_file` (`src/ingestion/pipeline.py`) is stripped of PII (`RESIDENT`, `MOBILE`) and evaluated against six sequential quality gates before loading. Failing rows are routed to `quarantine_requests` with the first triggered `quarantine_reason`:

| Order | Reason Code | One-Line Definition | Verified Row Count |
| :---: | :--- | :--- | ---: |
| 1 | `TEST_ROW` | Rejects synthetic QA/test records where standardized `CATEGORY` equals `'TEST'`. | 129 |
| 2 | `OUT_OF_SCOPE_CATEGORY` | Excludes non-maintenance service categories (`AMENITY BOOKING`, `VISITOR PASS`) outside AEFS SLA scope. | 5,105 |
| 3 | `UNKNOWN_CATEGORY` | Quarantines records whose `CATEGORY` is absent from the approved `CATEGORY_CLEAN_MAP` SLA mapping. | 0 |
| 4 | `UNKNOWN_SITE` | Quarantines records with a non-empty `SITE` not recognized in `SITE_MAP` (blank `SITE` maps to `'UNALLOCATED'`). | 0 |
| 5a | `INVALID_RAISED_DATE` | Quarantines records where `RAISED_ON` fails multi-format timestamp parsing (`raised_ts IS NULL`). | 0 |
| 5b | `COMPLETED_BEFORE_RAISED` | Rejects temporally impossible records where `completed_ts < raised_ts`. | 251 |
| 6 | `DUPLICATE_REQ_NO` | Deduplicates repeated `REQ_NO` entries across intake channels or overlapping monthly exports. | 815 |
| — | **Total Quarantined** | **All rows set aside (`requests_quarantine.parquet` / `quarantine_requests`).** | **6,300** |

> **Row-Count Reconciliation:** `25,422` validated rows (`fact_requests`) + `6,300` quarantined rows (`quarantine_requests`) = `31,722` unique deduplicated-run source rows accounted for with zero silent drops.

---

## Approval Log

| Role | Reviewer / Representative | Scope Approved | Status | Date | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Engineering Lead** | Sidharth Shanker Dubey | Warehouse schema, quarantine gates, and metric reconciliation | Pending Sign-Off | — | Schema and row counts verified against `civicpulse.duckdb` (`2026-12-09`) |
| **Technical Mentor** | *Pending Assignment* | Architecture review, DuckDB modeling standards, and QA gates | Pending Sign-Off | — | — |
| **Client Sponsor (AEFS)** | *Pending Assignment* | Quarantine business rules, `ON HOLD` SLA policy, and monthly cap statement | Pending Sign-Off | — | — |
