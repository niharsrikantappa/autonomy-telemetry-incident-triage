#!/usr/bin/env python3
"""Generate deterministic synthetic autonomy telemetry.

Injected patterns (documented so findings can be audited):
1. Localization hotspot at Alpha Construction / North Route / CP-07 in
   weeks 1-8, improving after a week-9 configuration/map fix.
2. Blocked routes concentrated at shift-change starts (06:00 and 14:00).
3. Connectivity dead zone at Bravo Industrial / South Route / CP-12.
4. Planning oscillation at a narrow doorway, Charlie Logistics / East Route / CP-04.
5. Lower background rates of perception, hardware, and customer-process events.

This is synthetic portfolio data. It is not FieldAI or customer telemetry.
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from triage import assign_severity, classify_failure

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 42
START = date(2026, 10, 5)  # Monday
WEEKS = 12

SITES = {
    "Alpha Construction": ["North Route", "West Route"],
    "Bravo Industrial": ["South Route", "Yard Route"],
    "Charlie Logistics": ["East Route", "Dock Route"],
}
ROBOTS = ["R-01", "R-02", "R-03", "R-04", "R-05", "R-06"]
CHECKPOINTS = [f"CP-{i:02d}" for i in range(1, 13)]


def event(rng, *, symptom, checkpoint, auto_probability, operator_range,
          restore_range, impact_weights, safety_probability=0.0):
    auto = rng.random() < auto_probability
    operator = 0.0 if auto else round(rng.uniform(*operator_range), 1)
    restore = round(rng.uniform(*restore_range), 1)
    if auto:
        restore = round(min(restore, rng.uniform(1.0, 6.0)), 1)
    impact = rng.choices(
        ["none", "delayed", "partial", "aborted"],
        weights=impact_weights, k=1)[0]
    if auto and impact == "aborted":
        impact = "delayed"
    return {
        "symptom_code": symptom,
        "checkpoint": checkpoint,
        "auto_recovered": auto,
        "operator_minutes": operator,
        "restore_minutes": restore,
        "mission_impact": impact,
        "safety_event": rng.random() < safety_probability,
    }


def generate():
    rng = random.Random(SEED)
    missions = []
    interventions = []
    mission_seq = 0
    incident_seq = 0
    repeat_counts = {}

    for week in range(1, WEEKS + 1):
        for weekday in range(5):
            current_date = START + timedelta(days=(week - 1) * 7 + weekday)
            for site, routes in SITES.items():
                for route in routes:
                    for start_hour in (6, 10, 14):
                        # Two scheduled inspection windows per route per day,
                        # rotating which two, to keep volume realistic.
                        if (weekday + start_hour) % 3 == 0:
                            continue
                        mission_seq += 1
                        mission_id = f"M-{mission_seq:04d}"
                        start_dt = datetime.combine(current_date, time(start_hour, rng.choice([0, 10, 20])))
                        robot = ROBOTS[(mission_seq + week) % len(ROBOTS)]
                        events = []

                        # Pattern 1: localization hotspot, fixed in week 9.
                        if site == "Alpha Construction" and route == "North Route":
                            p = 0.40 if week <= 8 else 0.09
                            if rng.random() < p:
                                events.append(event(
                                    rng, symptom="pose_confidence_drop", checkpoint="CP-07",
                                    auto_probability=0.58, operator_range=(6, 18),
                                    restore_range=(5, 24), impact_weights=[25, 45, 27, 3]))

                        # Pattern 2: blocked route at shift change.
                        blocked_p = 0.24 if start_hour in (6, 14) else 0.05
                        if rng.random() < blocked_p:
                            events.append(event(
                                rng, symptom="route_blocked_materials",
                                checkpoint=rng.choice(["CP-03", "CP-05", "CP-08"]),
                                auto_probability=0.34, operator_range=(8, 28),
                                restore_range=(8, 42), impact_weights=[10, 42, 38, 10]))

                        # Pattern 3: connectivity dead zone.
                        if site == "Bravo Industrial" and route == "South Route":
                            if rng.random() < 0.30:
                                events.append(event(
                                    rng, symptom="network_timeout", checkpoint="CP-12",
                                    auto_probability=0.66, operator_range=(4, 14),
                                    restore_range=(4, 30), impact_weights=[38, 42, 18, 2]))

                        # Pattern 4: narrow-door planning oscillation.
                        if site == "Charlie Logistics" and route == "East Route":
                            if rng.random() < 0.14:
                                events.append(event(
                                    rng, symptom="path_oscillation", checkpoint="CP-04",
                                    auto_probability=0.72, operator_range=(5, 16),
                                    restore_range=(3, 18), impact_weights=[35, 45, 18, 2]))

                        # Background events.
                        background = [
                            (0.055, "object_misclassified", 0.62, (5, 15), (4, 18), [35, 42, 20, 3], 0.004),
                            (0.035, "map_match_failure", 0.55, (6, 18), (5, 22), [25, 45, 27, 3], 0.0),
                            (0.045, "no_valid_path", 0.48, (7, 20), (6, 28), [18, 40, 34, 8], 0.0),
                            (0.028, "motor_fault", 0.08, (18, 55), (25, 90), [0, 12, 38, 50], 0.0),
                            (0.045, "gate_locked", 0.05, (10, 30), (12, 45), [5, 35, 45, 15], 0.0),
                            (0.030, "telemetry_upload_delay", 0.78, (2, 8), (3, 20), [55, 35, 10, 0], 0.0),
                        ]
                        for p, symptom, auto_p, op_range, restore_range, weights, safety_p in background:
                            if rng.random() < p:
                                events.append(event(
                                    rng, symptom=symptom, checkpoint=rng.choice(CHECKPOINTS),
                                    auto_probability=auto_p, operator_range=op_range,
                                    restore_range=restore_range, impact_weights=weights,
                                    safety_probability=safety_p))

                        checkpoints_scheduled = 8
                        missed = 0
                        for e in events:
                            if e["mission_impact"] == "partial":
                                missed += 1
                            elif e["mission_impact"] == "aborted":
                                missed += rng.randint(2, 5)
                        checkpoints_completed = max(0, checkpoints_scheduled - missed)
                        if any(e["mission_impact"] == "aborted" for e in events):
                            status = "aborted"
                        elif checkpoints_completed < checkpoints_scheduled:
                            status = "partial"
                        else:
                            status = "completed"

                        restore_total = sum(e["restore_minutes"] for e in events)
                        duration = round(rng.uniform(42, 68) + restore_total * 0.55, 1)
                        connectivity_delay = sum(
                            e["restore_minutes"] for e in events
                            if classify_failure(e["symptom_code"]) == "connectivity")
                        latency = round(max(2.0, rng.uniform(4, 18) + connectivity_delay * 0.8), 1)
                        findings = rng.randint(0, 7) if status != "aborted" else rng.randint(0, 2)
                        findings_acted = sum(1 for _ in range(findings) if rng.random() < 0.58)

                        missions.append({
                            "mission_id": mission_id,
                            "site": site,
                            "route": route,
                            "robot_id": robot,
                            "scheduled_start": start_dt.isoformat(timespec="minutes"),
                            "week": week,
                            "shift_start_hour": start_hour,
                            "status": status,
                            "checkpoints_scheduled": checkpoints_scheduled,
                            "checkpoints_completed": checkpoints_completed,
                            "duration_minutes": duration,
                            "data_latency_minutes": latency,
                            "findings": findings,
                            "findings_acted_on": findings_acted,
                        })

                        for offset, e in enumerate(events):
                            incident_seq += 1
                            category = classify_failure(e["symptom_code"])
                            key = "|".join([site, route, e["checkpoint"], category])
                            repeat_counts[key] = repeat_counts.get(key, 0) + 1
                            timestamp = start_dt + timedelta(minutes=8 + offset * 13 + rng.randint(0, 8))
                            interventions.append({
                                "incident_id": f"I-{incident_seq:04d}",
                                "mission_id": mission_id,
                                "timestamp": timestamp.isoformat(timespec="minutes"),
                                "site": site,
                                "route": route,
                                "checkpoint": e["checkpoint"],
                                "robot_id": robot,
                                "symptom_code": e["symptom_code"],
                                "category": category,
                                "severity": assign_severity(
                                    safety_event=e["safety_event"],
                                    mission_impact=e["mission_impact"],
                                    restore_minutes=e["restore_minutes"],
                                    repeat_count=repeat_counts[key]),
                                "safety_event": str(e["safety_event"]).lower(),
                                "auto_recovered": str(e["auto_recovered"]).lower(),
                                "operator_minutes": e["operator_minutes"],
                                "restore_minutes": e["restore_minutes"],
                                "mission_impact": e["mission_impact"],
                            })
    return missions, interventions


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main():
    missions, interventions = generate()
    write_csv(DATA / "missions.csv", missions)
    write_csv(DATA / "interventions.csv", interventions)
    print(f"Generated {len(missions)} missions and {len(interventions)} interventions (seed={SEED}).")


if __name__ == "__main__":
    main()
