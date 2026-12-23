import os
import sys
import glob
import time
from datetime import datetime
import duckdb
import pandas as pd

RAW_DIR = "data/raw"
PROCESSED_DIR = "data/processed"
DB_PATH = os.path.join(PROCESSED_DIR, "civicpulse.duckdb")

REQUESTS_PARQUET = os.path.join(PROCESSED_DIR, "requests_clean.parquet")
QUARANTINE_PARQUET = os.path.join(PROCESSED_DIR, "requests_quarantine.parquet")
RUN_LOGS_PARQUET = os.path.join(PROCESSED_DIR, "run_logs.parquet")
TARGETS_PARQUET = os.path.join(PROCESSED_DIR, "dim_targets.parquet")

os.makedirs(PROCESSED_DIR, exist_ok=True)

# 1. Site Normalization Map (BRD Rule 5 & Section 8)
SITE_MAP = {
    "ARAVALI HEIGHTS": "ARAVALI HEIGHTS",
    "ARAVALI HTS S-57": "ARAVALI HEIGHTS",
    "CEDAR CREST": "CEDAR CREST",
    "EMERALD ENCLAVE": "EMERALD ENCLAVE",
    "GREEN MEADOWS": "GREEN MEADOWS",
    "GROVE": "THE GROVE",
    "THE GROVE": "THE GROVE",
    "LAKE VISTA": "LAKE VISTA",
    "MANESAR HILLS": "MANESAR HILLS",
    "MAPLE RESIDENCY": "MAPLE RESIDENCY",
    "ORCHID GARDENS": "ORCHID GARDENS",
    "PALM COURT": "PALM COURT",
    "PALM COURT S-65": "PALM COURT",
    "RIDGE VIEW": "RIDGE VIEW",
    "SILVER OAKS": "SILVER OAKS",
    "SUNCITY ARCADE": "SUNCITY ARCADE",
    "TULIP TERRACE": "TULIP TERRACE",
}

# 2. Category Standardization & Priority Mapping (BRD R16)
CATEGORY_CLEAN_MAP = {
    "LIFT STUCK": ("LIFT STUCK", "P1"),
    "LIFT NOT WORKING": ("LIFT NOT WORKING", "P1"),
    "POWER FAILURE": ("POWER FAILURE", "P1"),
    "ELECTRICAL - NO POWER IN FLAT": ("NO POWER IN FLAT", "P1"),
    "PLUMBING - LEAKAGE": ("PLUMBING LEAKAGE", "P2"),
    "MCB TRIPPING": ("MCB TRIPPING", "P2"),
    "SEEPAGE": ("SEEPAGE", "P2"),
    "INTERCOM": ("INTERCOM", "P2"),
    "LIFT": ("LIFT", "P2"),
    "PLUMBING": ("PLUMBING", "P3"),
    "TAP LEAK": ("TAP LEAK", "P3"),
    "ELECTRICAL": ("ELECTRICAL", "P3"),
    "CARPENTRY": ("CARPENTRY", "P3"),
    "PAINTING": ("PAINTING", "P3"),
    "PEST CONTROL": ("PEST CONTROL", "P3"),
}

OUT_OF_SCOPE_CATEGORIES = {"AMENITY BOOKING", "VISITOR PASS"}


def parse_mixed_dates(series: pd.Series) -> pd.Series:
    """Parses the 3 date formats found in AEFS exports safely."""
    s = series.astype(str).str.strip()
    s = s.replace({"nan": None, "None": None, "": None, "NaT": None})
    # Parse ISO-8601 strings separately so dayfirst=True never swaps YYYY-MM-DD month/day in pandas 3.x
    iso_mask = s.fillna("").str.match(r"^\d{4}-\d{2}-\d{2}")
    iso_parsed = pd.to_datetime(s.where(iso_mask), format="ISO8601", errors="coerce")
    other_parsed = pd.to_datetime(s.where(~iso_mask), format="mixed", dayfirst=True, errors="coerce")
    return iso_parsed.fillna(other_parsed)


def load_targets():
    """Loads contract targets into Parquet."""
    targets_csv = os.path.join(RAW_DIR, "AEFS_requests_targets.csv")
    df = pd.read_csv(targets_csv)
    df["SITE"] = df["SITE"].astype(str).str.strip().str.upper()
    df.to_parquet(TARGETS_PARQUET, index=False)
    return set(df["SITE"].unique())


