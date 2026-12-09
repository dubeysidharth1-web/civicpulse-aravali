# CivicPulse Aravali — 12-Month Service Delivery & SLA Executive Report

**To:** Col. Arvind Rathee (Retd.), Head of Contracts, Aravali Estates Facility Services Private Limited (AEFS)  
**From:** CivicPulse Analytics & Operations Engineering  
**Date:** December 9, 2026  
**Review Period:** November 2025 – October 2026 (`2025-11` to `2026-10`)  
**Data Source:** `data/processed/civicpulse.duckdb` queried via `src/modeling/measures.py`

---

## 1. Executive Summary

Over the 12-month review window ahead of the March contract renewals, AEFS processed **25,422 validated maintenance requests** across 14 contracted estates (plus `1,008` unallocated tickets). While overall completion reached **88.14%** (`22,408` completed; median time-to-complete **9.02 hrs**, P90 **72.27 hrs**), contractual SLA adherence and emergency dispatch delays generated **₹4,136,200** in gross SLA penalties—resulting in **₹3,955,400** net payable exposure after **₹180,800** in monthly contract cap relief.

| Headline KPI (12 Months) | Verified Value | Operational Context |
| :--- | ---: | :--- |
| **Total Validated Requests Raised** | **25,422** | `24,414` at contracted sites; `1,008` `UNALLOCATED` |
| **Completed Requests** | **22,408** (`88.14%`) | Median TTC: `9.02 hrs` · P90 TTC: `72.27 hrs` |
| **Open Backlog (as of `2026-10-31`)** | **3,014** | `1,064` `OPEN` · `753` `ASSIGNED` · `1,197` `ON HOLD` |
| **SLA Compliance (Incl. Hold)** | **67.84%** | `16,563` within SLA / `24,414` contracted requests |
| **SLA Compliance (Excl. Hold)** | **71.21%** | `16,563` within SLA / `23,259` non-hold requests (**+3.37 pp**) |
| **Total SLA Breaches** | **4,950** | `822` P1 (`₹3,052,500`) · `2,456` P2 (`₹928,050`) · `1,672` P3 (`₹155,650`) |
| **12-Month Gross Penalty Exposure** | **₹4,136,200** | `73.80%` driven by P1 Emergency breaches |
| **Monthly Cap Savings Applied** | **₹180,800** | Triggered across `12` site-months (out of `168`) |
| **12-Month Net Payable Penalty** | **₹3,955,400** | Capped monthly exposure across all 14 contracted sites |

### Key Boardroom Takeaways
1. **P1 Emergencies Drive 73.80% of Financial Exposure:** Although P1 tickets represent only **7.64%** of validated volume (`1,941` requests), `822` P1 breaches accounted for **₹3,052,500** of the ₹4,136,200 gross penalty—over half of which (`₹1,635,500`) came from a single category: **`NO POWER IN FLAT`**.
2. **Penalty Concentration & Monsoon Surge:** Five sites generated **53.46%** (`₹2,114,500`) of total net payable penalties, and July–August 2026 monsoon volume (`3,196` and `3,186` requests vs. ~1,800 baseline) triggered **8 of the 12** monthly penalty caps.
3. **Hidden Backlog & `ON HOLD` Drag:** `1,197` requests remain `ON HOLD` (`1,155` at contracted sites) with no recorded hold duration timestamps, depressing headline SLA compliance by **3.37 percentage points** (`67.84%` vs. `71.21%`).

---

## 2. Contract Renewal Risk — Top Penalty & Breach Sites

The table below ranks all 14 contracted sites by 12-month net payable penalty exposure (alongside `UNALLOCATED` volume for completeness).

> **Note on March Renewal Mapping:** `AEFS_requests_targets.csv` and `civicpulse.duckdb` do not store individual site contract expiry dates. Accordingly, all 14 contracted sites are ranked below so the two March renewal sites can be directly cross-referenced against their risk tier. If the two March renewals fall within the **High-Risk Tier (Ranks 1–6)**, immediate SLA remediation clauses or revised penalty/cap terms are recommended prior to signing.

