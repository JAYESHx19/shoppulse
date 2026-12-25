SELECT
    CAST(id AS BIGINT) AS user_id,
    sha256(lower(trim(email))) AS email_hash,
    upper(coalesce(nullif(trim(country), ''), 'UNKNOWN')) AS country,
    CAST(created_at AS TIMESTAMPTZ) AS created_at,
    CAST(updated_at AS TIMESTAMPTZ) AS updated_at,
    CAST(_ingested_at AS TIMESTAMPTZ) AS _ingested_at
FROM {{ ref('brz_users') }}
WHERE id IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC, _ingested_at DESC) = 1
