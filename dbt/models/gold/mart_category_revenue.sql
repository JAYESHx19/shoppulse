SELECT
    p.category_id,
    p.category_name,
    COUNT(DISTINCT CASE WHEN oi.order_status = 'paid' THEN oi.order_id END) AS paid_orders,
    COALESCE(SUM(CASE WHEN oi.order_status = 'paid' THEN oi.quantity ELSE 0 END), 0) AS units_sold,
    ROUND(COALESCE(SUM(CASE WHEN oi.order_status = 'paid' THEN oi.line_total_usd ELSE 0 END), 0), 2) AS total_revenue_usd,
    ROUND(
        COALESCE(SUM(CASE WHEN oi.order_status = 'paid' THEN oi.line_total_usd ELSE 0 END), 0)
        / NULLIF(COUNT(DISTINCT CASE WHEN oi.order_status = 'paid' THEN oi.order_id END), 0),
        2
    ) AS avg_order_value_usd
FROM {{ ref('dim_product') }} p
LEFT JOIN {{ ref('fct_order_items') }} oi
    ON p.product_id = oi.product_id
GROUP BY p.category_id, p.category_name
ORDER BY total_revenue_usd DESC
