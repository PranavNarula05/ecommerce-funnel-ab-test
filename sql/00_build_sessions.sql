-- Build a `sessions` table from raw events.
-- Rule (standard in web analytics): a new session starts when a visitor has been
-- inactive for more than 30 minutes (30 * 60 * 1000 ms).
--
-- Concepts used: CTEs (WITH ...), window functions LAG() and SUM() OVER (...).

DROP TABLE IF EXISTS sessions;

CREATE TABLE sessions AS
WITH ordered AS (
    -- LAG() looks at the PREVIOUS row for the same visitor (PARTITION BY),
    -- in time order (ORDER BY). For the visitor's first event it returns NULL.
    SELECT
        visitor_id,
        ts_ms,
        event,
        LAG(ts_ms) OVER (PARTITION BY visitor_id ORDER BY ts_ms) AS prev_ts
    FROM events
),
flagged AS (
    -- 1 = this event starts a new session, 0 = it continues the current one
    SELECT *,
        CASE WHEN prev_ts IS NULL OR ts_ms - prev_ts > 30 * 60 * 1000 THEN 1 ELSE 0 END AS is_new
    FROM ordered
),
numbered AS (
    -- A running total of the "new session" flags gives each event a session number.
    SELECT *,
        SUM(is_new) OVER (PARTITION BY visitor_id ORDER BY ts_ms
                          ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS session_no
    FROM flagged
)
SELECT
    visitor_id,
    session_no,
    MIN(ts_ms)                                          AS start_ms,
    MAX(ts_ms)                                          AS end_ms,
    COUNT(*)                                            AS n_events,
    MAX(CASE WHEN event = 'view'        THEN 1 ELSE 0 END) AS has_view,
    MAX(CASE WHEN event = 'addtocart'   THEN 1 ELSE 0 END) AS has_cart,
    MAX(CASE WHEN event = 'transaction' THEN 1 ELSE 0 END) AS has_purchase
FROM numbered
GROUP BY visitor_id, session_no;