def ingest_month_file(file_path: str, valid_sites: set):
    """Ingests a single monthly CSV file idempotently with full quarantine & run logging."""
    start_time = time.time()
    file_name = os.path.basename(file_path)

    # Read raw CSV and IMMEDIATELY drop PII columns (Annexure A.3)
    raw_df = pd.read_csv(file_path)
    rows_read = len(raw_df)
    df = raw_df.drop(columns=["RESIDENT", "MOBILE"], errors="ignore").copy()
    df["source_file"] = file_name

    # Load existing clean & quarantine data (excluding current file for idempotent reload)
    if os.path.exists(REQUESTS_PARQUET):
        existing_clean = pd.read_parquet(REQUESTS_PARQUET)
        existing_clean = existing_clean[existing_clean["source_file"] != file_name]
    else:
        existing_clean = pd.DataFrame()

    if os.path.exists(QUARANTINE_PARQUET):
        existing_quarantine = pd.read_parquet(QUARANTINE_PARQUET)
        existing_quarantine = existing_quarantine[existing_quarantine["source_file"] != file_name]
    else:
        existing_quarantine = pd.DataFrame()

    seen_req_nos = set(existing_clean["REQ_NO"].dropna()) if not existing_clean.empty else set()

    # Standardize text fields
    df["REQ_NO"] = df["REQ_NO"].astype(str).str.strip().str.upper()
    df["cat_upper"] = df["CATEGORY"].fillna("").astype(str).str.strip().str.upper()
    df["site_upper"] = df["SITE"].fillna("").astype(str).str.strip().str.upper()
    df["STATUS_CLEAN"] = df["STATUS"].fillna("UNKNOWN").astype(str).str.strip().str.upper()
    df["SOURCE_CLEAN"] = df["SOURCE"].fillna("UNKNOWN").astype(str).str.strip().str.upper()
    df["FLAT_CLEAN"] = df["FLAT"].fillna("UNKNOWN").astype(str).str.strip().str.upper()

    # Parse timestamps
    df["raised_ts"] = parse_mixed_dates(df["RAISED_ON"])
    df["completed_ts"] = parse_mixed_dates(df["COMPLETED_ON"])

    # Assign quarantine reason codes (R4, R5, Business Rules)
    reasons = []
    clean_sites = []
    clean_categories = []
    mapped_priorities = []

    for idx, row in df.iterrows():
        req_no = row["REQ_NO"]
        cat = row["cat_upper"]
        site = row["site_upper"]
        r_ts = row["raised_ts"]
        c_ts = row["completed_ts"]

        # Check 1: TEST rows (Rule 6)
        if cat == "TEST":
            reasons.append("TEST_ROW")
            clean_sites.append(None)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        # Check 2: Out of scope (Rule 4)
        if cat in OUT_OF_SCOPE_CATEGORIES:
            reasons.append("OUT_OF_SCOPE_CATEGORY")
            clean_sites.append(None)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        # Check 3: Known Category (R4 & R16)
        if cat not in CATEGORY_CLEAN_MAP:
            reasons.append("UNKNOWN_CATEGORY")
            clean_sites.append(None)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        # Check 4: Site normalization & validation (Rule 5 & R4)
        if site == "" or site == "NAN":
            norm_site = "UNALLOCATED"
        elif site in SITE_MAP:
            norm_site = SITE_MAP[site]
        else:
            reasons.append("UNKNOWN_SITE")
            clean_sites.append(None)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        # Check 5: Timestamp validity (R4)
        if pd.isna(r_ts):
            reasons.append("INVALID_RAISED_DATE")
            clean_sites.append(norm_site)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        if pd.notna(c_ts) and c_ts < r_ts:
            reasons.append("COMPLETED_BEFORE_RAISED")
            clean_sites.append(norm_site)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        # Check 6: Duplicate REQ_NO across channels or reloads (Rule 7 & R2)
        if req_no in seen_req_nos:
            reasons.append("DUPLICATE_REQ_NO")
            clean_sites.append(norm_site)
            clean_categories.append(None)
            mapped_priorities.append(None)
            continue

        # Valid row!
        seen_req_nos.add(req_no)
        std_cat, std_prio = CATEGORY_CLEAN_MAP[cat]
        reasons.append(None)
        clean_sites.append(norm_site)
        clean_categories.append(std_cat)
        mapped_priorities.append(std_prio)

    df["quarantine_reason"] = reasons
    df["SITE_CLEAN"] = clean_sites
    df["CATEGORY_CLEAN"] = clean_categories
    df["PRIORITY_MAPPED"] = mapped_priorities

    # Split into Clean vs Quarantine
    valid_mask = df["quarantine_reason"].isna()
    new_clean = df[valid_mask][[
        "REQ_NO", "raised_ts", "completed_ts", "CATEGORY_CLEAN", "PRIORITY_MAPPED",
        "SITE_CLEAN", "STATUS_CLEAN", "SOURCE_CLEAN", "FLAT_CLEAN", "PRIORITY", "source_file"
    ]].copy()
    new_clean["request_month"] = new_clean["raised_ts"].dt.to_period("M").astype(str)

    new_quarantine = df[~valid_mask][[
        "REQ_NO", "RAISED_ON", "COMPLETED_ON", "CATEGORY", "SITE",
        "STATUS", "SOURCE", "FLAT", "quarantine_reason", "source_file"
    ]].copy()

    rows_loaded = len(new_clean)
    rows_set_aside = len(new_quarantine)
    assert rows_read == rows_loaded + rows_set_aside, f"Row count mismatch in {file_name}!"

    # Save updated Parquet tables
    final_clean = pd.concat([existing_clean, new_clean], ignore_index=True)
    final_quarantine = pd.concat([existing_quarantine, new_quarantine], ignore_index=True)

    final_clean.to_parquet(REQUESTS_PARQUET, index=False)
    final_quarantine.to_parquet(QUARANTINE_PARQUET, index=False)

    # Record Run Log (R3)
    elapsed = round(time.time() - start_time, 3)
    log_entry = pd.DataFrame([{
        "run_timestamp": datetime.now().isoformat(timespec="seconds"),
        "file_name": file_name,
        "rows_read": rows_read,
        "rows_loaded": rows_loaded,
        "rows_set_aside": rows_set_aside,
        "time_taken_sec": elapsed
    }])

    if os.path.exists(RUN_LOGS_PARQUET):
        existing_logs = pd.read_parquet(RUN_LOGS_PARQUET)
        final_logs = pd.concat([existing_logs, log_entry], ignore_index=True)
    else:
        final_logs = log_entry

    final_logs.to_parquet(RUN_LOGS_PARQUET, index=False)
    print(f"[OK] {file_name}: read={rows_read} | loaded={rows_loaded} | set_aside={rows_set_aside} | time={elapsed}s")


