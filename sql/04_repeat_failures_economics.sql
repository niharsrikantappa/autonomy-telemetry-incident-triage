-- Repeat clusters by total burden. Python adds densest rolling 14-day window.
SELECT site, zone, checkpoint, category, COUNT(*) AS total_incidents,
 MIN(date(timestamp)) AS first_seen, MAX(date(timestamp)) AS last_seen,
 ROUND(SUM(operator_minutes),1) AS operator_minutes,
 SUM(severity IN ('SEV 1','SEV 2')) AS high_severity
FROM incidents GROUP BY site,zone,checkpoint,category
HAVING COUNT(*)>=12 ORDER BY operator_minutes DESC;

-- Economics with explicit planning assumptions: $48/h operator, $6 platform/task.
SELECT COUNT(*) AS scheduled_missions, SUM(status='completed') AS completed_missions,
 ROUND(SUM(operator_minutes),1) AS operator_minutes,
 ROUND(SUM(operator_minutes)/60.0*48.0,2) AS operator_cost,
 ROUND(COUNT(*)*6.0,2) AS platform_allocation,
 ROUND((SUM(operator_minutes)/60.0*48.0+COUNT(*)*6.0)/SUM(status='completed'),2) AS cost_per_completed
FROM missions;

-- Robot cohort comparison.
SELECT robot_id, site, COUNT(*) AS missions,
 ROUND(AVG(battery_health_pct),1) AS battery_health_pct,
 ROUND(1.0*SUM(intervention_required='true')/COUNT(*),4) AS intervention_mission_rate,
 ROUND(1.0*SUM(intervention_count)/COUNT(*),4) AS interventions_per_task,
 ROUND(SUM(operator_minutes),1) AS operator_minutes
FROM missions GROUP BY robot_id,site ORDER BY interventions_per_task DESC;

-- Event taxonomy volume.
SELECT event_type, robot_state, COUNT(*) AS events
FROM telemetry_events GROUP BY event_type,robot_state ORDER BY events DESC;