| Rank | Site / Area | Basis | Raised | SLA % (Incl. / Excl. Hold) | Med / P90 TTC (hrs) | Total Breaches (P1 / P2 / P3) | Gross Penalty | Monthly Cap | Net Payable | Cap Savings (Capped Mos) |
| :---: | :--- | :---: | ---: | :---: | :---: | :---: | ---: | ---: | ---: | ---: |
| 1 | **MANESAR HILLS** | CLOCK | 1,773 | 53.19% / 56.06% | 17.45 / 131.47 | **601** (78 / 234 / 289) | ₹535,900 | ₹60,000 | **₹525,300** | ₹10,600 (2/12) |
| 2 | **LAKE VISTA** | CLOCK | 1,668 | 58.69% / 61.42% | 12.17 / 97.56 | **512** (72 / 233 / 207) | ₹497,200 | ₹45,000 | **₹457,100** | ₹40,100 (2/12) |
| 3 | **EMERALD ENCLAVE** | CLOCK | 1,775 | 64.96% / 68.39% | 7.84 / 66.35 | **427** (65 / 209 / 153) | ₹444,800 | ₹90,000 | **₹444,800** | ₹0 (0/12) |
| 4 | **ARAVALI HEIGHTS** | CLOCK | 1,743 | 67.47% / 71.01% | 7.33 / 54.25 | **350** (54 / 176 / 120) | ₹370,000 | ₹60,000 | **₹370,000** | ₹0 (0/12) |
| 5 | **ORCHID GARDENS** | CLOCK | 1,772 | 64.05% / 67.32% | 7.63 / 62.13 | **410** (63 / 213 / 134) | ₹434,900 | ₹30,000 | **₹317,300** | **₹117,600 (6/12)** |
| 6 | **TULIP TERRACE** | CLOCK | 1,708 | 61.07% / 64.42% | 15.71 / 119.95 | **469** (75 / 238 / 156) | ₹312,000 | ₹45,000 | **₹308,500** | ₹3,500 (1/12) |
| 7 | **SILVER OAKS** | WORKING | 1,728 | 65.86% / 68.47% | 11.48 / 94.25 | **411** (76 / 188 / 147) | ₹299,100 | ₹60,000 | **₹299,100** | ₹0 (0/12) |
| 8 | **PALM COURT** | WORKING | 1,756 | 70.10% / 73.36% | 7.27 / 54.06 | **318** (65 / 182 / 71) | ₹256,700 | ₹45,000 | **₹256,700** | ₹0 (0/12) |
| 9 | **CEDAR CREST** | CLOCK | 1,806 | 69.82% / 73.36% | 7.72 / 57.30 | **329** (67 / 188 / 74) | ₹264,800 | ₹30,000 | **₹255,800** | ₹9,000 (1/12) |
| 10 | **SUNCITY ARCADE** | CLOCK | 1,742 | 70.32% / 73.97% | 7.07 / 59.55 | **302** (52 / 160 / 90) | ₹213,000 | ₹90,000 | **₹213,000** | ₹0 (0/12) |
| 11 | **MAPLE RESIDENCY** | WORKING | 1,772 | 76.52% / 80.24% | 7.83 / 54.77 | **209** (45 / 109 / 55) | ₹142,500 | ₹60,000 | **₹142,500** | ₹0 (0/12) |
| 12 | **THE GROVE** | CLOCK | 1,737 | 75.94% / 79.79% | 8.01 / 59.72 | **209** (40 / 110 / 59) | ₹130,450 | ₹90,000 | **₹130,450** | ₹0 (0/12) |
| 13 | **RIDGE VIEW** | CLOCK | 1,701 | 75.60% / 78.75% | 7.97 / 64.54 | **222** (35 / 133 / 54) | ₹123,450 | ₹45,000 | **₹123,450** | ₹0 (0/12) |
| 14 | **GREEN MEADOWS** | WORKING | 1,733 | 76.05% / 80.12% | 7.17 / 61.24 | **181** (35 / 83 / 63) | ₹111,400 | ₹30,000 | **₹111,400** | ₹0 (0/12) |
| — | *UNALLOCATED* | *N/A* | 1,008 | *Excluded* | 8.73 / 64.58 | *N/A* | *N/A* | *N/A* | *N/A* | *N/A* |

### Monthly Penalty Cap Analysis (12 Capped Site-Months)
Monthly caps saved AEFS **₹180,800** across 5 distinct sites over the year—dominated by **ORCHID GARDENS**, which breached its ₹30,000 monthly ceiling in **6 out of 12 months** (`₹117,600` saved, or `65.04%` of all cap savings):

