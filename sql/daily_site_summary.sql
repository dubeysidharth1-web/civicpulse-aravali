-- Table: daily_site_summary
-- Description: Daily aggregated operational summary per site across the request ingestion window, including volume by priority, completion status, SLA breaches, and estimated penalties.
-- Grain: One row per calendar date (within the raised request window) and site.

CREATE OR REPLACE TABLE daily_site_summary AS
WITH active_calendar AS (
    SELECT
        cal_date,
        year_month,
        is_weekend
    FROM dim_calendar
    WHERE cal_date BETWEEN
        (SELECT MIN(raised_date) FROM fact_requests)
        AND (SELECT MAX(raised_date) FROM fact_requests)
),
daily_agg AS (
    SELECT
        raised_date,
        site_name,
        COUNT(*) AS total_requests,
        COUNT(*) FILTER (WHERE mapped_priority = 'P1') AS p1_requests,
        COUNT(*) FILTER (WHERE mapped_priority = 'P2') AS p2_requests,
        COUNT(*) FILTER (WHERE mapped_priority = 'P3') AS p3_requests,
        COUNT(*) FILTER (WHERE is_completed) AS completed_requests,
        COUNT(*) FILTER (WHERE NOT is_completed) AS open_requests,
        COUNT(*) FILTER (WHERE is_sla_breached) AS sla_breached_requests,
        ROUND(AVG(resolution_hrs) FILTER (WHERE is_completed), 2) AS avg_resolution_hrs,
        COALESCE(SUM(penalty_rate_rs) FILTER (WHERE is_sla_breached), 0) AS estimated_penalty_rs
    FROM fact_requests
    GROUP BY raised_date, site_name
)
SELECT
    c.cal_date AS summary_date,
    c.year_month,
    c.is_weekend,
    s.site_name,
    s.is_contracted,
    COALESCE(a.total_requests, 0) AS total_requests,
    COALESCE(a.p1_requests, 0) AS p1_requests,
    COALESCE(a.p2_requests, 0) AS p2_requests,
    COALESCE(a.p3_requests, 0) AS p3_requests,
    COALESCE(a.completed_requests, 0) AS completed_requests,
    COALESCE(a.open_requests, 0) AS open_requests,
    COALESCE(a.sla_breached_requests, 0) AS sla_breached_requests,
    a.avg_resolution_hrs,
    COALESCE(a.estimated_penalty_rs, 0) AS estimated_penalty_rs
FROM active_calendar c
CROSS JOIN dim_site s
LEFT JOIN daily_agg a
    ON c.cal_date = a.raised_date
    AND s.site_name = a.site_name
ORDER BY c.cal_date, s.site_name;
