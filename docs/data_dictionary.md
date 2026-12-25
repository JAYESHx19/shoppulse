# ShopPulse Data Dictionary

## Layer 1 — Operational OLTP (3NF)
All 10 tables include `created_at` and `updated_at` (UTC) for incremental ELT:
- `users`: Registered storefront customers (`id`, `email`, `full_name`, `country`).
- `categories`: Product categories (`id`, `name`, `slug`).
- `products`: Catalog items with integer `price_cents`, `currency`, `stock_qty`, `is_active`.
- `wishlists`: Unique `(user_id, product_id)` saved items.
- `carts` / `cart_items`: Shopping cart sessions (`active`, `converted`, `abandoned`) and line items.
- `orders` / `order_items`: Checkout orders (`pending`, `paid`, `failed`, `cancelled`) and immutable line-item snapshots.
- `payments`: Payment attempts (`card`, `upi`, `paypal`, `wallet`; status `success` / `failed`).
- `events`: Clickstream funnel events (`product_view`, `wishlist_add`, `cart_add`, `checkout_start`, `payment_success`, `payment_failed`).

## Layer 2 — Gold Star Schema (`gold.*`)
| Table | Grain | Key Columns |
|---|---|---|
| `dim_customer` | 1 row per customer version (SCD2) | `customer_sk`, `user_id`, `email_hash`, `country`, `valid_from`, `valid_to`, `is_current` |
| `dim_category` | 1 row per category | `category_id`, `category_name`, `category_slug` |
| `dim_product` | 1 row per product | `product_id`, `sku`, `product_name`, `category_name`, `price_usd` |
| `dim_date` | 1 row per calendar day (2024–2027) | `date_day`, `year_month`, `day_name`, `is_weekend` |
| `dim_payment_method` | 1 row per payment method | `payment_method_sk`, `payment_method` |
| `fct_orders` | 1 row per order | `order_id`, `user_id`, `order_date`, `order_status`, `payment_method`, `total_usd` |
| `fct_order_items` | 1 row per order line item | `order_item_id`, `order_id`, `product_id`, `quantity`, `line_total_usd` |
| `fct_events` | 1 row per deduplicated event | `event_uuid`, `user_id`, `is_anonymous`, `session_id`, `event_type`, `is_late_arrival` |
| `fct_funnel_daily` | 1 row per day | `funnel_date`, `sessions_total`, `conversion_rate_pct`, `cart_abandonment_pct` |
| `mart_category_revenue` | 1 row per category | `category_id`, `paid_orders`, `units_sold`, `total_revenue_usd`, `avg_order_value_usd` |
| `mart_top_wishlisted` | 1 row per product | `product_id`, `wishlist_adds`, `wishlist_users`, `paid_orders` |
| `mart_customer_cohorts` | 1 row per signup month | `cohort_month`, `cohort_users`, `retention_30d_pct`, `retention_60d_pct`, `retention_90d_pct` |

## Observability Tables
- `gold._pipeline_run_log`: Quality check pass/fail history per run.
- `gold._reconciliation_log`: Source ↔ Bronze ↔ Gold row counts per entity.
- `gold._data_freshness`: Latest timestamp and row count for `fct_orders` and `fct_events`.
- `gold._publish_log`: Warehouse publish audit log.
