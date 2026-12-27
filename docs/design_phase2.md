# CivicPulse Phase 2 — Technical Design Update

**Document:** `docs/design_phase2.md`  
**Release:** 2.0 (Forecasting, Resolution-Time Prediction & MLOps)  
**Owner:** Sidharth Shanker Dubey  
**Date:** `2026-12-28`  
**Baseline Warehouse:** `data/processed/civicpulse.duckdb` (verified `2026-12-28`, `25,422` requests, `6,300` quarantined, `67.84%` SLA, `₹3,955,400` net penalty)

---

## 1. Objectives & Phase 1 Grounding

Phase 1 delivered an auditable DuckDB star schema (`fact_requests`, `daily_site_summary`, `dim_site`, `dim_category`, `dim_calendar`), single-source KPI logic (`src/modeling/measures.py`), and an executive Streamlit dashboard (`src/app/dashboard.py`). Phase 2 adds forward-looking decision support on top of the exact same verified warehouse with **zero PII** and **strict temporal leakage guardrails**:

1. **14-Day Daily Request Volume Forecast per Site** — supports staffing, shift planning, and monsoon standby readiness.
2. **Ticket-Level Resolution-Time (TTC) Prediction & Risk Flags** — flags incoming `P1`/`P2`/`P3` requests likely to breach contractual SLA targets before dispatch delays turn into penalties.
3. **Serving & MLOps Layer** — reproducible MLflow tracking, FastAPI inference endpoints, and seamless integration into the existing Streamlit dashboard.

---

## 2. Workstream A — 14-Day Daily Request Volume Forecast

### 2.1 Target & Granularity
- **Target:** `total_requests` (non-negative integer count of validated requests raised on a calendar day).
- **Granularity:** Daily × contracted site (`summary_date` × `site_name`), sourced from `daily_site_summary` where `is_contracted = TRUE`.
- **Verified Historical Span:** `2025-11-01` to `2026-10-31` (`365` days × `14` contracted sites = `5,110` rows; mean `4.78` requests/site-day, min `0`, max `18`).
- **Forecast Horizon:** `H = 14` days ahead per site (`t+1` through `t+14`), plus aggregated portfolio daily totals.
- **Note on `UNALLOCATED`:** Excluded from contracted staffing forecasts by default (`1,008` rows across 12 months); kept visible in Phase 1 data-quality monitoring.

### 2.2 Candidate Features (All Strictly Available at Forecast Origin `t`)
- **Calendar & Seasonality:** `day_of_week`, `is_weekend`, `day_of_month`, `month_num`, cyclical encodings (`sin`/`cos` of day-of-week & day-of-year), monsoon regime flag (`Jul–Aug` historical surge indicator — noted carefully to avoid overfitting a single summer).
- **Lags (Computed per Site, Shifted Strictly ≤ `t`):** `lag_1`, `lag_7`, `lag_14`, `lag_21`, `lag_28`.
- **Rolling Statistics (Ending at `t`):** `rolling_mean_7`, `rolling_mean_14`, `rolling_mean_28`, `rolling_std_7`, `rolling_max_14` (all shifted by `1` before windowing for training rows).
- **Static Site Context:** `site_name` (categorical/encoded), `hours_basis` (`CLOCK` vs. `WORKING`), historical site share / baseline volume computed inside each training fold.
- **Forecast Strategy:** Direct multi-step horizon modeling (`horizon` feature `1..14` or per-horizon models) so lag features do not compound prediction drift unnecessarily across days `1–14`.

