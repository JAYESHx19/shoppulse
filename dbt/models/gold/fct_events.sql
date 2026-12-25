SELECT
    event_uuid,
    user_id,
    is_anonymous,
    session_id,
    event_type,
    product_id,
    order_id,
    event_date,
    occurred_at,
    is_late_arrival,
    created_at
FROM {{ ref('slv_events') }}
