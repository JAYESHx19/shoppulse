SELECT
    CAST(id AS BIGINT) AS product_id,
    CAST(category_id AS BIGINT) AS category_id,
    trim(name) AS product_name,
    upper(trim(sku)) AS sku,
    CAST(price_cents AS BIGINT) AS price_cents,
    ROUND(CAST(price_cents AS DOUBLE) / 100.0, 2) AS price_usd,
    upper(coalesce(nullif(trim(currency), ''), 'USD')) AS currency,
    CAST(stock_qty AS INTEGER) AS stock_qty,
    CAST(is_active AS BOOLEAN) AS is_active,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_products') }}
WHERE id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
