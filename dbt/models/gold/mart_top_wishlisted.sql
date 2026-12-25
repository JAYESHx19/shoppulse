WITH wishlist_counts AS (
    SELECT
        product_id,
        COUNT(DISTINCT user_id) AS wishlist_users,
        COUNT(*) AS wishlist_adds
    FROM {{ ref('slv_wishlists') }}
    GROUP BY product_id
),
purchase_counts AS (
    SELECT
        product_id,
        COUNT(DISTINCT order_id) AS paid_orders
    FROM {{ ref('fct_order_items') }}
    WHERE order_status = 'paid'
    GROUP BY product_id
)
SELECT
    p.product_id,
    p.sku,
    p.product_name,
    p.category_name,
    p.price_usd,
    COALESCE(w.wishlist_adds, 0) AS wishlist_adds,
    COALESCE(w.wishlist_users, 0) AS wishlist_users,
    COALESCE(pc.paid_orders, 0) AS paid_orders
FROM {{ ref('dim_product') }} p
LEFT JOIN wishlist_counts w ON p.product_id = w.product_id
LEFT JOIN purchase_counts pc ON p.product_id = pc.product_id
ORDER BY wishlist_adds DESC, paid_orders DESC
