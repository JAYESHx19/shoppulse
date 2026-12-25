SELECT
    o.order_id,
    o.user_id,
    o.cart_id,
    CAST(o.created_at AS DATE) AS order_date,
    o.order_status,
    coalesce(p.payment_method, 'unknown') AS payment_method,
    coalesce(p.payment_status, 'unknown') AS payment_status,
    o.total_cents,
    o.total_usd,
    o.currency,
    o.created_at,
    o.updated_at
FROM {{ ref('slv_orders') }} o
LEFT JOIN {{ ref('slv_payments') }} p
    ON o.order_id = p.order_id