def rebuild_duckdb():
    """Creates DuckDB warehouse views over Parquet files."""
    con = duckdb.connect(DB_PATH)
    req_p = REQUESTS_PARQUET.replace("\\", "/")
    quar_p = QUARANTINE_PARQUET.replace("\\", "/")
    logs_p = RUN_LOGS_PARQUET.replace("\\", "/")
    targ_p = TARGETS_PARQUET.replace("\\", "/")

    con.execute(f"CREATE OR REPLACE VIEW fact_requests AS SELECT * FROM read_parquet('{req_p}');")
    con.execute(f"CREATE OR REPLACE VIEW quarantine_requests AS SELECT * FROM read_parquet('{quar_p}');")
    con.execute(f"CREATE OR REPLACE VIEW etl_run_logs AS SELECT * FROM read_parquet('{logs_p}');")
    con.execute(f"CREATE OR REPLACE VIEW dim_targets AS SELECT * FROM read_parquet('{targ_p}');")

    summary = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM fact_requests) AS total_clean_requests,
            (SELECT COUNT(*) FROM quarantine_requests) AS total_quarantined,
            (SELECT COUNT(*) FROM fact_requests) + (SELECT COUNT(*) FROM quarantine_requests) AS total_accounted
    """).df()
    print("\n--- DuckDB Warehouse Summary ---")
    print(summary.to_string(index=False))

    q_breakdown = con.execute("""
        SELECT quarantine_reason, COUNT(*) AS row_count
        FROM quarantine_requests
        GROUP BY quarantine_reason
        ORDER BY row_count DESC
    """).df()
    print("\n--- Quarantine Reason Breakdown ---")
    print(q_breakdown.to_string(index=False))
    con.close()


if __name__ == "__main__":
    valid_sites = load_targets()

    # Supports loading a single file via CLI arg (R1) OR all files in data/raw
    if len(sys.argv) > 1:
        target_files = [sys.argv[1]]
    else:
        target_files = sorted(glob.glob(os.path.join(RAW_DIR, "AEFS_requests_20*.csv")))

    for fp in target_files:
        ingest_month_file(fp, valid_sites)

    rebuild_duckdb()
