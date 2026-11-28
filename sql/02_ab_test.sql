-- A/B test summary queries on the Hillstrom (MineThatData) e-mail experiment.
-- 64,000 customers were randomly split into 3 groups (arms):
--   'Mens E-Mail', 'Womens E-Mail', 'No E-Mail' (control).
-- Outcomes were tracked for 2 weeks after the e-mail: visit (0/1), conversion (0/1), spend ($).

-- name: ab_by_arm
SELECT
    segment                                         AS arm,
    COUNT(*)                                        AS customers,
    SUM(visit)                                      AS visitors,
    SUM(conversion)                                 AS buyers,
    ROUND(100.0 * SUM(visit) / COUNT(*), 3)         AS visit_rate_pct,
    ROUND(100.0 * SUM(conversion) / COUNT(*), 3)    AS conversion_rate_pct,
    ROUND(100.0 * SUM(conversion) / SUM(visit), 2)  AS visit_to_buy_pct,
    ROUND(SUM(spend), 2)                            AS revenue,
    ROUND(AVG(spend), 4)                            AS revenue_per_customer
FROM hillstrom
GROUP BY segment
ORDER BY CASE segment WHEN 'No E-Mail' THEN 0 WHEN 'Mens E-Mail' THEN 1 ELSE 2 END;

-- name: balance_check
-- Randomization check: if assignment was random, customer traits BEFORE the test
-- should look the same in every arm.
SELECT
    segment                                 AS arm,
    ROUND(AVG(recency), 2)                  AS avg_months_since_last_buy,
    ROUND(AVG(history), 2)                  AS avg_past_spend,
    ROUND(100.0 * AVG(mens), 1)             AS pct_bought_mens_before,
    ROUND(100.0 * AVG(womens), 1)           AS pct_bought_womens_before,
    ROUND(100.0 * AVG(newbie), 1)           AS pct_new_customers
FROM hillstrom
GROUP BY segment;

-- name: ab_by_past_category
-- Exploratory: does the e-mail work better for people who bought that category before?
SELECT
    segment AS arm,
    CASE WHEN mens = 1 AND womens = 0 THEN 'mens only'
         WHEN womens = 1 AND mens = 0 THEN 'womens only'
         ELSE 'both' END                           AS past_purchases,
    COUNT(*)                                       AS customers,
    SUM(conversion)                                AS buyers,
    ROUND(100.0 * AVG(conversion), 3)              AS conversion_rate_pct,
    ROUND(100.0 * AVG(visit), 2)                   AS visit_rate_pct
FROM hillstrom
GROUP BY arm, past_purchases
ORDER BY past_purchases, arm;