### 2.3 Baseline vs. ML Models
| Tier | Model | Library | Purpose |
| :--- | :--- | :--- | :--- |
| **Baseline 1** | Seasonal Naive (`lag_7`, repeated for days `8–14`) | `pandas` / `numpy` | Minimum weekday-aware benchmark |
| **Baseline 2** | Same-Weekday 4-Week Rolling Mean | `pandas` | Smooth low-variance operational benchmark |
| **ML Baseline** | `Ridge` / `HistGradientBoostingRegressor` (Poisson or squared error) | `scikit-learn` (installed) | Fast linear & tree baselines with zero extra deps |
| **Primary ML** | `LightGBM` Regressor (`poisson` / `tweedie` / `l2`, clipped ≥ `0`) | `lightgbm` (to install) | Primary nonlinear tabular model handling site interactions and count skew |

### 2.4 Backtest Strategy
- **Rolling-Origin (Expanding Window) Cross-Validation:** No random splits.
  - Minimum initial training window: `~180` days (`2025-11-01` to `2026-04-30`).
  - Step size: `14` days; forecast horizon: `14` days.
  - Yields ~12 sequential non-overlapping test windows covering pre-monsoon, **monsoon surge (`2026-07`–`2026-08`)**, and post-monsoon (`2026-09`–`2026-10`).
- **Reporting Slices:** Report overall metrics, per-site metrics (highlighting top-penalty sites such as `MANESAR HILLS`, `LAKE VISTA`, `EMERALD ENCLAVE`, `ARAVALI HEIGHTS`, `ORCHID GARDENS`), and monsoon vs. non-monsoon windows separately.

### 2.5 Evaluation Metrics
- **MAE** (primary business error in requests/site-day)
- **RMSE** (penalizes large peak-day errors during surges)
- **MAPE** (computed only on `y_true > 0` days, always paired with **zero-count share**)
- **WAPE** (`SUM(|y - ŷ|) / SUM(y)`) and **sMAPE** — required companion metrics because daily site counts drop to `0` (verified min = `0`), which destabilizes raw MAPE.
- **Promotion Gate:** Selected ML model must beat both naive baselines on pooled backtest **MAE** and **WAPE** without severe degradation on top-5 penalty sites.

---

## 3. Workstream B — Resolution-Time (TTC) Prediction Model

### 3.1 Target, Population & Observed Distribution
- **Target:** `resolution_hrs` (elapsed clock hours from `raised_ts` to `completed_ts`), modeled on `log1p(resolution_hrs)` for point/skewed regression and directly for quantile prediction (`α = 0.50`, `α = 0.90`).
- **Training Population:** Completed requests in `fact_requests` where `is_completed = TRUE` (`22,408` rows overall; `21,513` at contracted sites).
- **Verified Historical TTC Distribution (`measures.get_resolution_time_stats()`):**

| Priority | Completed Tickets | Median TTC (h) | P90 TTC (h) | Mean TTC (h) | Operational Context |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **Overall** | 22,408 | 9.02 | 72.27 | 30.31 | Heavy right skew (`P90 / Median ≈ 8×`) |
| **P1 (Emergency)** | 1,718 | 2.33 | 13.81 | 5.61 | Skew driven by `NO POWER IN FLAT` (`5.98 h` median vs. `1.18–1.43 h` for other P1 categories) |
| **P2 (Urgent)** | 5,611 | 10.52 | 92.68 | 37.30 | Largest breach count (`2,456` breaches) |
| **P3 (Routine)** | 15,079 | 10.03 | 71.81 | 30.52 | Highest request volume |

- **Known Limitation (Right-Censoring):** `3,014` tickets remain open (`1,197` `ON HOLD`, `1,064` `OPEN`, `753` `ASSIGNED`) without hold start/end timestamps. Completed-only training may slightly underestimate extreme tail TTC on stalled tickets; this caveat will be surfaced alongside model metrics and tracked for future survival/censoring analysis.

### 3.2 P1 / P2 / P3 SLA Risk Flags
At ticket intake time, the model outputs predicted median TTC (`pred_ttc_p50_hrs`), upper-tail TTC (`pred_ttc_p90_hrs`), and contractual `sla_target_hrs` (from `dim_site`), mapping to an actionable triage risk flag:

