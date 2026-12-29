# Autonomy Telemetry and Incident Triage Analyzer

Decision-grade autonomy operations analytics that turns mission, incident, and event telemetry into deployment KPIs, exposure-adjusted hotspots, fix validation, intervention-risk scoring, and a prioritized corrective-action backlog.

**V2 headline:** 12,600 missions across five sites, 15 zones, and 20 robots over 18 weeks; 4,182 incidents; 1,820 operator interventions; and 58,764 lifecycle/state telemetry events.

![Operator-burden Pareto](media/failure_pareto.png)

## Executive results

| Metric | Result |
|---|---:|
| Completion | 93.9% |
| SLA attainment | 91.0% |
| Checkpoint completion | 98.2% |
| Incidents / task | 0.332 |
| Operator interventions / task | 0.144 |
| Interventions / operating hour | 0.182 |
| Auto-recovery | 56.5% |
| Median / p90 restore time | 6.1 / 33.0 min |
| Operator minutes / completed inspection | 2.60 |
| Cost / completed inspection | $8.47 |
| Fleet utilization | 46.4% |
| Findings acted on | 29,166 of 50,165 (58.1%) |

Cost uses explicit planning assumptions: $48 loaded operator cost per hour and $6 platform allocation per scheduled mission. Intervals and denominators are in the findings report.

## Key findings

- **Site operations dominate burden.** Environment change and customer process account for 76.9% of operator minutes, even though several autonomy categories generate frequent but mostly auto-recovered incidents.
- **Shift change is the operating fault line.** Environment/customer blockages affected 21.1% of shift-change missions versus 6.7% at mid shift (relative risk 3.15).
- **Fix validation works when denominators are explicit.** Harbor CP-07 localization fell from 19.3% to 4.4% incidents per North Deck mission after week 9. Summit CP-12 connectivity fell from 16.6% to 6.7% after remediation, with residual risk still open.
- **Priority SLA needs protection.** Priority missions attained SLA at 80.8% versus 93.8% for routine missions.
- **Early warning is useful but modest.** A pre-dispatch logistic score achieved temporal-test AUC 0.597; the highest-risk decile had 1.40x the base intervention rate. It is a staffing/readiness triage aid, not production ML.

![Fix validation](media/fix_validation.png)

![Risk model performance](media/risk_model.png)

## Top corrective actions

| Rank | Action | Scope | Owner | Expected operator min/week saved (low/base/high) | Effort | Evidence |
|---:|---|---|---|---:|---|---|
| 1 | Shift-change route-clearance program | Fleet-wide, 06:00 and 14:00 | Customer site operations + deployment TPM | 218.4 / 397.0 / 536.0 | Medium | confirmed comparison |
| 2 | Customer access readiness system | Fleet-wide | Customer site operations | 113.4 / 206.1 / 278.2 | Low-Medium | confirmed pareto |
| 3 | Priority dispatch and dock-congestion control | Priority missions and congested docks | Deployment operations | 14.2 / 25.8 / 34.8 | Low-Medium | confirmed pareto |
| 4 | Hardware preventive-maintenance and field-swap program | Fleet-wide robot cohort | Field operations | 21.5 / 39.1 / 52.7 | Medium | confirmed pareto |
| 5 | Northgate Warehouse Outbound CP-10 traffic congestion fix | Northgate Warehouse / Outbound / CP-10 | Deployment operations | 4.7 / 8.5 / 11.5 | Low-Medium | confirmed screen |
| 6 | Degraded-battery cohort intervention | Robots with battery health below 85% | Field operations | 4.9 / 8.9 / 12.0 | Low-Medium | cohort signal |

Expected savings are planning estimates with sensitivity ranges in the backlog. Systemic programs overlap hotspot fixes, so savings are not additive.

![Corrective-action backlog](media/action_backlog.png)

## Portfolio sequence

1. [Autonomous Site Inspection Deployment Simulator](https://github.com/niharsrikantappa/autonomous-site-inspection-simulator): how autonomy missions fail, recover, and scale across a fleet.
2. [90-Day Autonomous Inspection Pilot Plan](https://github.com/niharsrikantappa/autonomous-inspection-pilot-plan): how to deploy with a customer.
3. **Autonomy Telemetry and Incident Triage Analyzer:** how to diagnose operations and decide what to fix first.

## Architecture

```text
src/generate_data.py
  -> data/missions.csv              (12,600 mission/task records)
  -> data/interventions.csv         (incident-level records; intervention flag explicit)
  -> data/telemetry_events.csv      (lifecycle/state events)
  -> data/ground_truth.json         (audit only; not used by analysis)

src/analyze.py + src/analytics.py + src/triage.py
  -> data/telemetry.db              (SQLite)
  -> sql/*.sql                      (KPIs, Pareto, hotspots, economics, fix validation)
  -> reports/summary.json
  -> reports/findings-report.md
  -> reports/corrective-action-backlog.md
  -> reports/hotspot_scan.csv
  -> media/*.png
  -> dashboard.html
  -> Autonomy_Telemetry_Incident_Triage_Analyzer.pdf
```

## Run

Requirements: Python 3.10+, NumPy, and matplotlib. SQLite is included with Python.

```bash
python3 src/run_all.py
python3 -m unittest discover -s tests -v
```

Open `dashboard.html` for the standalone executive dashboard.

## Scope and limitations

- Deterministic synthetic telemetry with documented injected patterns; not customer or production robot data.
- Event records are lifecycle/state telemetry, not raw LiDAR, camera, SLAM, map, or motor-control data.
- Hotspots use checkpoint-visit exposure, expected counts, and Benjamini-Hochberg FDR; they identify investigation targets, not proven root causes.
- Software-version cohorts are staggered and calendar-confounded, so version effects are exploratory.
- Risk scoring uses only pre-dispatch features and temporal validation; it is an interpretable triage scorecard, not a causal or production ML system.
- Corrective-action savings require validation after implementation.

## Documentation

- [Findings report](reports/findings-report.md)
- [Corrective-action backlog](reports/corrective-action-backlog.md)
- [Data dictionary](docs/data-dictionary.md)
- [Telemetry schema and event taxonomy](docs/telemetry-schema.md)
- [KPI definitions](docs/kpi-definitions.md)
- [Triage rules](docs/triage-rules.md)
- [Methods and statistical notes](docs/methods.md)
- [Ground truth and synthetic design](docs/ground-truth.md)
