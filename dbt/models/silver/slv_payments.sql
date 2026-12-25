SELECT
    CAST(id AS BIGINT) AS payment_id,
    CAST(order_id AS BIGINT) AS order_id,
    lower(trim(payment_method)) AS payment_method,
    CAST(amount_cents AS BIGINT) AS amount_cents,
    ROUND(CAST(amount_cents AS DOUBLE) / 100.0, 2) AS amount_usd,
    upper(coalesce(nullif(trim(currency), ''), 'USD')) AS currency,
    lower(trim(status)) AS payment_status,
    trim(transaction_ref) AS transaction_ref,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_payments') }}
WHERE id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
