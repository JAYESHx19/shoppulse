SELECT
    p.product_id,
    p.sku,
    p.product_name,
    p.category_id,
    c.category_name,
    c.category_slug,
    p.price_usd,
    p.currency,
    p.stock_qty,
    p.is_active
FROM {{ ref('slv_products') }} p
LEFT JOIN {{ ref('slv_categories') }} c
    ON p.category_id = c.category_id
