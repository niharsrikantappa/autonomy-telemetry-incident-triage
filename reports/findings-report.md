# Autonomy Telemetry and Incident Triage Findings (v2)

**Author:** Nihar Srikantappa  
**Dataset:** Deterministic synthetic operations telemetry, 18 weeks, five sites, 15 zones, 20 robots
**Scale:** 12,600 missions, 4,182 incidents, 1,820 operator interventions, 58,764 telemetry events
**Scope:** Synthetic data for deployment analytics. Not customer or production robot telemetry.

## Executive decision summary

Completion was 93.9% (Wilson 95% CI 93.5% to 94.3%) and SLA attainment was 91.0% (90.5% to 91.5%). The fleet recorded 0.144 operator interventions per task and 0.182 per operating hour. Auto-recovery handled 56.5% of incidents. Operator burden was 2.60 minutes per completed inspection; cost was $8.47 per completed inspection under explicit assumptions of $48/hour loaded operator cost and $6 platform allocation per scheduled mission.

The central finding is operational, not purely algorithmic: environment change and customer process together account for 76.9% of operator burden. Expansion should therefore be gated on site readiness and shift-change route clearance as much as autonomy software quality.

## Headline KPIs and uncertainty

| KPI | Estimate | 95% interval |
|---|---:|---:|
| Completion | 93.9% | 93.5% to 94.3% (mission bootstrap) |
| SLA attainment | 91.0% | 90.5% to 91.5% (mission bootstrap) |
| Checkpoint completion | 98.2% | 98.1% to 98.4% |
| Interventions/task | 0.144 | 0.138 to 0.152 |
| Interventions/operating hour | 0.182 | 0.174 to 0.190 |
| Operator min/completed | 2.60 | 2.46 to 2.75 |
| Cost/completed | $8.47 | $8.33 to $8.61 |
| Auto-recovery | 56.5% | 55.0% to 58.0% (Wilson) |
| Fleet utilization | 46.4% | Denominator: 21,600 available fleet-hours |

Restore time is skewed: mean 12.6 minutes, median 6.1, p90 33.0. For incidents requiring an operator, mean restore was 23.8 minutes and median 22.4.

## What is driving burden?

- **environment change:** 1,277 incidents, 12,750.8 operator minutes (41.5% of burden), 47.0% auto-recovery. Owner: Customer site operations.
- **customer process:** 913 incidents, 10,910.8 operator minutes (35.5% of burden), 31.7% auto-recovery. Owner: Customer site operations.
- **hardware:** 80 incidents, 1,849.8 operator minutes (6.0% of burden), 27.5% auto-recovery. Owner: Field operations.
- **traffic congestion:** 498 incidents, 1,288.7 operator minutes (4.2% of burden), 74.7% auto-recovery. Owner: Deployment operations.
- **planning:** 325 incidents, 1,003.3 operator minutes (3.3% of burden), 74.8% auto-recovery. Owner: Autonomy engineering.
- **localization:** 308 incidents, 939.6 operator minutes (3.1% of burden), 73.7% auto-recovery. Owner: Autonomy engineering.
- **battery power:** 99 incidents, 911.6 operator minutes (3.0% of burden), 42.4% auto-recovery. Owner: Field operations.
- **perception:** 298 incidents, 656.8 operator minutes (2.1% of burden), 81.2% auto-recovery. Owner: Autonomy engineering.
- **connectivity:** 384 incidents, 439.5 operator minutes (1.4% of burden), 84.6% auto-recovery. Owner: Field operations / IT.

Incident count alone would misrank the work. Connectivity and perception generate many incidents but mostly auto-recover; environment, customer-process, and hardware incidents consume disproportionate operator time.

## Confirmed patterns and effect sizes

- **Shift-change blockages:** 21.1% of shift-change missions had an environment/customer blockage versus 6.7% at mid shift, a difference of +14.4 pp (95% CI +13.3 pp to +15.6 pp; relative risk 3.15).
- **Harbor CP-07 localization fix:** incident rate fell from 19.3% per North Deck mission in weeks 1-9 to 4.4% in weeks 10-18 (-14.9 pp; 95% CI -19.0 pp to -10.8 pp; relative risk 0.23). The exploratory changepoint scan also selected the split after week 9, but confirmation uses the pre-specified week-10 comparison.
- **Summit CP-12 connectivity remediation:** rate fell from 16.6% to 6.7% per Utilities mission (-9.9 pp; relative risk 0.40). Residual risk remains high enough to keep infrastructure remediation open.
- **Priority SLA:** priority missions attained SLA at 80.8% versus 93.8% for routine missions. Priority work needs dispatch protection, not merely a tighter deadline.
- **Software cohorts are exploratory:** staggered rollout confounds version with calendar time and site mix. Version comparisons should not be read as causal release effects without a controlled rollout or difference-in-differences design.

## Hotspot screen

The scan tested site/zone/checkpoint/category cells with at least 80 checkpoint visits and eight incidents. Expected counts use fleet-wide category rate per checkpoint visit; Benjamini-Hochberg q-values control false discovery across the screen. 7 cells met q < 0.05 and observed/expected ratio at least 1.5.

