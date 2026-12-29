# Incident Triage Rules

## Classification principle

Classify by the operational system that must change, not only by the robot
symptom. A blocked route caused by staging is site operations work; a timeout
in a known dead zone is infrastructure work; repeated pose-confidence loss at
one checkpoint is localization/map work.

## Severity

- **SEV 1:** safety or security event.
- **SEV 2:** aborted mission or restore time at least 45 minutes.
- **SEV 3:** partial/delayed mission or restore time at least 10 minutes.

Repeat clusters are tracked separately so a frequent low-impact failure does
not automatically become high severity.
- **SEV 4:** recovered with no material mission impact.

Severity is a triage and escalation tool, not a substitute for safety review.

## Evidence labels

- **Confirmed screen:** exposure-adjusted hotspot with Benjamini-Hochberg
  q < 0.05 and observed/expected ratio at least 1.5.
- **Confirmed comparison:** pre-specified before/after or cohort comparison
  with effect size and interval.
- **Exploratory:** scan, subgroup, or staggered-rollout signal requiring a
  pre-registered validation window.

## Expansion gate

Expansion requires sustained intervention and operator-minute budgets,
priority SLA protection, named owners for confirmed hotspots, no unresolved
SEV 1 pattern, and direct measurement of site-readiness compliance.
