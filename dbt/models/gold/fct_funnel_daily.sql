WITH session_flags AS (
    SELECT
        event_date,
        session_id,
        MAX(CASE WHEN event_type = 'product_view' THEN 1 ELSE 0 END) AS has_view,
        MAX(CASE WHEN event_type = 'wishlist_add' THEN 1 ELSE 0 END) AS has_wishlist,
        MAX(CASE WHEN event_type = 'cart_add' THEN 1 ELSE 0 END) AS has_cart,
        MAX(CASE WHEN event_type = 'checkout_start' THEN 1 ELSE 0 END) AS has_checkout,
        MAX(CASE WHEN event_type = 'payment_success' THEN 1 ELSE 0 END) AS has_paid,
        MAX(CASE WHEN event_type = 'payment_failed' THEN 1 ELSE 0 END) AS has_failed
    FROM {{ ref('fct_events') }}
    GROUP BY event_date, session_id
)
SELECT
    event_date AS funnel_date,
    COUNT(DISTINCT session_id) AS sessions_total,
    SUM(has_view) AS sessions_product_view,
    SUM(has_wishlist) AS sessions_wishlist_add,
    SUM(has_cart) AS sessions_cart_add,
    SUM(has_checkout) AS sessions_checkout_start,
    SUM(has_paid) AS sessions_payment_success,
    SUM(has_failed) AS sessions_payment_failed,
    ROUND(100.0 * SUM(has_paid) / NULLIF(SUM(has_view), 0), 2) AS conversion_rate_pct,
    ROUND(100.0 * (SUM(has_cart) - SUM(has_paid)) / NULLIF(SUM(has_cart), 0), 2) AS cart_abandonment_pct
FROM session_flags
GROUP BY event_date
ORDER BY event_date
