DROP TABLE IF EXISTS interventions;
DROP TABLE IF EXISTS missions;

CREATE TABLE missions (
    mission_id TEXT PRIMARY KEY,
    site TEXT NOT NULL,
    route TEXT NOT NULL,
    robot_id TEXT NOT NULL,
    scheduled_start TEXT NOT NULL,
    week INTEGER NOT NULL,
    shift_start_hour INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('completed', 'partial', 'aborted')),
    checkpoints_scheduled INTEGER NOT NULL,
    checkpoints_completed INTEGER NOT NULL,
    duration_minutes REAL NOT NULL,
    data_latency_minutes REAL NOT NULL,
    findings INTEGER NOT NULL,
    findings_acted_on INTEGER NOT NULL
);

CREATE TABLE interventions (
    incident_id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL REFERENCES missions(mission_id),
    timestamp TEXT NOT NULL,
    site TEXT NOT NULL,
    route TEXT NOT NULL,
    checkpoint TEXT NOT NULL,
    robot_id TEXT NOT NULL,
    symptom_code TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    safety_event TEXT NOT NULL,
    auto_recovered TEXT NOT NULL,
    operator_minutes REAL NOT NULL,
    restore_minutes REAL NOT NULL,
    mission_impact TEXT NOT NULL
);

CREATE INDEX idx_missions_site_week ON missions(site, week);
CREATE INDEX idx_interventions_category ON interventions(category);
CREATE INDEX idx_interventions_hotspot ON interventions(site, route, checkpoint, category);
CREATE INDEX idx_interventions_mission ON interventions(mission_id);
