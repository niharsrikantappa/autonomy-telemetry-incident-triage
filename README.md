# Autonomy Telemetry and Incident Triage Analyzer

An autonomy operations analytics project that turns robot mission and intervention logs into deployment KPIs, failure Pareto analysis, hotspot detection, repeat-failure clusters, incident severity, intervention economics, and prioritized corrective actions.

The analysis is designed around a practical deployment question: which failures create the most operator burden and mission damage, who owns the fix, and what should be corrected before a deployment expands?

## Portfolio sequence

1. [Autonomous Site Inspection Deployment Simulator](https://github.com/niharsrikantappa/autonomous-site-inspection-simulator): how autonomy missions fail and recover.
2. [90-Day Autonomous Inspection Pilot Plan](https://github.com/niharsrikantappa/autonomous-inspection-pilot-plan): how to deploy with a customer.
3. **Autonomy Telemetry and Incident Triage Analyzer:** how to diagnose operations and decide what to fix first.

## Scope

- The dataset is deterministic synthetic telemetry generated with seed 42.
- It is not customer data or real robot telemetry.
- Injected patterns are documented in the generator so the findings can be audited.
- The project demonstrates deployment analytics, SQL, Python, incident triage, stakeholder reporting, and corrective-action prioritization.

## Headline results from the executed pipeline

| Metric | Result |
|---|---:|
| Scheduled missions | 720 |
| Completed / partial / aborted | 597 / 104 / 19 |
| Mission success | 82.9% |
| Checkpoint completion | 96.7% |
| Interventions | 398 |
| Interventions per mission | 0.553 |
| Interventions per operating hour | 0.551 |
| Auto-recovery rate | 45.2% |
| Mean restore time | 14.7 minutes |
| Operator minutes | 3,627.3 |
| Operator minutes per completed inspection | 6.1 |
| Cost per completed inspection | $26.27 |
| Findings acted on | 1,448 of 2,469 (58.6%) |

Cost uses explicit planning assumptions: $45 loaded operator cost per hour and $18 platform allocation per scheduled mission.

## Key findings

- **Environment change was the largest failure category:** 128 interventions, 32.2% of the total, with 1,528.5 operator minutes.
- **Alpha Construction CP-07 localization improved after the week-9 fix:** 36 incidents across 80 North Route missions in weeks 1-8 (45.0% per mission), then 1 across 40 missions in weeks 9-12 (2.5% per mission).
- **Blockages concentrated at shift change:** environment/customer-process blockages per mission were 0.310 at 06:00, 0.073 at 10:00, and 0.343 at 14:00. That points to staging discipline and route-clearance ownership before planner tuning.
- **Bravo Industrial CP-12 is a connectivity repeat cluster:** 33 total incidents, with 9 in the densest 14-day window.
- **Charlie Logistics CP-04 is a planning repeat cluster:** 18 total incidents, with 8 in the densest 14-day window.
- **Severity mix:** SEV 2: 114; SEV 3: 243; SEV 4: 41. No SEV 1 safety events occurred in this synthetic run.

## Architecture

```text
src/generate_data.py
    -> data/missions.csv
    -> data/interventions.csv

src/analyze.py
    -> data/telemetry.db (SQLite)
    -> sql/*.sql executed against the database
    -> reports/summary.json
    -> reports/findings-report.md
    -> media/*.png
    -> dashboard.html
    -> Autonomy_Telemetry_Incident_Triage_Analyzer.pdf

src/triage.py
    -> failure classification
    -> severity assignment
    -> KPI math
    -> Pareto analysis
    -> rolling repeat-failure detection
```

## How to run

Requirements: Python 3.10+ and matplotlib. SQLite is included with Python.

```bash
cd autonomy-telemetry-incident-triage
python3 src/run_all.py
python3 -m unittest discover -s tests -v
```

Open `dashboard.html` in a browser for the visual summary.

Useful individual steps:

```bash
python3 src/generate_data.py
python3 src/analyze.py
sqlite3 data/telemetry.db < sql/02_kpis.sql
sqlite3 data/telemetry.db < sql/03_failure_pareto.sql
sqlite3 data/telemetry.db < sql/04_repeat_failures_economics.sql
```

## Project layout

- `src/generate_data.py`: deterministic synthetic data generator with documented injected patterns
- `src/triage.py`: classification, severity, KPI, Pareto, and repeat-failure logic
- `src/analyze.py`: SQLite build, SQL execution, charts, dashboard, report, and PDF generation
- `src/run_all.py`: full pipeline runner
- `sql/01_schema.sql`: database schema and indexes
- `sql/02_kpis.sql`: headline KPIs and weekly trend
- `sql/03_failure_pareto.sql`: Pareto, hotspots, and shift-change analysis
- `sql/04_repeat_failures_economics.sql`: repeat clusters, economics, and site comparison
- `data/missions.csv`: synthetic mission log
- `data/interventions.csv`: synthetic intervention log
- `data/telemetry.db`: generated SQLite database
- `dashboard.html`: standalone visual dashboard with embedded charts
- `reports/findings-report.md`: written findings and weekly operating review summary
- `reports/summary.json`: machine-readable analysis output
- `media/`: Pareto, weekly trend, hotspot, and operator-burden charts
- `docs/data-dictionary.md`: field definitions and cost assumptions
- `docs/triage-rules.md`: classification, severity, repeat-failure, and expansion-gate rules
- `tests/test_triage.py`: unit tests for KPI math, classification, severity, Pareto, and repeat detection
- `Autonomy_Telemetry_Incident_Triage_Analyzer.pdf`: one-page summary

## Interview talking points

**60-second explanation**

> I built an autonomy telemetry analyzer to connect deployment reliability with operational decision-making. It generates 720 missions and 398 interventions across three sites, loads them into SQLite, and uses SQL and Python to calculate mission success, checkpoint completion, interventions per mission and per operating hour, recovery rate, restore time, operator burden, and cost per completed inspection. The important part is triage: separating perception, localization, planning, connectivity, hardware, environment-change, and customer-process failures so each corrective action goes to the right owner. The analysis found a localization hotspot that improved after a fix, blockages concentrated at shift change, and a connectivity dead zone. That is how I would decide what engineering, field operations, and the customer should fix first before expanding a deployment.

**Questions this project helps answer**

- How do you define autonomy deployment success?
- How do you separate perception, localization, planning, and site-process failures?
- When is an intervention rate good enough to expand?
- How do operator minutes affect deployment economics?
- How do you run a weekly customer operating review?
- How do you prove a fix worked rather than assume it worked?

## Limitations

- Synthetic patterns demonstrate method, not real-world prevalence.
- No raw sensor, map, localization-confidence, or robot-state data.
- Repeat clusters identify investigation targets; they do not prove root cause.
- Corrective-action savings are planning estimates until validated after implementation.
- Cost model excludes robot capital, parts, customer labor, and broader support overhead beyond the stated platform allocation.
## Generated visual assets

Charts and the one-page PDF are generated by the analysis pipeline. Run the documented pipeline command to recreate them locally; the HTML dashboard embeds the chart images.