- **Northgate Warehouse / Outbound / CP-10 / traffic congestion:** 79 incidents vs 2.6 expected (30.4x), 382.5 operator minutes, q=2.7e-15.
- **Harbor Construction / North Deck / CP-07 / localization:** 107 incidents vs 1.9 expected (57.1x), 375.0 operator minutes, q=0.
- **Harbor Construction / North Deck / CP-12 / environment change:** 19 incidents vs 7.6 expected (2.5x), 203.5 operator minutes, q=0.0053.
- **Summit Industrial / Utilities / CP-12 / connectivity:** 103 incidents vs 2.1 expected (49.8x), 184.0 operator minutes, q=0.
- **Cedar Logistics / Sortation / CP-04 / planning:** 66 incidents vs 1.7 expected (38.2x), 88.7 operator minutes, q=0.
- **Northgate Warehouse / Outbound / CP-04 / traffic congestion:** 11 incidents vs 2.7 expected (4.1x), 33.9 operator minutes, q=0.0021.
- **Mesa Energy / Storage / CP-03 / perception:** 8 incidents vs 1.6 expected (5.1x), 15.4 operator minutes, q=0.0039.

Exploratory cells remain in `reports/hotspot_scan.csv`; they are investigation leads, not confirmed defects.

## Early-warning risk score

An interpretable logistic model predicts whether a mission will require operator intervention using only pre-dispatch features. Training used weeks 1-12 (8,400 missions); temporal testing used weeks 13-18 (4,200). Test AUC was 0.597, Brier score 0.113 versus 0.114 for the train base-rate forecast. At the train top-20% risk threshold, precision was 16.4%, recall 32.1%, and specificity 75.3%. The highest-risk decile had a 18.3% observed intervention rate, 1.40x the test base rate, and captured 14.0% of interventions.

Use the score to pre-position operator coverage, stagger dispatch, or run readiness checks. Do not use it as a causal explanation or production ML claim. Leakage controls exclude status, SLA, duration, incident counts, operator minutes, traffic delay, end battery, and findings.

## Corrective-action backlog

| Rank | Action | Scope | Owner | Expected operator min/week saved (low/base/high) | Effort | Evidence |
|---:|---|---|---|---:|---|---|
| 1 | Shift-change route-clearance program | Fleet-wide, 06:00 and 14:00 | Customer site operations + deployment TPM | 218.4 / 397.0 / 536.0 | Medium | confirmed comparison |
| 2 | Customer access readiness system | Fleet-wide | Customer site operations | 113.4 / 206.1 / 278.2 | Low-Medium | confirmed pareto |
| 3 | Priority dispatch and dock-congestion control | Priority missions and congested docks | Deployment operations | 14.2 / 25.8 / 34.8 | Low-Medium | confirmed pareto |
| 4 | Hardware preventive-maintenance and field-swap program | Fleet-wide robot cohort | Field operations | 21.5 / 39.1 / 52.7 | Medium | confirmed pareto |
| 5 | Northgate Warehouse Outbound CP-10 traffic congestion fix | Northgate Warehouse / Outbound / CP-10 | Deployment operations | 4.7 / 8.5 / 11.5 | Low-Medium | confirmed screen |
| 6 | Degraded-battery cohort intervention | Robots with battery health below 85% | Field operations | 4.9 / 8.9 / 12.0 | Low-Medium | cohort signal |
| 7 | Harbor Construction North Deck CP-07 localization fix | Harbor Construction / North Deck / CP-07 | Autonomy engineering | 6.3 / 11.5 / 15.5 | Medium | confirmed screen |
| 8 | Summit Industrial Utilities CP-12 connectivity fix | Summit Industrial / Utilities / CP-12 | Field operations / IT | 2.9 / 5.3 / 7.2 | Medium | confirmed screen |
| 9 | Harbor Construction North Deck CP-12 environment change fix | Harbor Construction / North Deck / CP-12 | Customer site operations | 2.8 / 5.1 / 6.9 | Medium | confirmed screen |
| 10 | Cedar Logistics Sortation CP-04 planning fix | Cedar Logistics / Sortation / CP-04 | Autonomy engineering | 1.2 / 2.2 / 3.0 | Medium | confirmed screen |

Savings are planning estimates with low/base/high sensitivity. Systemic programs and hotspot fixes overlap, so savings are not additive. Each action requires a pre-registered validation window with exposure denominators, operator minutes, completion, SLA, and safety checks.

## Expansion gate recommendation

Do not expand solely because completion exceeds a threshold. Require four consecutive weeks with: intervention rate and operator minutes inside the staffing budget; no unresolved SEV 1 pattern; confirmed hotspots owned with validation dates; priority SLA protected during shift change; and site-readiness compliance measured directly. The current synthetic fleet is technically productive but operationally exposed at shift change and customer-access boundaries.

## Limitations

- Synthetic injected patterns demonstrate method, not real-world prevalence or customer ROI.
- Event telemetry is lifecycle/state level; no raw sensor, map, SLAM, or control data.
- Hotspot expected counts assume a fleet-wide category baseline and do not prove root cause.
- Software-version comparisons are calendar-confounded by staggered rollout.
- Risk model performance is temporal within the same synthetic generating process; site holdout AUC was 0.624 for Mesa Energy.
- Cost excludes robot capital, parts, customer labor, facilities, and support overhead beyond stated allocations.
