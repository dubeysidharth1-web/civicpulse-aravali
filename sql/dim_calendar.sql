-- Table: dim_calendar
-- Description: Continuous date dimension spanning from the earliest request raised date to the latest request activity date.
-- Grain: One row per calendar date.

CREATE OR REPLACE TABLE dim_calendar AS
WITH date_bounds AS (
    SELECT
        CAST(MIN(raised_ts) AS DATE) AS min_date,
        CAST(GREATEST(MAX(raised_ts), COALESCE(MAX(completed_ts), MAX(raised_ts))) AS DATE) AS max_date
    FROM stg_requests
),
date_spine AS (
    SELECT
        UNNEST(GENERATE_SERIES(min_date, max_date, INTERVAL '1 day'))::DATE AS cal_date
    FROM date_bounds
)
SELECT
    cal_date,
    EXTRACT(YEAR FROM cal_date)::INTEGER AS year_num,
    EXTRACT(MONTH FROM cal_date)::INTEGER AS month_num,
    STRFTIME(cal_date, '%Y-%m') AS year_month,
    STRFTIME(cal_date, '%B') AS month_name,
    EXTRACT(QUARTER FROM cal_date)::INTEGER AS quarter_num,
    EXTRACT(DAY FROM cal_date)::INTEGER AS day_of_month,
    EXTRACT(ISODOW FROM cal_date)::INTEGER AS day_of_week,
    STRFTIME(cal_date, '%A') AS day_name,
    EXTRACT(ISODOW FROM cal_date) IN (6, 7) AS is_weekend
FROM date_spine
ORDER BY cal_date;
