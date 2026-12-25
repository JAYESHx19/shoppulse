SELECT
    CAST(id AS BIGINT) AS order_item_id,
    CAST(order_id AS BIGINT) AS order_id,
    CAST(product_id AS BIGINT) AS product_id,
    CAST(quantity AS INTEGER) AS quantity,
    CAST(unit_price_cents AS BIGINT) AS unit_price_cents,
    ROUND(CAST(unit_price_cents AS DOUBLE) / 100.0, 2) AS unit_price_usd,
    ROUND(CAST(quantity * unit_price_cents AS DOUBLE) / 100.0, 2) AS line_total_usd,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_order_items') }}
WHERE id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
