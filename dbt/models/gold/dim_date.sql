WITH date_spine AS (
    SELECT CAST(range AS DATE) AS date_day
    FROM range(DATE '2024-01-01', DATE '2027-12-31', INTERVAL 1 DAY)
)
SELECT
    date_day,
    EXTRACT(year FROM date_day)::INTEGER AS year,
    EXTRACT(month FROM date_day)::INTEGER AS month,
    strftime(date_day, '%Y-%m') AS year_month,
    strftime(date_day, '%B') AS month_name,
    EXTRACT(day FROM date_day)::INTEGER AS day_of_month,
    EXTRACT(isodow FROM date_day)::INTEGER AS day_of_week_iso,
    strftime(date_day, '%A') AS day_name,
    (EXTRACT(isodow FROM date_day) IN (6, 7)) AS is_weekend
FROM date_spine
