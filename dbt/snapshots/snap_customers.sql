{% snapshot snap_customers %}

{{
    config(
      target_schema='snapshots',
      unique_key='user_id',
      strategy='timestamp',
      updated_at='updated_at'
    )
}}

SELECT
    user_id,
    email_hash,
    country,
    created_at,
    updated_at
FROM {{ ref('slv_users') }}

{% endsnapshot %}
