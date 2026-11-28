-- Funnel and cohort queries on the RetailRocket data.
-- Each query starts with "-- name: <name>". src/02_funnel.py runs them one by one
-- and saves each result to outputs/<name>.csv.

-- name: overview
-- What does the data cover? (date range, size)
SELECT
    MIN(event_time)                                              AS first_event,
    MAX(event_time)                                              AS last_event,
    COUNT(*)                                                     AS total_events,
    COUNT(DISTINCT visitor_id)                                   AS visitors,
    COUNT(DISTINCT item_id)                                      AS items,
    SUM(event = 'view')                                          AS views,
    SUM(event = 'addtocart')                                     AS add_to_carts,
    SUM(event = 'transaction')                                   AS purchase_events,
    COUNT(DISTINCT transaction_id)                               AS orders
FROM events;

-- name: visitor_funnel
-- Visitor-level funnel: how many unique visitors reached each step at least once?
-- "strict" columns only count a step if the visitor also did the previous step.
WITH per_visitor AS (
    SELECT visitor_id,
           MAX(event = 'view')        AS viewed,
           MAX(event = 'addtocart')   AS carted,
           MAX(event = 'transaction') AS purchased
    FROM events
    GROUP BY visitor_id
)
SELECT
    SUM(viewed)                               AS visitors_viewed,
    SUM(viewed AND carted)                    AS visitors_viewed_and_carted,
    SUM(viewed AND carted AND purchased)      AS visitors_viewed_carted_purchased,
    SUM(carted)                               AS visitors_carted_any,
    SUM(purchased)                            AS visitors_purchased_any,
    COUNT(*)                                  AS visitors_total
FROM per_visitor;

-- name: session_funnel
-- Session-level funnel (one browsing visit = one session, 30-min inactivity rule).
SELECT
    COUNT(*)                                       AS sessions,
    SUM(has_view)                                  AS sessions_with_view,
    SUM(has_cart)                                  AS sessions_with_cart,
    SUM(has_purchase)                              AS sessions_with_purchase,
    SUM(has_cart AND has_purchase)                 AS sessions_with_cart_and_purchase,
    ROUND(100.0 * SUM(has_cart) / SUM(has_view), 2)       AS view_to_cart_pct,
    ROUND(100.0 * SUM(has_cart AND has_purchase) / SUM(has_cart), 2) AS cart_to_purchase_pct,
    ROUND(100.0 * SUM(has_purchase) / COUNT(*), 3)        AS session_conversion_pct
FROM sessions;

-- name: ordered_item_funnel
-- Strictest funnel: for each (visitor, item) pair, did the steps happen IN ORDER?
-- first view  <  first add-to-cart  <  first transaction  (for the same product)
WITH firsts AS (
    SELECT visitor_id, item_id,
           MIN(CASE WHEN event = 'view'        THEN ts_ms END) AS t_view,
           MIN(CASE WHEN event = 'addtocart'   THEN ts_ms END) AS t_cart,
           MIN(CASE WHEN event = 'transaction' THEN ts_ms END) AS t_buy
    FROM events
    GROUP BY visitor_id, item_id
)
SELECT
    SUM(t_view IS NOT NULL)                                            AS pairs_viewed,
    SUM(t_view IS NOT NULL AND t_cart > t_view)                        AS pairs_view_then_cart,
    SUM(t_view IS NOT NULL AND t_cart > t_view AND t_buy > t_cart)     AS pairs_view_cart_buy,
    SUM(t_buy IS NOT NULL AND t_view IS NULL)                          AS purchases_without_view
FROM firsts;

-- name: monthly_trend
-- Is conversion stable over time? Session funnel by month.
SELECT
    strftime('%Y-%m', start_ms / 1000, 'unixepoch')           AS month,
    COUNT(*)                                                   AS sessions,
    SUM(has_cart)                                              AS cart_sessions,
    SUM(has_purchase)                                          AS purchase_sessions,
    ROUND(100.0 * SUM(has_cart) / COUNT(*), 2)                 AS cart_rate_pct,
    ROUND(100.0 * SUM(has_purchase) / COUNT(*), 3)             AS conversion_pct
FROM sessions
GROUP BY month
ORDER BY month;

-- name: weekday_conversion
-- Does conversion depend on the day of the week? (0 = Sunday in SQLite)
SELECT
    CAST(strftime('%w', start_ms / 1000, 'unixepoch') AS INTEGER)  AS weekday_num,
    COUNT(*)                                                       AS sessions,
    ROUND(100.0 * SUM(has_purchase) / COUNT(*), 3)                 AS conversion_pct