| Risk Flag | Rule (Contracted Tickets with Known `sla_target_hrs`) | Actionable Meaning |
| :--- | :--- | :--- |
| **`HIGH`** | `pred_ttc_p50_hrs >= sla_target_hrs` **or** `pred_ttc_p90_hrs >= 1.5 × sla_target_hrs` | Immediate escalation / supervisor dispatch required |
| **`MEDIUM`** | `pred_ttc_p50_hrs >= 0.70 × sla_target_hrs` **or** `pred_ttc_p90_hrs >= sla_target_hrs` | Monitor closely; assign priority slot before SLA window closes |
| **`LOW`** | Otherwise (`pred_ttc_p90_hrs < sla_target_hrs`) | Standard routing |

Priority-specific thresholds (`P1`, `P2`, `P3`) can be calibrated on validation folds to balance precision/recall of true SLA breaches (`is_sla_breached = TRUE`), especially for `P1` where a single breach carries the highest penalty (`₹3,052,500` / `73.8%` of gross penalties).

### 3.3 Intake-Time Features & Leakage Guardrails
**Allowed Features (known strictly at `raised_ts`):**
- `site_name`, `category_name`, `mapped_priority`, `source_channel` (`APP`, `HELPDESK`, `SITE OFFICE`)
- Contract terms: `sla_target_hrs`, `hours_basis` (`CLOCK` vs. `WORKING`)
- Intake calendar features: `hour_of_day`, `day_of_week`, `is_weekend`, `month_num`
- **Strictly Historical Context Features** (computed only from tickets raised/completed *before* `raised_ts`):
  - Active open backlog count at `site_name` (and by `mapped_priority`) at `raised_ts`
  - Trailing 7-day / 30-day median TTC for `(site_name, category_name)` and `site_name` (only over tickets with `completed_ts < raised_ts`)
  - Trailing 7-day request volume at `site_name`

**Explicitly Forbidden / Leakage-Prone Columns (Enforced by Automated Tests):**
- `completed_ts`, `completed_date`, `resolution_hrs`, `is_completed`, `is_sla_breached`
- `status` (reflects post-intake lifecycle transitions such as `ON HOLD` / `COMPLETED`)
- `raw_priority` (inconsistent manual label; use standardized `mapped_priority`)
- `req_no`, `flat_no`, `source_file` (identifiers/metadata; prevents memorization)
- Any resident PII (`RESIDENT`, `MOBILE`) — already stripped in Phase 1 ingestion

### 3.4 Modeling & Evaluation Plan
- **Baselines:** Global priority median TTC and `(site_name, category_name)` historical median TTC.
- **ML Models:** `scikit-learn` `HistGradientBoostingRegressor` (quantile losses `0.50` / `0.90` + `L1`/`squared_error` on `log1p`) and `LightGBM` quantile/L1 regressors.
- **Validation Split:** Chronological split on `raised_ts` (e.g., Train: `2025-11`–`2026-06`, Val: `2026-07`–`2026-08` monsoon stress test, Test: `2026-09`–`2026-10` — plus rolling temporal CV check so monsoon shift is explicitly measured).
- **Metrics (Overall + by `P1`/`P2`/`P3` + Top Categories like `NO POWER IN FLAT`):**
  - **MAE** (hours, overall and per priority tier)
  - **P90 Absolute Error** (90th percentile of `|actual_ttc - predicted_ttc|`, capturing tail risk)
  - **Pinball Loss & Coverage** for P90 upper bound (target ~90% actuals ≤ `pred_ttc_p90_hrs`)
  - **RMSE** and derived **SLA Breach Flag Precision / Recall / F1** (evaluating the `HIGH`/`MEDIUM` risk flags against historical `is_sla_breached`)

---

## 4. Workstream C — Serving & MLOps Plan

