-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2: Net GMV (GMV - refunds) by city since launch, ranked
SELECT RANK() OVER (ORDER BY SUM(gmv - refund) DESC) AS rank, city, ROUND(SUM(gmv - refund), 2) AS net_gmv
FROM orders WHERE post = 1 GROUP BY city ORDER BY rank;

-- Q3: Night share of orders since launch (%)
SELECT ROUND(100.0 * AVG(night), 2) AS night_share_pct FROM orders WHERE post = 1;

-- Q4: Average order value (GMV), night vs day, since launch
SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS band, ROUND(AVG(gmv), 2) AS aov
FROM orders WHERE post = 1 GROUP BY night ORDER BY night DESC;

-- Q5: On-time %, night vs day, since launch
SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS band, ROUND(100.0 * AVG(on_time), 2) AS on_time_pct
FROM orders WHERE post = 1 GROUP BY night ORDER BY night DESC;

-- Q6: Contribution margin per order, night vs day, since launch (all store-nights charged)
WITH v AS (SELECT night, COUNT(*) n, SUM(contribution_before_store) c FROM orders WHERE post = 1 GROUP BY night),
     f AS (SELECT SUM(store_cost) s FROM store_nights)
SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS band,
       ROUND((c - CASE night WHEN 1 THEN f.s ELSE 0 END) / n, 2) AS margin_per_order
FROM v, f ORDER BY night DESC;

-- Q7: Contribution margin per night order by city (most negative first)
WITH v AS (SELECT city, COUNT(*) n, SUM(contribution_before_store) c FROM orders WHERE post = 1 AND night = 1 GROUP BY city),
     f AS (SELECT city, SUM(store_cost) s FROM store_nights GROUP BY city)
SELECT v.city, ROUND((c - s) / n, 2) AS margin_per_night_order FROM v JOIN f USING (city) ORDER BY margin_per_night_order;

-- Q8: Night repeat rate since launch
WITH u AS (SELECT customer_id, COUNT(*) n FROM orders WHERE post = 1 AND night = 1 GROUP BY customer_id)
SELECT ROUND(100.0 * AVG(n >= 2), 2) AS night_repeat_pct, SUM(n >= 2) AS repeaters, COUNT(*) AS night_customers FROM u;

-- Q9: Refund rate (refunded GMV / GMV), night vs day, since launch
SELECT CASE night WHEN 1 THEN 'night' ELSE 'day' END AS band, ROUND(100.0 * SUM(refund) / SUM(gmv), 3) AS refund_rate_pct
FROM orders WHERE post = 1 GROUP BY night ORDER BY night DESC;

-- Q10: Duplicate order rows removed (counted in clean.py)
SELECT value AS duplicate_rows_removed FROM raw_stats WHERE name = 'duplicates_removed';

-- Q11: Raw rows stamped in UTC (counted in clean.py)
SELECT value AS utc_rows FROM raw_stats WHERE name = 'utc_rows';

-- Q12: Night orders per assigned user since launch, by group, and lift
WITH a AS (SELECT experiment_group g, COUNT(*) users FROM assignment GROUP BY 1),
     n AS (SELECT experiment_group g, COUNT(*) orders FROM orders WHERE post = 1 AND night = 1 GROUP BY 1),
     r AS (SELECT g, 1.0 * orders / users AS per_user, users, orders FROM a JOIN n USING (g))
SELECT g AS experiment_group, users, orders, ROUND(per_user, 4) AS night_orders_per_user,
       ROUND(100.0 * (per_user / (SELECT per_user FROM r WHERE g = 'control') - 1), 2) AS lift_pct
FROM r ORDER BY g DESC;