| Site | Capped Months | Gross Penalty in Capped Months | Monthly Cap | Cap Savings |
| :--- | :--- | ---: | ---: | ---: |
| **ORCHID GARDENS** | `2026-02`, `2026-03`, `2026-04`, `2026-05`, `2026-07`, `2026-08` (6 mos) | ₹297,600 | ₹30,000 / mo | **₹117,600** |
| **LAKE VISTA** | `2026-07`, `2026-08` (2 mos) | ₹130,100 | ₹45,000 / mo | **₹40,100** |
| **MANESAR HILLS** | `2026-07`, `2026-08` (2 mos) | ₹130,600 | ₹60,000 / mo | **₹10,600** |
| **CEDAR CREST** | `2026-07` (1 mo) | ₹39,000 | ₹30,000 / mo | **₹9,000** |
| **TULIP TERRACE** | `2026-07` (1 mo) | ₹48,500 | ₹45,000 / mo | **₹3,500** |

*Note on `WORKING`-Basis Sites:* Under current clock-hour SLA measurement, `SILVER OAKS` (`₹299,100`), `PALM COURT` (`₹256,700`), `MAPLE RESIDENCY` (`₹142,500`), and `GREEN MEADOWS` (`₹111,400`) carry a combined `₹809,700` net penalty. Formalizing contractual working-shift schedules in the SLA engine prior to renewal could materially lower assessed breaches at those four sites.

---

## 3. Operational Bottlenecks (`ON HOLD` Backlog & P1 Emergencies)

### 3.1 Open Backlog & `ON HOLD` Impact (`3,014` Open Requests)
As of the latest dataset snapshot (`2026-10-31 22:34:00`), **3,014 requests** (`11.86%` of raised volume) remain uncompleted with a median backlog age of **3,972.03 hours** (~165 days) and P90 age of **7,742.05 hours** (~323 days):

- **Backlog Composition:** `1,197` `ON HOLD` (`39.71%`), `1,064` `OPEN` (`35.30%`), and `753` `ASSIGNED` (`24.98%`).
- **Priority Exposure in Backlog:** `223` P1 (`102` on hold; median age `3,563.47 hrs`), `735` P2 (`276` on hold; median age `4,132.52 hrs`), and `2,056` P3 (`819` on hold; median age `3,965.26 hrs`).
- **SLA Shift from Hold Treatment:** Because AEFS exports do not capture hold start/end timestamps, all `1,155` contracted `ON HOLD` tickets count as unresolved in the strict denominator (**67.84%** SLA compliance), whereas excluding `ON HOLD` tickets lifts compliance by **+3.37 percentage points** to **71.21%** (`76.99%` among completed contracted requests).
- **Highest `ON HOLD` Sites:** `MANESAR HILLS` (`91`), `EMERALD ENCLAVE` (`89`), `TULIP TERRACE` (`89`), `GREEN MEADOWS` (`88`), `CEDAR CREST` (`87`), and `ARAVALI HEIGHTS` (`87`).

### 3.2 P1 Emergency Breach Hotspots (`1,941` Raised · `44.37%` SLA Incl. Hold)
Across all 14 contracted sites, P1 emergencies achieved only **44.37%** SLA compliance incl. hold (**46.83%** excl. hold; **50.15%** among completed requests), with **822 breaches** costing **₹3,052,500**:

| P1 Category | Raised | Completed | Open (`ON HOLD`) | Med / P90 TTC (hrs) | SLA % (Incl. / Excl. Hold) | Breaches | P1 Penalty Incurred |
| :--- | ---: | ---: | ---: | :---: | :---: | ---: | ---: |
| **NO POWER IN FLAT** | 697 | 614 | 83 (46) | **5.98 / 25.35** | **20.51% / 21.97%** | **454** | **₹1,635,500** |
| **POWER FAILURE** | 934 | 834 | 100 (38) | 1.43 / 6.80 | 58.39% / 60.91% | 275 | ₹1,058,000 |
| **LIFT NOT WORKING** | 169 | 147 | 22 (10) | 1.42 / 6.66 | 52.80% / 55.56% | 56 | ₹219,500 |
| **LIFT STUCK** | 141 | 123 | 18 (8) | 1.18 / 6.36 | 60.29% / 64.06% | 37 | ₹139,500 |

- **Critical Bottleneck — `NO POWER IN FLAT`:** While field teams resolve `LIFT STUCK` (`1.18 hrs` median) and `POWER FAILURE` (`1.43 hrs` median) within the 2–4 hour P1 window for most tickets, `NO POWER IN FLAT` takes **5.98 hrs median** (P90 **25.35 hrs**), causing **55.23%** of all P1 breaches (`454 / 822`) and **₹1,635,500** in penalties—strongly indicating that flat-level power outages are being triaged with routine electrical queues rather than emergency P1 dispatch.
- **Top P1 Penalty Sites:** `MANESAR HILLS` (`₹390,000`, `78` breaches), `LAKE VISTA` (`₹360,000`, `72` breaches), `EMERALD ENCLAVE` (`₹325,000`, `65` breaches), `ORCHID GARDENS` (`₹315,000`, `63` breaches), and `ARAVALI HEIGHTS` (`₹270,000`, `54` breaches).

