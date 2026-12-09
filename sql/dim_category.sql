-- Table: dim_category
-- Description: Master lookup table mapping standardized maintenance categories to agreed SLA priority tiers (P1, P2, P3).
-- Grain: One row per unique standardized maintenance category.

CREATE OR REPLACE TABLE dim_category AS
SELECT DISTINCT
    CATEGORY_CLEAN AS category_name,
    PRIORITY_MAPPED AS mapped_priority,
    CASE PRIORITY_MAPPED
        WHEN 'P1' THEN 'Emergency'
        WHEN 'P2' THEN 'Urgent'
        WHEN 'P3' THEN 'Routine'
        ELSE 'Unknown'
    END AS priority_label
FROM stg_requests
ORDER BY mapped_priority, category_name;
