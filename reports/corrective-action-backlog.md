# Corrective-Action Backlog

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
| 11 | Northgate Warehouse Outbound CP-04 traffic congestion fix | Northgate Warehouse / Outbound / CP-04 | Deployment operations | 0.4 / 0.8 / 1.0 | Low-Medium | confirmed screen |
| 12 | Mesa Energy Storage CP-03 perception fix | Mesa Energy / Storage / CP-03 | Autonomy engineering | 0.2 / 0.3 / 0.4 | Medium | confirmed screen |

## Ranking method

Priority score = expected base operator minutes saved per week × evidence confidence ÷ effort units.
Effectiveness assumptions are explicit planning inputs. Low/base/high sensitivity uses 0.55x, 1.0x,
and 1.35x the base saving. Programs overlap hotspot fixes; do not sum savings across rows.

## Validation standard

For each action, pre-register the exposure denominator, baseline window, success threshold,
operator-minute budget, completion/SLA guardrails, and safety stop rule before implementation.
Report the after period with Wilson or bootstrap intervals and retain exploratory findings separately
from confirmed improvements.