---

## 4. Data Quality & Governance Findings

Automated ingestion gates in `src/ingestion/pipeline.py` protected SLA calculations from **6,300 non-conforming source records** (`19.86%` of `31,722` accounted rows) and enforced strict PII stripping (`RESIDENT` and `MOBILE` dropped on read):

| Governance Finding | Row Count | Share / Impact & Operational Cause |
| :--- | ---: | :--- |
| **`OUT_OF_SCOPE_CATEGORY`** | 5,105 | Non-maintenance requests (`AMENITY BOOKING`, `VISITOR PASS`) mixed into facility SLA exports. |
| **`DUPLICATE_REQ_NO`** | 815 | Repeated ticket IDs across intake channels (`APP`, `HELPDESK`, `SITE OFFICE`) or overlapping exports. |
| **`COMPLETED_BEFORE_RAISED`** | 251 | Chronologically invalid completion timestamps earlier than `RAISED_ON`. |
| **`TEST_ROW`** | 129 | QA/test tickets (`CATEGORY = 'TEST'`) logged inside live operational files. |
| **`UNALLOCATED` Site Records** | 1,008 | Valid maintenance requests (`77` P1, `252` P2, `679` P3; `113` open) with blank `SITE` values, excluded from contracted SLA & penalty billing. |

---

## 5. Actionable Recommendations for Q1–Q2 (Pre-March Renewals)

1. **Re-route `NO POWER IN FLAT` to Dedicated P1 Emergency Dispatch (Target Saving: ₹800,000–₹1,200,000/yr):**  
   Configure automatic P1 SMS/app escalation for `ELECTRICAL - NO POWER IN FLAT` in the AEFS helpdesk to bring median TTC down from `5.98 hrs` toward the `1.43 hrs` achieved on `POWER FAILURE`. Raising `NO POWER IN FLAT` SLA compliance from `20.5%` to `60%` eliminates ~275 P1 breaches (`~₹1.0M` annualized exposure).
2. **Deploy Turnaround Plans at `MANESAR HILLS` and `LAKE VISTA` (Target Saving: ₹350,000–₹450,000/yr):**  
   Prioritize technician staffing, shift handovers, and P1/P2 triage audits at `MANESAR HILLS` (`₹525,300` net; `17.45 hrs` median TTC) and `LAKE VISTA` (`₹457,100` net; `12.17 hrs` median TTC)—together responsible for **24.84%** of total net payable penalties.
3. **Renegotiate `ORCHID GARDENS` Cap / SLA Tier & Codify `WORKING` Shift Calendars:**  
   `ORCHID GARDENS` hit its `₹30,000` cap in 6 of 12 months (`₹117,600` excess waived). Ahead of renewals, pair operational root-cause fixes at `ORCHID GARDENS` with explicit contract alignment on `WORKING`-hours calendars (`SILVER OAKS`, `PALM COURT`, `MAPLE RESIDENCY`, `GREEN MEADOWS` — `₹809,700` combined exposure under clock hours).
4. **Institute `ON HOLD` Timestamp Logging & Backlog Sweep (`3,014` Open Tickets):**  
   Mandate structured `HOLD_REASON`, `HOLD_START_TS`, and `HOLD_END_TS` fields in AEFS exports so client-caused delays (material/resident access holds) can be contractually paused rather than disputed, and execute a Q1 closure sweep across the `1,197` `ON HOLD` and `223` open P1 tickets.
5. **Pre-Stage Monsoon Surge Capacity Before July–August:**  
   Volume jumped **73%** in July–August 2026 (`6,382` requests across 2 months, generating `₹927,350` net penalties and `8` of `12` caps). Pre-contracting temporary electrical and plumbing standby teams for June–September directly protects Q2–Q3 margins.
6. **Enforce Mandatory `SITE` & Timestamp Validation at Source (`1,008` `UNALLOCATED` + `6,300` Quarantined):**  
   Make `SITE` selection mandatory in the AEFS intake form to recover visibility on `1,008` unallocated tickets (`77` P1), block `COMPLETED_ON < RAISED_ON` entries (`251` rows), and separate `AMENITY BOOKING` / `VISITOR PASS` (`5,105` rows) from maintenance exports.
