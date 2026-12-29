# Autonomy Telemetry and Incident Triage Findings

**Author:** Nihar Srikantappa  
**Dataset:** Deterministic synthetic telemetry, 12 weeks, three sites  
**Honest scope:** Portfolio analysis of synthetic data. Not FieldAI or customer telemetry, and not a claim of robotics engineering experience.

## Executive summary

Across 720 scheduled missions, mission success was 82.9%, checkpoint completion was 96.7%, and the system recorded 398 interventions (0.553 per mission; 0.551 per operating hour). Auto-recovery handled 45.2% of interventions. Mean restore time was 14.7 minutes.

Operator burden totaled 3627.3 minutes, or 6.1 operator minutes per completed inspection. Using explicit planning assumptions of $45 loaded operator cost per hour and $18 platform allocation per scheduled mission, cost per completed inspection was $26.27.

The main TPM lesson is that the intervention rate alone does not tell the team what to fix. The Pareto, hotspot, repeat-cluster, and shift-pattern views separate autonomy engineering work from site operations, connectivity, and customer-process work.

## Key findings

1. **Failure Pareto:** The top categories were environment change (128, 32.2%), localization (60, 15.1%), connectivity (58, 14.6%). Corrective-action priority should follow burden and mission damage, not category count alone.
2. **Localization hotspot improved after the fix:** Alpha Construction CP-07 localization incidents were 36 across 80 North Route missions in weeks 1-8 (45.0% per mission), then 1 across 40 missions in weeks 9-12 (2.5% per mission). This supports keeping the fix and monitoring for regression.
3. **Blockages follow shift change:** Environment/customer-process blockages per mission were 0.310 at 06:00, 0.073 at 10:00, and 0.343 at 14:00. That pattern points first to staging discipline and route-clearance ownership, not planner tuning.
4. **Connectivity is a site-infrastructure issue:** Bravo Industrial CP-12 appears in the hotspot and repeat-cluster analysis, so the first action is dead-zone remediation or store-and-forward policy rather than treating every timeout as an autonomy defect.
5. **Severity mix:** SEV 2: 114, SEV 3: 243, SEV 4: 41. Safety events remain a gate metric even when they are rare.
6. **Customer value signal:** 2469 findings were generated and 1448 were acted on (58.6%). A deployment review should track this alongside robot reliability so technical success does not hide weak workflow adoption.

## Repeat-failure clusters

- Alpha Construction / North Route / CP-07 / localization: 13 incidents in densest 14-day window, 37 total, owner Autonomy engineering.
- Bravo Industrial / South Route / CP-12 / connectivity: 9 incidents in densest 14-day window, 33 total, owner Field operations / IT.
- Charlie Logistics / East Route / CP-04 / planning: 8 incidents in densest 14-day window, 18 total, owner Autonomy engineering.
- Alpha Construction / North Route / CP-03 / environment change: 6 incidents in densest 14-day window, 10 total, owner Customer site operations.

## Prioritized corrective actions

1. **Alpha Construction / North Route / CP-07 — localization**: Validate map/features and pose-confidence thresholds at the hotspot; add relocalization trigger and acceptance retest. Owner: Autonomy engineering. Observed burden: 37 incidents and 156.9 operator minutes. Planning estimate: 20.4 incidents and 86.3 operator minutes avoided per 12 weeks.
2. **Bravo Industrial / South Route / CP-12 — connectivity**: Survey dead zone, add access point or store-and-forward rule, and alert on upload latency. Owner: Field operations / IT. Observed burden: 33 incidents and 151.3 operator minutes. Planning estimate: 19.8 incidents and 90.8 operator minutes avoided per 12 weeks.
3. **Charlie Logistics / East Route / CP-04 — planning**: Review doorway geometry, inflation/controller settings, and oscillation recovery; rerun narrow-passage acceptance test. Owner: Autonomy engineering. Observed burden: 18 incidents and 45.3 operator minutes. Planning estimate: 8.1 incidents and 20.4 operator minutes avoided per 12 weeks.
4. **Charlie Logistics / East Route / CP-08 — environment change**: Create shift-change route-clearance ownership, staging exclusion zone, and pre-mission route check. Owner: Customer site operations. Observed burden: 11 incidents and 141.7 operator minutes. Planning estimate: 5.5 incidents and 70.8 operator minutes avoided per 12 weeks.
5. **Charlie Logistics / Dock Route / CP-08 — environment change**: Create shift-change route-clearance ownership, staging exclusion zone, and pre-mission route check. Owner: Customer site operations. Observed burden: 12 incidents and 150.6 operator minutes. Planning estimate: 6.0 incidents and 75.3 operator minutes avoided per 12 weeks.
6. **Charlie Logistics / Dock Route / CP-03 — environment change**: Create shift-change route-clearance ownership, staging exclusion zone, and pre-mission route check. Owner: Customer site operations. Observed burden: 10 incidents and 95.9 operator minutes. Planning estimate: 5.0 incidents and 48.0 operator minutes avoided per 12 weeks.

Impact ranking uses observed incident count, operator minutes, mission-damaging incidents, and high-severity incidents. Expected reduction percentages are planning estimates for prioritization, not measured outcomes.

## Weekly customer operating review summary

Latest week (week 12): 60 missions, 91.7% mission success, 97.7% checkpoint completion, 28 interventions, 0.467 interventions per mission, and 248.9 operator minutes.

Recommended customer discussion:

- Confirm whether CP-07 localization improvement is holding and whether the same validation should be applied to other feature-poor checkpoints.
- Assign named site owners for shift-change route clearance at 06:00 and 14:00.
- Decide whether Bravo CP-12 gets infrastructure remediation, a route change, or an explicit store-and-forward operating rule.
- Review top repeat clusters and confirm owners and due dates.
- Agree the intervention ceiling and operator-minute budget required before expanding operating hours or adding a site.

## Limitations

- Synthetic data with injected patterns; patterns demonstrate analysis method, not real-world prevalence.
- No raw sensor, map, localization-confidence, or robot-state data.
- Cost model uses stated planning assumptions and excludes capital, maintenance parts, customer labor, and support overhead beyond the platform allocation.
- Repeat-cluster detection identifies where to investigate; it does not prove root cause.
- Expected corrective-action savings require validation after implementation.
