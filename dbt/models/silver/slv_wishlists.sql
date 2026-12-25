SELECT
    CAST(id AS BIGINT) AS wishlist_id,
    CAST(user_id AS BIGINT) AS user_id,
    CAST(product_id AS BIGINT) AS product_id,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_wishlists') }}
WHERE id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
