-- Table: dim_site
-- Description: Master dimension table of residential/commercial sites with contracted SLA target hours, hours basis, penalty rates, and monthly penalty caps.
-- Grain: One row per unique standardized site name (including UNALLOCATED requests).

CREATE OR REPLACE TABLE dim_site AS
WITH request_sites AS (
    SELECT DISTINCT SITE_CLEAN AS site_name
    FROM stg_requests
)
SELECT
    COALESCE(t.SITE, r.site_name) AS site_name,
    t.SITE IS NOT NULL AS is_contracted,
    t.P1_HRS AS p1_sla_hrs,
    t.P2_HRS AS p2_sla_hrs,
    t.P3_HRS AS p3_sla_hrs,
    t.HOURS_BASIS AS hours_basis,
    t.P1_RATE AS p1_penalty_rate_rs,
    t.P2_RATE AS p2_penalty_rate_rs,
    t.P3_RATE AS p3_penalty_rate_rs,
    t.MONTHLY_CAP_RS AS monthly_cap_rs
FROM request_sites r
FULL OUTER JOIN stg_targets t
    ON r.site_name = t.SITE
ORDER BY is_contracted DESC, site_name;
