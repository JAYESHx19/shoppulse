WITH first_activity AS (
    SELECT
        user_id,
        DATE_TRUNC('month', MIN(occurred_at))::DATE AS cohort_month,
        MIN(occurred_at) AS first_seen_at
    FROM {{ ref('fct_events') }}
    WHERE user_id IS NOT NULL
    GROUP BY user_id
),
user_retention AS (
    SELECT
        fa.user_id,
        fa.cohort_month,
        MAX(CASE WHEN DATE_DIFF('day', fa.first_seen_at, e.occurred_at) BETWEEN 1 AND 30 THEN 1 ELSE 0 END) AS retained_30d,
        MAX(CASE WHEN DATE_DIFF('day', fa.first_seen_at, e.occurred_at) BETWEEN 31 AND 60 THEN 1 ELSE 0 END) AS retained_60d,
        MAX(CASE WHEN DATE_DIFF('day', fa.first_seen_at, e.occurred_at) BETWEEN 61 AND 90 THEN 1 ELSE 0 END) AS retained_90d
    FROM first_activity fa
    LEFT JOIN {{ ref('fct_events') }} e
        ON fa.user_id = e.user_id
    GROUP BY fa.user_id, fa.cohort_month
)
SELECT
    cohort_month,
    COUNT(*) AS cohort_users,
    SUM(retained_30d) AS retained_30d_users,
    SUM(retained_60d) AS retained_60d_users,
    SUM(retained_90d) AS retained_90d_users,
    ROUND(100.0 * SUM(retained_30d) / NULLIF(COUNT(*), 0), 2) AS retention_30d_pct,
    ROUND(100.0 * SUM(retained_60d) / NULLIF(COUNT(*), 0), 2) AS retention_60d_pct,
    ROUND(100.0 * SUM(retained_90d) / NULLIF(COUNT(*), 0), 2) AS retention_90d_pct
FROM user_retention
GROUP BY cohort_month
ORDER BY cohort_month
