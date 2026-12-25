{{
    config(
        materialized='incremental',
        unique_key='event_uuid'
    )
}}

SELECT
    trim(event_uuid) AS event_uuid,
    CAST(id AS BIGINT) AS source_event_id,
    CAST(user_id AS BIGINT) AS user_id,
    (user_id IS NULL) AS is_anonymous,
    trim(session_id) AS session_id,
    lower(trim(event_type)) AS event_type,
    CAST(product_id AS BIGINT) AS product_id,
    CAST(order_id AS BIGINT) AS order_id,
    metadata_json,
    CAST(occurred_at AS TIMESTAMPTZ) AS occurred_at,
    CAST(occurred_at AS DATE) AS event_date,
    (DATE_DIFF('hour', CAST(occurred_at AS TIMESTAMPTZ), CAST(created_at AS TIMESTAMPTZ)) > 24) AS is_late_arrival,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at
FROM {{ ref('brz_events') }}
WHERE event_uuid IS NOT NULL
  AND event_type IS NOT NULL
{% if is_incremental() %}
  AND CAST(updated_at AS TIMESTAMPTZ) > (SELECT coalesce(max(updated_at), TIMESTAMPTZ '1970-01-01') FROM {{ this }})
{% endif %}
QUALIFY ROW_NUMBER() OVER (PARTITION BY event_uuid ORDER BY updated_at DESC, id ASC) = 1
