-- One quote request per exact January product description per round.
-- No future prices enter this table. Use exact dates so missing weeks cannot
-- accidentally turn a four-week comparison into an eight-week comparison.
USE pharma_review;
CREATE TABLE alerts AS
WITH candidates AS (
    SELECT p.as_of AS review_date, p.ndc, b.scripts,
           b.fills, b.product, b.form, b.packages,
           pr.ticks AS baseline, p.ticks AS current_ticks,
           (p.ticks - pr.ticks) * 1.000000000 / pr.ticks AS growth,
           (p.ticks - pr.ticks) * b.scripts AS exposure_order,
           (p.ticks - pr.ticks) * 30 * b.fills / 100000 AS pressure
    FROM price_snapshot p
    JOIN price_snapshot pr ON pr.ndc = p.ndc AND pr.as_of = p.as_of - INTERVAL 28 DAY
    JOIN basket b ON b.ndc = p.ndc
    WHERE p.ticks * 100 >= 105 * pr.ticks
)
SELECT candidates.*,
    ROW_NUMBER() OVER (PARTITION BY review_date ORDER BY exposure_order DESC, ndc) AS impact_rank,
    ROW_NUMBER() OVER (PARTITION BY review_date ORDER BY growth DESC, ndc) AS growth_rank,
    ROW_NUMBER() OVER (PARTITION BY review_date ORDER BY scripts DESC, ndc) AS volume_rank
FROM candidates;

ALTER TABLE alerts ADD PRIMARY KEY (review_date, ndc);

-- Score only after ranks are fixed. Outcome = above threshold at the next
-- checkpoint, not evidence of uninterrupted elevation between observations.
CREATE TABLE scored AS
SELECT a.*, f.ticks AS later,
       CASE WHEN a.review_date + INTERVAL 28 DAY > last_day_in_file THEN 'Open'
            WHEN f.ticks IS NULL THEN 'Unavailable'
            WHEN f.ticks * 100 >= a.baseline * 105 THEN 'Elevated'
            ELSE 'Below threshold' END AS outcome,
       CASE WHEN f.ticks IS NULL THEN NULL
            WHEN f.ticks * 100 >= a.baseline * 105 THEN
                 (CAST(f.ticks AS SIGNED) - a.baseline) * 30 * a.fills / 100000
            ELSE 0 END AS confirmed
FROM alerts a
CROSS JOIN (SELECT MAX(as_of) AS last_day_in_file FROM price_snapshot) cal
LEFT JOIN price_snapshot f ON f.ndc = a.ndc AND f.as_of = a.review_date + INTERVAL 28 DAY;

-- Three rules face exactly the same alert set. Each review size is independent.
CREATE VIEW policy_ranks AS
SELECT s.*, rule,
       CASE rule WHEN 'Cost impact' THEN impact_rank
                 WHEN 'Price jump' THEN growth_rank
                 ELSE volume_rank END AS priority
FROM scored s
CROSS JOIN (SELECT 'Cost impact' AS rule UNION ALL SELECT 'Price jump'
            UNION ALL SELECT 'Rx volume') r;

CREATE VIEW strategy_rounds AS
SELECT review_date, rule, capacity, COUNT(*) AS candidates,
       SUM(priority <= capacity) AS reviewed,
       SUM(priority <= capacity AND outcome = 'Elevated') AS elevated,
       SUM(priority <= capacity AND outcome = 'Unavailable') AS unavailable,
       SUM(IF(priority <= capacity, confirmed, 0)) AS captured,
       SUM(confirmed) AS possible
FROM policy_ranks
CROSS JOIN (SELECT 5 AS capacity UNION ALL SELECT 10 UNION ALL SELECT 20) sizes
WHERE outcome <> 'Open'
GROUP BY review_date, rule, capacity;
