-- Order-to-cash KPIs on the synthetic case and event tables.
-- Executed by analysis.py through DuckDB (tables registered in memory).
-- North America is region code NAM. The token NA is a null sentinel in pandas.

-- name: sla_by_channel
SELECT channel,
       COUNT(*) AS cases,
       SUM(CAST(sla_breach AS INTEGER)) AS breaches,
       AVG(CAST(sla_breach AS INTEGER)) AS breach_rate,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY cycle_hours) AS median_hours,
       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY cycle_hours) AS p90_hours
FROM cases
GROUP BY channel
ORDER BY breach_rate DESC;

-- name: sla_by_region
SELECT region,
       COUNT(*) AS cases,
       SUM(CAST(sla_breach AS INTEGER)) AS breaches,
       AVG(CAST(sla_breach AS INTEGER)) AS breach_rate,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY cycle_hours) AS median_hours,
       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY cycle_hours) AS p90_hours
FROM cases
GROUP BY region
ORDER BY breach_rate DESC;

-- name: sla_by_channel_region
SELECT channel,
       region,
       COUNT(*) AS cases,
       SUM(CAST(sla_breach AS INTEGER)) AS breaches,
       AVG(CAST(sla_breach AS INTEGER)) AS breach_rate,
       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY cycle_hours) AS p90_hours
FROM cases
GROUP BY channel, region
ORDER BY breach_rate DESC;

-- name: activity_hours
SELECT stage,
       COUNT(*) AS events,
       AVG(hours) AS mean_hours,
       MEDIAN(hours) AS median_hours,
       SUM(hours) AS total_hours
FROM events
GROUP BY stage
ORDER BY mean_hours DESC;

-- name: parent_stage_hours
SELECT replace(stage, '_rework', '') AS parent_stage,
       COUNT(*) AS events,
       SUM(hours) AS total_hours,
       AVG(hours) AS mean_event_hours
FROM events
GROUP BY 1
ORDER BY total_hours DESC;

-- name: parent_stage_cost
SELECT replace(stage, '_rework', '') AS parent_stage,
       COUNT(*) AS touches,
       SUM(CASE replace(stage, '_rework', '')
             WHEN 'quote' THEN 18
             WHEN 'credit_check' THEN 26
             WHEN 'order_entry' THEN 14
             WHEN 'fulfilment' THEN 42
             WHEN 'invoice' THEN 16
             WHEN 'payment' THEN 12
           END) AS touch_cost
FROM events
GROUP BY 1
ORDER BY touch_cost DESC;

-- name: top_variants
SELECT variant,
       COUNT(*) AS cases,
       COUNT(*) * 1.0 / SUM(COUNT(*)) OVER () AS share,
       AVG(cycle_hours) AS mean_hours,
       AVG(CAST(sla_breach AS INTEGER)) AS breach_rate
FROM cases
GROUP BY variant
ORDER BY cases DESC
LIMIT 10;
