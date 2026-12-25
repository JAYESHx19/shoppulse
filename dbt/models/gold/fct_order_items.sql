SELECT
    oi.order_item_id,
    oi.order_id,
    o.user_id,
    CAST(o.created_at AS DATE) AS order_date,
    o.order_status,
    oi.product_id,
    p.category_id,
    oi.quantity,
    oi.unit_price_usd,
    oi.line_total_usd,
    oi.created_at
FROM {{ ref('slv_order_items') }} oi
INNER JOIN {{ ref('slv_orders') }} o
    ON oi.order_id = o.order_id
LEFT JOIN {{ ref('slv_products') }} p
    ON oi.product_id = p.product_id
