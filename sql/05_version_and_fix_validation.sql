-- Pre-specified Harbor CP-07 fix validation.
SELECT CASE WHEN m.week<=9 THEN 'weeks_1_9' ELSE 'weeks_10_18' END AS period,
 COUNT(DISTINCT m.mission_id) AS north_deck_missions,
 SUM(i.checkpoint='CP-07' AND i.category='localization') AS cp07_localization_incidents,
 ROUND(1.0*SUM(i.checkpoint='CP-07' AND i.category='localization')/COUNT(DISTINCT m.mission_id),4) AS incidents_per_mission
FROM missions m LEFT JOIN incidents i ON i.mission_id=m.mission_id
WHERE m.site='Harbor Construction' AND m.zone='North Deck'
GROUP BY period ORDER BY period;

-- Summit CP-12 network remediation validation.
SELECT CASE WHEN m.week<=11 THEN 'weeks_1_11' ELSE 'weeks_12_18' END AS period,
 COUNT(DISTINCT m.mission_id) AS utilities_missions,
 SUM(i.checkpoint='CP-12' AND i.category='connectivity') AS cp12_connectivity_incidents,
 ROUND(1.0*SUM(i.checkpoint='CP-12' AND i.category='connectivity')/COUNT(DISTINCT m.mission_id),4) AS incidents_per_mission
FROM missions m LEFT JOIN incidents i ON i.mission_id=m.mission_id
WHERE m.site='Summit Industrial' AND m.zone='Utilities'
GROUP BY period ORDER BY period;

-- Category rates by software version. Staggered rollout: exploratory, calendar-confounded.
SELECT m.software_version, i.category, COUNT(DISTINCT m.mission_id) AS missions,
 COUNT(i.incident_id) AS incidents,
 ROUND(1.0*COUNT(i.incident_id)/COUNT(DISTINCT m.mission_id),4) AS incidents_per_mission
FROM missions m LEFT JOIN incidents i ON i.mission_id=m.mission_id
GROUP BY m.software_version,i.category
ORDER BY m.software_version,incidents_per_mission DESC;
