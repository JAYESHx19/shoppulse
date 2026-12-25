SELECT
    category_id,
    category_name,
    category_slug
FROM {{ ref('slv_categories') }}
