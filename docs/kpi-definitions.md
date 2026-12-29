# KPI Definitions

| KPI | Numerator | Denominator | Notes |
|---|---|---|---|
| Completion rate | Completed missions | Scheduled missions | Partial/aborted are not completed |
| SLA attainment | Missions completed by deadline | Scheduled missions | Priority deadline 70 min; routine 120 min |
| Checkpoint completion | Checkpoints completed | Checkpoints scheduled | Measures partial value |
| Incidents/task | Detected incidents | Scheduled missions | Includes auto-recovered incidents |
| Interventions/task | Incidents requiring operator | Scheduled missions | Primary staffing burden rate |
| Interventions/operating hour | Operator interventions | Sum operating minutes / 60 | Excludes queue/dispatch delay |
| Auto-recovery rate | Auto-recovered incidents | All incidents | Operator minutes must be zero |
| Restore time | Incident detection to recovery complete | Incident | Report mean, median, p90 due skew |
| Operator min/completed | Total operator minutes | Completed missions | Burden per useful inspection |
| Cost/completed | Operator cost + platform allocation | Completed missions | $48/h and $6/scheduled mission assumptions |
| Fleet utilization | Operating hours | Available fleet-hours | 20 robots × 18 weeks × 5 days × 12 h |
| Findings action rate | Findings acted on | Findings generated | Customer workflow value signal |
| Hotspot rate | Category incidents at checkpoint | Checkpoint visits | Exposure-adjusted; BH FDR screen |

Every headline rate should be reported with its denominator and interval.
Wilson intervals are used for proportions; mission-cluster bootstrap intervals
are used for ratio KPIs that combine mission and incident quantities.
