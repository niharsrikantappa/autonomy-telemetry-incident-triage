DROP TABLE IF EXISTS telemetry_events;
DROP TABLE IF EXISTS incidents;
DROP TABLE IF EXISTS missions;

CREATE TABLE missions (
    mission_id TEXT PRIMARY KEY,
    site TEXT,
    zone TEXT,
    route TEXT,
    primary_checkpoint TEXT,
    visited_checkpoints TEXT,
    robot_id TEXT,
    robot_age_months INTEGER,
    robot_health_score REAL,
    battery_health_pct REAL,
    software_version TEXT,
    scheduled_start TEXT,
    actual_start TEXT,
    finish_time TEXT,
    deadline TEXT,
    week INTEGER,
    weekday INTEGER,
    shift TEXT,
    shift_start_hour INTEGER,
    priority TEXT,
    demand_level REAL,
    site_activity REAL,
    congestion_forecast REAL,
    network_quality REAL,
    localization_quality REAL,
    lighting_quality REAL,
    dust_level REAL,
    battery_start_pct REAL,
    battery_end_pct REAL,
    queue_delay_minutes REAL,
    dispatch_delay_minutes REAL,
    traffic_delay_minutes REAL,
    route_distance_m REAL,
    status TEXT,
    sla_met TEXT,
    sla_minutes INTEGER,
    checkpoints_scheduled INTEGER,
    checkpoints_completed INTEGER,
    duration_minutes REAL,
    operating_minutes REAL,
    incident_count INTEGER,
    intervention_count INTEGER,
    intervention_required TEXT,
    operator_minutes REAL,
    data_latency_minutes REAL,
    findings INTEGER,
    findings_acted_on INTEGER
);

CREATE TABLE incidents (
    incident_id TEXT PRIMARY KEY,
    mission_id TEXT REFERENCES missions(mission_id),
    timestamp TEXT,
    site TEXT,
    zone TEXT,
    route TEXT,
    checkpoint TEXT,
    robot_id TEXT,
    software_version TEXT,
    week INTEGER,
    shift TEXT,
    symptom_code TEXT,
    category TEXT,
    severity TEXT,
    safety_event TEXT,
    auto_recovered TEXT,
    intervention_required TEXT,
    escalation_level TEXT,
    operator_minutes REAL,
    restore_minutes REAL,
    mission_impact TEXT,
    localization_quality REAL,
    network_quality REAL,
    battery_pct REAL
);

CREATE TABLE telemetry_events (
    event_id TEXT PRIMARY KEY,
    mission_id TEXT REFERENCES missions(mission_id),
    timestamp TEXT,
    site TEXT,
    zone TEXT,
    robot_id TEXT,
    event_type TEXT,
    robot_state TEXT,
    checkpoint TEXT,
    category TEXT,
    severity TEXT,
    battery_pct REAL,
    localization_quality REAL,
    network_quality REAL,
    details TEXT
);

CREATE INDEX idx_missions_site_zone_week ON missions(site, zone, week);
CREATE INDEX idx_missions_version ON missions(software_version);
CREATE INDEX idx_missions_robot ON missions(robot_id);
CREATE INDEX idx_incidents_category ON incidents(category);
CREATE INDEX idx_incidents_hotspot ON incidents(site, zone, checkpoint, category);
CREATE INDEX idx_incidents_mission ON incidents(mission_id);
CREATE INDEX idx_events_mission_time ON telemetry_events(mission_id, timestamp);
CREATE INDEX idx_events_type ON telemetry_events(event_type);
