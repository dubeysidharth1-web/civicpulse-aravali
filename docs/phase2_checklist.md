# CivicPulse Phase 2 — Release 2.0 Checklist & Ownership

**Repository:** `dubeysidharth1-web/civicpulse-aravali`  
**Phase:** Phase 2 — Forecasting & Resolution-Time Models (Release 2.0)  
**Baseline Verified:** `2026-12-28` (see [docs/clean_clone_check.md](clean_clone_check.md))  
**Technical Design:** [docs/design_phase2.md](design_phase2.md)

---

## 1. Release 2.0 Scope Checklist

### Week 1 — Foundation, Verification & Design
- [x] Verify Phase 1 clean rebuild (`src/ingestion/pipeline.py`, `src/modeling/build_warehouse.py`, `pytest tests/test_warehouse_and_measures.py` — `6/6` passing)
- [x] Document exact commands, verified figures, and environment status ([docs/clean_clone_check.md](clean_clone_check.md))
- [x] Publish Phase 2 checklist and ownership matrix ([docs/phase2_checklist.md](phase2_checklist.md))
- [x] Publish Phase 2 technical design update ([docs/design_phase2.md](design_phase2.md))
- [ ] Add & pin `lightgbm` and `mlflow` in `requirements.txt` and install in `.venv`
- [ ] Harden `src/ingestion/pipeline.py` `rebuild_duckdb()` to drop an existing `fact_requests` table before recreating views (optional cleanup tracked from clean-clone check)

### Data & Feature Engineering (`src/ml/features.py`)
- [ ] Build daily site-level forecasting feature table from `daily_site_summary` and `dim_calendar` (lags, rolling stats, calendar/seasonality features, contract metadata)
- [ ] Build ticket-level TTC feature table from `fact_requests` strictly using intake-time features only (`raised_ts`, `site_name`, `category_name`, `mapped_priority`, `source_channel`, `sla_target_hrs`, `hours_basis`, trailing historical aggregates computed prior to `raised_ts`)
- [ ] Exclude `UNALLOCATED` site rows from contracted SLA risk flags (retain or flag explicitly in volume scope decision)
- [ ] Verify zero PII (`RESIDENT`, `MOBILE`) enters any ML feature matrix or serialized artifact

### 14-Day Volume Forecast per Site (`src/ml/forecast_volume.py`)
- [ ] Implement naive/seasonal-naive baselines (7-day lag and 4-week same-weekday average)
- [ ] Train ML models (`scikit-learn` `HistGradientBoostingRegressor` / Ridge baseline and `LightGBM` regressor) for 14-day daily request volume per site
- [ ] Generate 14-day forward forecasts for all 14 contracted sites (and aggregate total)
- [ ] Evaluate against baselines using MAE, RMSE, guarded MAPE (with WAPE/sMAPE reported for zero-volume days)

### Resolution-Time Prediction Model (`src/ml/resolution_model.py`)
- [ ] Filter training targets to completed tickets (`is_completed = TRUE`) and document right-censoring impact of open/`ON HOLD` tickets (`3,014` open)
- [ ] Train median/quantile TTC regressors (`scikit-learn` / `LightGBM` on `log1p(resolution_hrs)` or quantile objectives `α=0.50`, `α=0.90`)
- [ ] Derive P1/P2/P3 SLA breach risk flags (`Low` / `Medium` / `High`) by comparing predicted TTC / P90 bound against `sla_target_hrs`
- [ ] Evaluate overall and per-priority (`P1`, `P2`, `P3`) MAE, RMSE, P90 absolute error, and quantile coverage

### Backtest Harness (`src/ml/backtest.py`)
- [ ] Implement expanding-window / rolling-origin time-series cross-validation for 14-day horizon volume forecasts (no random shuffling)
- [ ] Implement temporal train/validation/test split for TTC model (chronological cutoff on `raised_ts`)
- [ ] Persist per-fold, per-site, and per-priority error summaries for MLflow logging and markdown reporting

### Leakage Tests & Automated ML QA (`tests/test_ml_*.py`)
- [ ] Add automated leakage tests asserting forbidden post-intake columns (`completed_ts`, `completed_date`, `resolution_hrs`, `is_completed`, `is_sla_breached`, `status`, future `summary_date` rows) never enter feature matrices
- [ ] Add time-ordering tests verifying every training timestamp precedes every validation/test cutoff and rolling features use shifted windows (`shift(1)`+)
- [ ] Add regression/sanity tests verifying non-negative forecasts, finite predictions, P90 >= P50 ordering, and zero PII leakage in model inputs
- [ ] Keep all Phase 1 tests (`tests/test_warehouse_and_measures.py` — `6/6`) passing

