USE pharma_review;

-- export: queue
-- Cost-impact queue for the last release in the source. This is a historical replay.
SELECT review_date, impact_rank AS priority, product, form, ndc, scripts, packages,
       baseline * 0.00001 AS previous_usd,
       current_ticks * 0.00001 AS price_usd,
       ROUND(growth*100, 3) AS rise_pct, ROUND(pressure, 4) AS impact_usd,
       growth_rank, volume_rank
FROM alerts
WHERE review_date = (SELECT MAX(as_of) FROM price_snapshot)
ORDER BY priority
LIMIT 10;

-- export: rounds
SELECT review_date, rule, capacity, candidates, reviewed, elevated, unavailable,
       ROUND(captured, 6) AS captured_usd, ROUND(possible, 6) AS possible_usd,
       ROUND(100 * captured / NULLIF(possible, 0), 3) AS coverage_pct
FROM strategy_rounds
ORDER BY review_date, rule, capacity;

-- export: comparison
-- Weighted coverage is a ratio of sums across rounds. It is not an average of percentages.
SELECT rule, capacity, COUNT(*) AS rounds, SUM(reviewed) AS reviews,
       SUM(elevated) AS elevated, SUM(unavailable) AS unavailable,
       ROUND(100 * SUM(elevated) / NULLIF(SUM(reviewed-unavailable),0), 2) AS hit_pct,
       ROUND(SUM(captured), 4) AS captured_usd, ROUND(SUM(possible), 4) AS possible_usd,
       ROUND(100 * SUM(captured) / NULLIF(SUM(possible),0), 2) AS coverage_pct
FROM strategy_rounds
GROUP BY rule, capacity
ORDER BY capacity, coverage_pct DESC, rule;

-- export: signals
SELECT review_date, ndc, product, form, scripts, baseline, current_ticks, later,
       ROUND(growth*100, 3) AS rise_pct, ROUND(pressure, 6) AS impact_usd,
       impact_rank, growth_rank, volume_rank, outcome, ROUND(confirmed, 6) AS confirmed_usd
FROM scored
ORDER BY review_date, impact_rank;

-- export: coverage
SELECT s.as_of AS snapshot, COUNT(*) AS anchors,
       SUM(p.ndc IS NOT NULL) AS comparable,
       SUM(a.ndc IS NOT NULL) AS alerts,
       ROUND(100*SUM(b.fills)/10000, 3) AS priced_mix_pct
FROM price_snapshot s
JOIN basket b USING (ndc)
LEFT JOIN price_snapshot p ON p.ndc=s.ndc AND p.as_of=s.as_of - INTERVAL 28 DAY
LEFT JOIN alerts a ON a.ndc=s.ndc AND a.review_date=s.as_of
GROUP BY s.as_of ORDER BY s.as_of;
