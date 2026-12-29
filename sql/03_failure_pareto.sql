-- Operator-burden Pareto. Incident count and burden are intentionally separate.
WITH category_counts AS (
 SELECT category, COUNT(*) AS incidents,
  SUM(intervention_required='true') AS operator_interventions,
  SUM(operator_minutes) AS operator_minutes,
  AVG(restore_minutes) AS mean_restore_minutes,
  SUM(auto_recovered='true') AS auto_recovered,
  SUM(mission_impact IN ('partial','aborted')) AS mission_damaging,
  SUM(severity IN ('SEV 1','SEV 2')) AS high_severity
 FROM incidents GROUP BY category
), totals AS (SELECT SUM(operator_minutes) AS total_operator_minutes FROM category_counts)
SELECT c.category, c.incidents, c.operator_interventions,
 ROUND(c.operator_minutes,1) AS operator_minutes,
 ROUND(c.operator_minutes/t.total_operator_minutes,4) AS burden_share,
 ROUND(SUM(c.operator_minutes) OVER (ORDER BY c.operator_minutes DESC,c.category)/t.total_operator_minutes,4) AS cumulative_burden_share,
 ROUND(1.0*c.auto_recovered/c.incidents,4) AS auto_recovery_rate,
 ROUND(c.mean_restore_minutes,2) AS mean_restore_minutes,
 c.mission_damaging, c.high_severity
FROM category_counts c CROSS JOIN totals t
ORDER BY c.operator_minutes DESC;

-- Raw hotspot burden; Python adds checkpoint-visit exposure, expected counts, and BH FDR.
SELECT site, zone, checkpoint, category, COUNT(*) AS incidents,
 SUM(intervention_required='true') AS operator_interventions,
 ROUND(SUM(operator_minutes),1) AS operator_minutes,
 SUM(mission_impact IN ('partial','aborted')) AS mission_damaging,
 SUM(severity IN ('SEV 1','SEV 2')) AS high_severity
FROM incidents GROUP BY site, zone, checkpoint, category
ORDER BY operator_minutes DESC LIMIT 25;

-- Shift-change blockage rate per mission.
SELECT m.shift, m.shift_start_hour, COUNT(DISTINCT m.mission_id) AS missions,
 COUNT(DISTINCT CASE WHEN i.category IN ('environment_change','customer_process') THEN m.mission_id END) AS missions_with_blockage,
 ROUND(1.0*COUNT(DISTINCT CASE WHEN i.category IN ('environment_change','customer_process') THEN m.mission_id END)/COUNT(DISTINCT m.mission_id),4) AS blockage_mission_rate
FROM missions m LEFT JOIN incidents i ON i.mission_id=m.mission_id
GROUP BY m.shift,m.shift_start_hour ORDER BY m.shift_start_hour;
