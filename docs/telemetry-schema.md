# Telemetry Schema and Event Taxonomy

## Tables

- `missions`: scheduled inspection tasks, pre-dispatch context, lifecycle
  timestamps, SLA, checkpoint outcome, burden, and customer-value findings.
- `incidents`: detected failures/exceptions, category, severity, recovery,
  escalation, operator burden, restore time, and mission impact.
- `telemetry_events`: timestamped lifecycle and robot-state transitions.

SQLite schema and indexes are in `sql/01_schema.sql`.

## Event types

| Event type | Meaning | Typical robot state |
|---|---|---|
| `mission_scheduled` | Task enters queue | `queued` |
| `mission_dispatched` | Robot assigned and starts | `navigating` |
| `state_snapshot` | Mid-mission context snapshot | `inspecting` |
| `incident_detected` | Failure/exception detected | `recovering` or `awaiting_operator` |
| `auto_recovered` | Recovery completed without operator | `navigating` |
| `operator_intervention_complete` | Operator-assisted recovery completed | `navigating` or `returning` |
| `mission_finished` | Mission reaches terminal outcome | `docked` or `returned_for_review` |

## Failure categories

`localization`, `perception`, `planning`, `connectivity`, `hardware`,
`environment_change`, `customer_process`, `traffic_congestion`, and
`battery_power`. Symptom-to-category mapping lives in `src/triage.py` so the
taxonomy is testable and versioned with the analysis.

## Real-pilot replacement

In a real deployment, replace synthetic generation with immutable event
ingestion, schema validation, clock synchronization, robot/site master data,
software/config versions, map versions, operator action logs, and customer
readiness records. Preserve raw events separately from derived KPI tables.
