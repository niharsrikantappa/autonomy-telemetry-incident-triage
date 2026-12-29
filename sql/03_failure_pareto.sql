-- Failure Pareto by category, with operator burden
WITH category_counts AS (
    SELECT
        category,
        COUNT(*) AS incidents,
        SUM(operator_minutes) AS operator_minutes,
        AVG(restore_minutes) AS mean_restore_minutes,
        SUM(auto_recovered = 'true') AS auto_recovered
    FROM interventions
    GROUP BY category
), totals AS (
    SELECT SUM(incidents) AS total_incidents FROM category_counts
)
SELECT
    c.category,
    c.incidents,
    ROUND(1.0 * c.incidents / t.total_incidents, 4) AS share,
    ROUND(SUM(c.incidents) OVER (ORDER BY c.incidents DESC, c.category)
          * 1.0 / t.total_incidents, 4) AS cumulative_share,
    ROUND(c.operator_minutes, 1) AS operator_minutes,
    ROUND(c.mean_restore_minutes, 2) AS mean_restore_minutes,
    ROUND(1.0 * c.auto_recovered / c.incidents, 4) AS auto_recovery_rate
FROM category_counts c
CROSS JOIN totals t
ORDER BY c.incidents DESC, c.category;

-- Hotspots: where should the TPM send the first investigation?
SELECT
    site,
    route,
    checkpoint,
    category,
    COUNT(*) AS incidents,
    ROUND(SUM(operator_minutes), 1) AS operator_minutes,
    ROUND(AVG(restore_minutes), 2) AS mean_restore_minutes,
    SUM(mission_impact IN ('partial', 'aborted')) AS mission_damaging_incidents
FROM interventions
GROUP BY site, route, checkpoint, category
ORDER BY incidents DESC, operator_minutes DESC
LIMIT 15;

-- Shift-change test for environment/customer-process blockages
SELECT
    m.shift_start_hour,
    COUNT(DISTINCT m.mission_id) AS missions,
    SUM(i.category IN ('environment_change', 'customer_process')) AS blockage_incidents,
    ROUND(1.0 * SUM(i.category IN ('environment_change', 'customer_process'))
          / COUNT(DISTINCT m.mission_id), 4) AS blockages_per_mission
FROM missions m
LEFT JOIN interventions i ON i.mission_id = m.mission_id
GROUP BY m.shift_start_hour
ORDER BY m.shift_start_hour;
