-- Singular dbt test: conversion rate and cart abandonment must stay within [0, 100]
SELECT *
FROM {{ ref('fct_funnel_daily') }}
WHERE conversion_rate_pct < 0
   OR conversion_rate_pct > 100
   OR cart_abandonment_pct < 0
   OR cart_abandonment_pct > 100
   OR sessions_payment_success > sessions_total
