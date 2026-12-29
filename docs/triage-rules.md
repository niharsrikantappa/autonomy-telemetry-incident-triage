# Incident Triage Rules

## Classification principle

Separate the failure domain before assigning work. A blocked route, a localization failure, and a connectivity timeout may all appear as "robot stopped," but they have different owners and fixes.

| Category | Example symptoms | Default owner |
|---|---|---|
| Perception | object misclassified, obstacle not detected | Autonomy engineering |
| Localization | pose confidence drop, map match failure | Autonomy engineering |
| Planning | path oscillation, no valid path | Autonomy engineering |
| Connectivity | network timeout, telemetry upload delay | Field operations / IT |
| Hardware | motor fault, battery fault | Field operations |
| Environment change | materials blocking route, temporary barrier | Customer site operations |
| Customer process | gate locked, escort unavailable, checkpoint obstructed by work | Customer site operations |
| Unknown | unmapped symptom | TPM triage |

## Severity rules

- **SEV 1:** Safety or security event. Stop operation, notify safety lead and sponsor, preserve evidence, formal review before restart.
- **SEV 2:** Aborted mission, restoration at least 45 minutes, or repeat count at least 8 for the same hotspot/category. Same-day TPM attention and corrective action before expanding the operating envelope.
- **SEV 3:** Partial or delayed mission, restoration at least 10 minutes, or repeat count at least 4. Review in weekly operating meeting with owner and due date.
- **SEV 4:** Recovered with no material mission impact. Trend it; do not let low severity hide a repeat pattern.

## Repeat-failure rule

A repeat cluster is at least five incidents with the same site, route, checkpoint, and category inside a rolling 14-day window. The cluster is an investigation trigger, not proof of root cause.

## Corrective-action ranking

Actions are ranked by observed burden:

- incident count
- operator minutes
- mission-damaging incidents
- high-severity incidents

Expected reduction percentages are planning estimates. After implementation, the TPM should rerun the same KPI and hotspot views and compare pre/post rates before claiming improvement.

## Expansion gate questions

Before adding routes, hours, robots, or sites, ask:

1. Is intervention rate below the agreed ceiling?
2. Are repeat clusters owned and shrinking?
3. Is operator minutes per completed inspection compatible with staffing and margin?
4. Are safety and near-miss trends understood?
5. Is inspection data delivered fast enough and acted on by the customer?
6. Can support restore service without individual heroics?
