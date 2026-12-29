-- Headline KPIs with explicit denominators.
SELECT COUNT(*) AS scheduled_missions,
 SUM(status='completed') AS completed_missions,
 SUM(status='partial') AS partial_missions,
 SUM(status='aborted') AS aborted_missions,
 ROUND(1.0*SUM(status='completed')/COUNT(*),4) AS completion_rate,
 ROUND(1.0*SUM(sla_met='true')/COUNT(*),4) AS sla_rate,
 ROUND(1.0*SUM(checkpoints_completed)/SUM(checkpoints_scheduled),4) AS checkpoint_completion_rate,
 ROUND(SUM(operating_minutes)/60.0,2) AS operating_hours,
 SUM(incident_count) AS incidents,
 SUM(intervention_count) AS operator_interventions,
 ROUND(1.0*SUM(intervention_count)/COUNT(*),4) AS interventions_per_task,
 ROUND(SUM(intervention_count)/(SUM(operating_minutes)/60.0),4) AS interventions_per_operating_hour,
 ROUND(SUM(operator_minutes),1) AS operator_minutes,
 ROUND(SUM(operator_minutes)/SUM(status='completed'),3) AS operator_minutes_per_completed,
 ROUND((SUM(operator_minutes)/60.0*48.0 + COUNT(*)*6.0)/SUM(status='completed'),2) AS cost_per_completed
FROM missions;

-- Recovery and restore-time distribution inputs.
SELECT COUNT(*) AS incidents,
 SUM(intervention_required='true') AS operator_interventions,
 ROUND(1.0*SUM(auto_recovered='true')/COUNT(*),4) AS auto_recovery_rate,
 ROUND(AVG(restore_minutes),2) AS mean_restore_minutes,
 ROUND(AVG(CASE WHEN intervention_required='true' THEN restore_minutes END),2) AS mean_intervention_restore_minutes,
 SUM(severity IN ('SEV 1','SEV 2')) AS high_severity_incidents,
 SUM(safety_event='true') AS safety_events
FROM incidents;

-- Weekly trend.
SELECT week, COUNT(*) AS missions,
 ROUND(1.0*SUM(status='completed')/COUNT(*),4) AS completion_rate,
 ROUND(1.0*SUM(sla_met='true')/COUNT(*),4) AS sla_rate,
 SUM(incident_count) AS incidents,
 SUM(intervention_count) AS interventions,
 ROUND(1.0*SUM(intervention_count)/COUNT(*),4) AS interventions_per_task,
 ROUND(SUM(operator_minutes),1) AS operator_minutes
FROM missions GROUP BY week ORDER BY week;

-- Site, zone, shift, and software stratification.
SELECT site, zone, COUNT(*) AS missions,
 ROUND(1.0*SUM(status='completed')/COUNT(*),4) AS completion_rate,
 ROUND(1.0*SUM(sla_met='true')/COUNT(*),4) AS sla_rate,
 ROUND(1.0*SUM(intervention_count)/COUNT(*),4) AS interventions_per_task,
 ROUND(SUM(operator_minutes)/SUM(status='completed'),3) AS operator_minutes_per_completed
FROM missions GROUP BY site, zone ORDER BY interventions_per_task DESC;

SELECT shift, shift_start_hour, COUNT(*) AS missions,
 ROUND(1.0*SUM(sla_met='true')/COUNT(*),4) AS sla_rate,
 ROUND(1.0*SUM(intervention_count)/COUNT(*),4) AS interventions_per_task
FROM missions GROUP BY shift, shift_start_hour ORDER BY shift_start_hour;

SELECT software_version, COUNT(*) AS missions, MIN(week) AS first_week, MAX(week) AS last_week,
 ROUND(1.0*SUM(status='completed')/COUNT(*),4) AS completion_rate,
 ROUND(1.0*SUM(sla_met='true')/COUNT(*),4) AS sla_rate,
 ROUND(1.0*SUM(intervention_required='true')/COUNT(*),4) AS missions_requiring_intervention_rate,
 ROUND(1.0*SUM(intervention_count)/COUNT(*),4) AS interventions_per_task
FROM missions GROUP BY software_version ORDER BY software_version;
