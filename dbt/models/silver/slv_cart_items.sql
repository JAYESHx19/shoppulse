SELECT
    CAST(id AS BIGINT) AS cart_item_id,
    CAST(cart_id AS BIGINT) AS cart_id,
    CAST(product_id AS BIGINT) AS product_id,
    CAST(quantity AS INTEGER) AS quantity,
    CAST(unit_price_cents AS BIGINT) AS unit_price_cents,
    ROUND(CAST(unit_price_cents AS DOUBLE) / 100.0, 2) AS unit_price_usd,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_cart_items') }}
WHERE id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
