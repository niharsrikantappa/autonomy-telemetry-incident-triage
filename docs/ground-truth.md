# Synthetic Design and Ground Truth

The dataset is deterministic synthetic telemetry with seed 20261229:
18 weeks, five sites, three zones per site, four robots per site, and
28 missions per site per weekday, for 12,600 missions.

Injected patterns are recorded in `data/ground_truth.json` for audit. The
analysis pipeline does not read that file. Patterns include a localization
hotspot with a week-10 fix, shift-change blockages, a connectivity dead zone
with partial remediation, narrow-door planning oscillation, dock congestion,
low-light/dust perception risk, degraded-battery robots, staggered software
rollout, and interacting demand/network/battery/activity risk.

These patterns demonstrate whether the analytics recover known structure.
They do not estimate real-world prevalence, customer ROI, or production
readiness. A real pilot should replace every generating assumption with
site-specific demand, incident, recovery, staffing, and cost data.
