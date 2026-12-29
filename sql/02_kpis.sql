-- Headline deployment KPIs
SELECT
    COUNT(*) AS scheduled_missions,
    SUM(status = 'completed') AS completed_missions,
    SUM(status = 'partial') AS partial_missions,
    SUM(status = 'aborted') AS aborted_missions,
    ROUND(1.0 * SUM(status = 'completed') / COUNT(*), 4) AS mission_success_rate,
    ROUND(1.0 * SUM(checkpoints_completed) / SUM(checkpoints_scheduled), 4)
        AS checkpoint_completion_rate,
    ROUND(SUM(duration_minutes) / 60.0, 2) AS operating_hours,
    ROUND(AVG(data_latency_minutes), 2) AS mean_data_latency_minutes,
    SUM(findings) AS findings,
    SUM(findings_acted_on) AS findings_acted_on
FROM missions;

-- Intervention burden and recovery
SELECT
    COUNT(*) AS interventions,
    ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM missions), 4)
        AS interventions_per_mission,
    ROUND(COUNT(*) / (SELECT SUM(duration_minutes) / 60.0 FROM missions), 4)
        AS interventions_per_operating_hour,
    ROUND(1.0 * SUM(auto_recovered = 'true') / COUNT(*), 4) AS auto_recovery_rate,
    ROUND(AVG(restore_minutes), 2) AS mean_restore_minutes,
    ROUND(SUM(operator_minutes), 1) AS operator_minutes
FROM interventions;

-- Weekly trend: is deployment getting better or merely busier?
SELECT
    m.week,
    COUNT(DISTINCT m.mission_id) AS missions,
    ROUND(1.0 * SUM(m.status = 'completed') / COUNT(DISTINCT m.mission_id), 4)
        AS mission_success_rate,
    COUNT(i.incident_id) AS interventions,
    ROUND(1.0 * COUNT(i.incident_id) / COUNT(DISTINCT m.mission_id), 4)
        AS interventions_per_mission,
    ROUND(COALESCE(SUM(i.operator_minutes), 0), 1) AS operator_minutes
FROM missions m
LEFT JOIN interventions i ON i.mission_id = m.mission_id
GROUP BY m.week
ORDER BY m.week;
