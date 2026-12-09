-- Table: fact_requests
-- Description: Enriched fact table of all validated maintenance requests joined with site SLA targets, category priority labels, resolution duration, and SLA breach flags.
-- Grain: One row per unique valid maintenance request (req_no).

CREATE OR REPLACE TABLE fact_requests AS
WITH base AS (
    SELECT
        r.REQ_NO AS req_no,
        r.raised_ts,
        r.completed_ts,
        CAST(r.raised_ts AS DATE) AS raised_date,
        CAST(r.completed_ts AS DATE) AS completed_date,
        r.request_month,
        r.SITE_CLEAN AS site_name,
        r.CATEGORY_CLEAN AS category_name,
        r.PRIORITY_MAPPED AS mapped_priority,
        c.priority_label,
        r.PRIORITY AS raw_priority,
        r.STATUS_CLEAN AS status,
        r.SOURCE_CLEAN AS source_channel,
        r.FLAT_CLEAN AS flat_no,
        r.source_file,
        (r.completed_ts IS NOT NULL) AS is_completed,
        CASE r.PRIORITY_MAPPED
            WHEN 'P1' THEN s.p1_sla_hrs
            WHEN 'P2' THEN s.p2_sla_hrs
            WHEN 'P3' THEN s.p3_sla_hrs
        END AS sla_target_hrs,
        s.hours_basis,
        CASE r.PRIORITY_MAPPED
            WHEN 'P1' THEN s.p1_penalty_rate_rs
            WHEN 'P2' THEN s.p2_penalty_rate_rs
            WHEN 'P3' THEN s.p3_penalty_rate_rs
        END AS penalty_rate_rs,
        CASE
            WHEN r.completed_ts IS NOT NULL
            THEN ROUND(DATE_DIFF('second', r.raised_ts, r.completed_ts) / 3600.0, 2)
        END AS resolution_hrs
    FROM stg_requests r
    LEFT JOIN dim_category c
        ON r.CATEGORY_CLEAN = c.category_name
    LEFT JOIN dim_site s
        ON r.SITE_CLEAN = s.site_name
)
SELECT
    *,
    CASE
        WHEN is_completed AND sla_target_hrs IS NOT NULL
        THEN resolution_hrs > sla_target_hrs
    END AS is_sla_breached
FROM base
ORDER BY raised_ts, req_no;