### 4.1 Experiment Tracking (MLflow)
- **Dependency Status:** `mlflow` and `lightgbm` are not yet installed in `.venv` or listed in `requirements.txt` (verified `2026-12-28`). Add and pin both in Week 2 setup.
- **Backend:** Local file store (`mlruns/`, added to `.gitignore`) for Phase 2 development with zero external infra dependency; easy upgrade path to remote tracking server later.
- **Experiments:**
  - `civicpulse-volume-forecast`
  - `civicpulse-resolution-ttc`
- **Logged Per Run:** Model type & hyperparameters, training/validation date cutoffs, feature list hash, git commit SHA, CV metrics (MAE, RMSE, WAPE, guarded MAPE, P90 error, breach F1), per-site/per-priority metric CSV artifacts, residual plots, and serialized model artifact (`joblib` / MLflow model flavor).

### 4.2 FastAPI Inference Service
- **Dependency Status:** `fastapi` and `uvicorn` are already installed and listed in `requirements.txt`.
- **Planned Module:** `src/api/app.py` (or `src/service/main.py`) with Pydantic request/response schemas and read-only startup loading of promoted model artifacts.
- **Endpoints:**
  - `GET /health` — returns service status, active model versions, training cutoff dates, and warehouse snapshot date.
  - `POST /forecast/volume` — accepts `{ "sites": [...], "horizon_days": 14, "as_of_date": "YYYY-MM-DD" }` and returns daily predicted request volumes per site (plus portfolio aggregate).
  - `POST /predict/resolution` — accepts incoming ticket metadata (`site_name`, `category_name`, `mapped_priority`, `source_channel`, `raised_ts`) and returns `pred_ttc_p50_hrs`, `pred_ttc_p90_hrs`, `sla_target_hrs`, `risk_flag` (`LOW`/`MEDIUM`/`HIGH`), and `model_version`.
- **Guardrails:** Reject unknown/malformed inputs with HTTP `422`, never accept or log PII fields, enforce deterministic fallback/clear errors if a site is `UNALLOCATED`.

### 4.3 Streamlit Dashboard Integration (`src/app/dashboard.py`)
Extend the existing two-tab dashboard (`Executive Overview`, `Monthly Site Penalty Statement & P1 Emergency`) with two additive Phase 2 views—leaving all Phase 1 KPI cards and `src/modeling/measures.py` calls untouched:
- **14-Day Volume Forecast Tab:** Per-site and portfolio Altair line chart overlaying historical actuals (trailing 28–60 days) with the 14-day forecast and peak-day staffing alerts.
- **Incoming Ticket Risk Estimator Panel:** Interactive form (site, category, priority, channel, raised timestamp) returning predicted P50/P90 TTC hours, applicable contractual SLA target, and color-coded `LOW` / `MEDIUM` / `HIGH` SLA risk badge.
- **Resilient Runtime Pattern:** Configurable `CIVICPULSE_API_URL` environment variable to call FastAPI when running locally/remotely, with graceful offline fallback to pre-generated forecast Parquet/artifact files so Streamlit Cloud remains reliable.

---

## 5. Planned Repository Layout (Phase 2 Additions)

```text
src/
  ml/
    features.py            # Leakage-safe feature builders (daily site + ticket intake)
    forecast_volume.py     # Baselines + LightGBM/sklearn 14-day volume forecasting
    resolution_model.py    # TTC P50/P90 models + P1/P2/P3 risk flag logic
    backtest.py            # Rolling-origin CV & temporal evaluation harness
  api/
    app.py                 # FastAPI service (/health, /forecast/volume, /predict/resolution)
    schemas.py             # Pydantic input/output contracts
tests/
  test_warehouse_and_measures.py   # Existing Phase 1 suite (6/6 passing)
  test_ml_leakage.py               # Zero-leakage, temporal ordering, and zero-PII tests
  test_ml_models_and_api.py        # Forecast sanity, quantile ordering, FastAPI TestClient
```
