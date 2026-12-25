WITH methods AS (
    SELECT DISTINCT payment_method
    FROM {{ ref('slv_payments') }}
    UNION
    SELECT unnest(['card', 'upi', 'paypal', 'wallet']) AS payment_method
)
SELECT
    sha256(payment_method) AS payment_method_sk,
    payment_method
FROM methods
