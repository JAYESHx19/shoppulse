{{
    config(
        materialized='incremental',
        unique_key='order_id'
    )
}}

SELECT
    CAST(id AS BIGINT) AS order_id,
    CAST(user_id AS BIGINT) AS user_id,
    CAST(cart_id AS BIGINT) AS cart_id,
    lower(trim(status)) AS order_status,
    CAST(total_cents AS BIGINT) AS total_cents,
    ROUND(CAST(total_cents AS DOUBLE) / 100.0, 2) AS total_usd,
    upper(coalesce(nullif(trim(currency), ''), 'USD')) AS currency,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_orders') }}
WHERE id IS NOT NULL
{% if is_incremental() %}
  AND CAST(updated_at AS TIMESTAMPTZ) > (SELECT coalesce(max(updated_at), TIMESTAMPTZ '1970-01-01') FROM {{ this }})
{% endif %}
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