FROM sessions
GROUP BY weekday_num
ORDER BY weekday_num;

-- name: new_vs_returning
-- Do returning visitors (2nd+ session) convert better than first-time visitors?
SELECT
    CASE WHEN session_no = 1 THEN 'first session' ELSE 'returning (2nd+ session)' END AS visitor_type,
    COUNT(*)                                            AS sessions,
    SUM(has_purchase)                                   AS purchase_sessions,
    ROUND(100.0 * SUM(has_cart) / COUNT(*), 2)          AS cart_rate_pct,
    ROUND(100.0 * SUM(has_purchase) / COUNT(*), 3)      AS conversion_pct
FROM sessions
GROUP BY visitor_type;

-- name: weekly_cohort_retention
-- Cohort analysis: group visitors by the WEEK of their first visit, then measure
-- what % came back in each later week (week 0 = first week = 100%).
WITH first_seen AS (
    SELECT visitor_id, MIN(ts_ms) AS first_ms
    FROM events GROUP BY visitor_id
),
activity AS (
    SELECT DISTINCT
        e.visitor_id,
        (f.first_ms - (SELECT MIN(ts_ms) FROM events)) / (7 * 86400000) AS cohort_week,
        (e.ts_ms - f.first_ms) / (7 * 86400000)                          AS weeks_since_first
    FROM events e
    JOIN first_seen f ON f.visitor_id = e.visitor_id
),
cohort_size AS (
    SELECT cohort_week, COUNT(*) AS n
    FROM activity WHERE weeks_since_first = 0
    GROUP BY cohort_week
)
SELECT a.cohort_week,
       c.n                                                AS cohort_visitors,
       a.weeks_since_first,
       COUNT(*)                                           AS active_visitors,
       ROUND(100.0 * COUNT(*) / c.n, 2)                   AS retention_pct
FROM activity a
JOIN cohort_size c USING (cohort_week)
WHERE a.weeks_since_first <= 4
GROUP BY a.cohort_week, a.weeks_since_first
ORDER BY a.cohort_week, a.weeks_since_first;

-- name: buyer_behaviour
-- Among buyers: how many orders, and how many sessions before the first purchase?
WITH orders AS (
    SELECT visitor_id, COUNT(DISTINCT transaction_id) AS n_orders
    FROM events WHERE event = 'transaction'
    GROUP BY visitor_id
),
first_buy_session AS (
    SELECT visitor_id, MIN(session_no) AS session_of_first_buy
    FROM sessions WHERE has_purchase = 1
    GROUP BY visitor_id
)
SELECT
    COUNT(*)                                                        AS buyers,
    SUM(n_orders > 1)                                               AS repeat_buyers,
    ROUND(100.0 * SUM(n_orders > 1) / COUNT(*), 1)                  AS repeat_buyer_pct,
    ROUND(AVG(n_orders), 2)                                         AS avg_orders_per_buyer,
    SUM(f.session_of_first_buy = 1)                                 AS bought_in_first_session,
    ROUND(100.0 * SUM(f.session_of_first_buy = 1) / COUNT(*), 1)    AS bought_in_first_session_pct
FROM orders o
JOIN first_buy_session f USING (visitor_id);

-- name: top_items_cart_rate
-- Products with lots of views but a weak view-to-cart rate = candidates for
-- better product pages (photos, price, reviews). Only items with 1,000+ views.
SELECT
    item_id,
    SUM(event = 'view')                                                      AS views,
    SUM(event = 'addtocart')                                                 AS carts,
    SUM(event = 'transaction')                                               AS purchases,
    ROUND(100.0 * SUM(event = 'addtocart') / SUM(event = 'view'), 2)         AS view_to_cart_pct
FROM events
GROUP BY item_id
HAVING views >= 1000
ORDER BY views DESC
LIMIT 25;

-- name: heavy_visitors
-- Sanity check: a few visitor IDs have huge activity (likely bots / crawlers or
-- shared accounts). Ranked with a window function.
SELECT visitor_id, n_events, n_views, n_purchases, rnk
FROM (
    SELECT visitor_id,
           COUNT(*)                     AS n_events,
           SUM(event = 'view')          AS n_views,
           SUM(event = 'transaction')   AS n_purchases,
           RANK() OVER (ORDER BY COUNT(*) DESC) AS rnk
    FROM events
    GROUP BY visitor_id
)
WHERE rnk <= 10;
