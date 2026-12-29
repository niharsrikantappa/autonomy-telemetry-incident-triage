-- Repeat-failure clusters. The Python pipeline adds the rolling 14-day window;
-- this query gives the durable SQL view of total cluster burden.
SELECT
    site,
    route,
    checkpoint,
    category,
    COUNT(*) AS total_incidents,
    MIN(date(timestamp)) AS first_seen,
    MAX(date(timestamp)) AS last_seen,
    ROUND(SUM(operator_minutes), 1) AS operator_minutes,
    SUM(severity IN ('SEV 1', 'SEV 2')) AS high_severity_incidents
FROM interventions
GROUP BY site, route, checkpoint, category
HAVING COUNT(*) >= 5
ORDER BY total_incidents DESC, operator_minutes DESC;

-- Intervention economics.
-- Assumptions are explicit: $45 loaded operator cost/hour and $18 platform
-- allocation per scheduled mission. Change them here to sensitivity-test.
WITH mission_totals AS (
    SELECT
        COUNT(*) AS scheduled_missions,
        SUM(status = 'completed') AS completed_missions
    FROM missions
), intervention_totals AS (
    SELECT SUM(operator_minutes) AS operator_minutes
    FROM interventions
)
SELECT
    m.scheduled_missions,
    m.completed_missions,
    ROUND(i.operator_minutes, 1) AS operator_minutes,
    ROUND(i.operator_minutes / m.completed_missions, 2)
        AS operator_minutes_per_completed_inspection,
    ROUND(i.operator_minutes / 60.0 * 45.0, 2) AS operator_cost,
    ROUND(m.scheduled_missions * 18.0, 2) AS platform_allocation,
    ROUND((i.operator_minutes / 60.0 * 45.0 + m.scheduled_missions * 18.0)
          / m.completed_missions, 2) AS cost_per_completed_inspection
FROM mission_totals m
CROSS JOIN intervention_totals i;

-- Site comparison: do not scale a site model that only works at one location.
SELECT
    m.site,
    COUNT(DISTINCT m.mission_id) AS missions,
    ROUND(1.0 * SUM(m.status = 'completed') / COUNT(DISTINCT m.mission_id), 4)
        AS mission_success_rate,
    COUNT(i.incident_id) AS interventions,
    ROUND(1.0 * COUNT(i.incident_id) / COUNT(DISTINCT m.mission_id), 4)
        AS interventions_per_mission,
    ROUND(COALESCE(SUM(i.operator_minutes), 0), 1) AS operator_minutes
FROM missions m
LEFT JOIN interventions i ON i.mission_id = m.mission_id
GROUP BY m.site
ORDER BY interventions_per_mission DESC;