### MLflow Experiment Tracking
- [ ] Configure local file-based MLflow tracking URI (`mlruns/`, gitignored) with structured experiments (`civicpulse-volume-forecast`, `civicpulse-resolution-ttc`)
- [ ] Log parameters, data window hashes/cutoffs, CV metrics, per-priority/per-site metrics, feature importance plots, and model artifacts
- [ ] Tag winning candidate models and record reproducibility metadata (package versions, random seed, git commit SHA)

### FastAPI Inference Service (`src/api/` or `src/service/`)
- [ ] Implement `GET /health` endpoint reporting service status and loaded model versions
- [ ] Implement `POST /forecast/volume` endpoint returning 14-day daily volume forecasts per site
- [ ] Implement `POST /predict/resolution` endpoint returning predicted TTC hours, P90 upper bound, and P1/P2/P3 SLA risk flag for incoming tickets
- [ ] Add Pydantic request/response schemas and input validation tests via `TestClient`

### Streamlit Integration & Deployment
- [ ] Add Phase 2 forecast and SLA risk-scoring tabs/panels to `src/app/dashboard.py` without breaking Phase 1 KPI views
- [ ] Surface 14-day forecasted volume overlay vs. recent actuals and ticket-level P1/P2/P3 risk flags (with FastAPI or local artifact fallback)
- [ ] Document deployment configuration (Streamlit Cloud + FastAPI hosting option, Docker/env variables, `.gitignore` rules for `mlruns/` and large artifacts)
- [ ] Complete end-to-end smoke test and Release 2.0 sign-off

---

## 2. Ownership Matrix

> **Ownership Status:** Consistent with Phase 1 ([README.md](../README.md)), **Sidharth Shanker Dubey** is the primary active owner across all Phase 2 engineering areas. Secondary review slots are noted for team onboarding and peer review (matching the Phase 1 reviewer roster: **Kavin** and **VALLEM**).

| Area | Primary Scope / Target Path | Primary Owner | Team Review Notes | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Features** | Intake-safe ticket features, daily site lag/rolling features, PII checks (`src/ml/features.py`) | Sidharth Shanker Dubey | Review lag shift logic & zero-leakage feature list with **Kavin** / **VALLEM** before modeling freeze | Pending |
| **Forecasting** | 14-day daily volume forecast per site, naive baselines, LightGBM / scikit-learn models (`src/ml/forecast_volume.py`) | Sidharth Shanker Dubey | Review monsoon spike handling (`2026-07`–`2026-08`) and zero-count metric handling (WAPE/sMAPE vs. MAPE) with **Kavin** | Pending |
| **Backtest** | Rolling-origin time-series CV, temporal splits, leakage tests (`src/ml/backtest.py`, `tests/test_ml_*.py`) | Sidharth Shanker Dubey | Peer-review fold boundaries, horizon alignment, and leakage assertions with **VALLEM** | Pending |
| **Resolution Model** | TTC hours prediction, P50/P90 quantile bounds, P1/P2/P3 breach risk flags (`src/ml/resolution_model.py`) | Sidharth Shanker Dubey | Validate right-censoring assumption (`ON HOLD` / open tickets) and `NO POWER IN FLAT` P1 error profile with **VALLEM** | Pending |
| **Service** | MLflow tracking integration, FastAPI endpoints, Pydantic schemas, API tests (`src/api/` or `src/service/`) | Sidharth Shanker Dubey | Review endpoint contracts, error handling, and response latency with **Kavin** | Pending |
| **Deployment** | Streamlit dashboard integration, cloud config, smoke testing, Release 2.0 docs (`src/app/dashboard.py`, `docs/`) | Sidharth Shanker Dubey | Verify Streamlit Cloud cold start, fallback behavior, and Release 2.0 sign-off checklist with **Kavin** & **VALLEM** | Pending |

---

## 3. Open Decisions for Team Review

1. **Unallocated Site Handling:** Confirm whether the 14-day forecast covers strictly the **14 contracted sites** (`is_contracted = TRUE`, `5,110` site-days) or adds a 15th `UNALLOCATED` series (`1,008` requests). Recommended default: **14 contracted sites** (with `UNALLOCATED` tracked separately in Phase 1 KPIs).
2. **`ON HOLD` / Open Ticket Censoring:** Decide whether the v2.0 TTC model explicitly notes right-censoring on completed-only training (`22,408` rows) or adds a separate survival/censored-risk sensitivity check in Week 3.
3. **API Deployment Mode on Streamlit Cloud:** Decide whether production dashboard calls a hosted FastAPI service (e.g., Render/Railway/Cloud Run) or loads versioned model artifacts directly when the external API URL is unset.
