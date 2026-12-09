# civicpulse-aravali

Service request ingestion, DuckDB data warehouse modeling, SLA compliance analytics, and executive dashboarding for **Aravali Estates Facility Services (AEFS)**.

---

## Team Roles & Ownership

> **Ownership Status:** **Sidharth Shanker Dubey** is actively leading and delivering all six core engineering roles across the project lifecycle. **Kavin** and **VALLEM** are assigned secondary review and support slots pending their onboarding.

| Role | Scope & Deliverables | Primary Owner (Active Delivery) | Secondary Review / Support (Pending Onboarding) | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Loader** | Raw CSV ingestion, PII stripping (`RESIDENT`, `MOBILE`), site/category standardization, idempotent Parquet loading, and quarantine routing (`src/ingestion/pipeline.py`). | Sidharth Shanker Dubey | Kavin | Active — Delivered on `main` |
| **Checks** | Data quality invariants, quarantine reason audits, grain reconciliation, and CLI verification assertions across staging and warehouse layers (`src/validation/`, module checks). | Sidharth Shanker Dubey | VALLEM | Active — In Progress |
| **Warehouse** | DuckDB star-schema SQL models (`sql/dim_category.sql`, `sql/dim_site.sql`, `sql/dim_calendar.sql`, `sql/fact_requests.sql`, `sql/daily_site_summary.sql`) and warehouse builder (`src/modeling/build_warehouse.py`). | Sidharth Shanker Dubey | Kavin | Active — Delivered on `main` |
| **Measures** | Single-source-of-truth KPI definitions—volume, median/P90 TTC, open backlog & age, SLA compliance incl./excl. hold, and capped monthly penalty statements (`src/modeling/measures.py`). | Sidharth Shanker Dubey | VALLEM | Active — Delivered on `main` |
| **Dashboard** | Executive Streamlit dashboard with sidebar filters, KPI cards, ranked site penalty table, daily volume & backlog trends, and P1 emergency CSV exports (`src/app/dashboard.py`). | Sidharth Shanker Dubey | Kavin | Active — Delivered on `main` |
| **Report** | Client-facing KPI definitions, business rules, edge-case documentation, and SQL-reproducible review figures for AEFS (`docs/measure_definitions.md`). | Sidharth Shanker Dubey | VALLEM | Active — Delivered on `main` |
