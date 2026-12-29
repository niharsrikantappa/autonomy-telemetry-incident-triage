#!/usr/bin/env python3
"""Generate deterministic synthetic autonomy operations telemetry (v2).

Layers are kept separate: pre-dispatch context, mission/incident outcomes,
and event-level lifecycle telemetry. No raw LiDAR/camera/SLAM data is modeled.
Injected ground truth is written for audit and is not used by analysis.
"""
from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from triage import assign_severity, classify_failure

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 20261229
START = date(2026, 8, 31)
WEEKS = 18
WEEKDAYS = 5
MISSIONS_PER_SITE_DAY = 28

SITES = {
    "Northgate Warehouse": {"zones": ["Inbound", "Rack Aisles", "Outbound"], "network": .88, "localization": .90, "activity": .72, "lighting": .88, "demand": .78},
    "Harbor Construction": {"zones": ["North Deck", "Core", "South Deck"], "network": .72, "localization": .74, "activity": .82, "lighting": .76, "demand": .66},
    "Summit Industrial": {"zones": ["Process Hall", "Utilities", "Yard"], "network": .78, "localization": .84, "activity": .64, "lighting": .82, "demand": .62},
    "Cedar Logistics": {"zones": ["Receiving", "Sortation", "Dispatch"], "network": .86, "localization": .87, "activity": .76, "lighting": .90, "demand": .74},
    "Mesa Energy": {"zones": ["Turbine Hall", "Switchyard", "Storage"], "network": .80, "localization": .82, "activity": .55, "lighting": .70, "demand": .52},
}
CHECKPOINTS = [f"CP-{i:02d}" for i in range(1, 13)]
ROBOTS_PER_SITE = 4
SHIFTS = [(6, "early"), (10, "mid"), (14, "late")]

# base p, auto-recovery p, operator range, restore range, impact weights
SYMPTOMS = {
    "pose_confidence_drop": (.020, .68, (5, 16), (4, 22), [34, 44, 19, 3]),
    "map_match_failure": (.012, .62, (6, 18), (5, 24), [28, 45, 23, 4]),
    "object_misclassified": (.018, .66, (4, 14), (3, 16), [42, 40, 16, 2]),
    "obstacle_not_detected": (.006, .58, (8, 22), (6, 28), [22, 42, 30, 6]),
    "path_oscillation": (.016, .72, (4, 14), (3, 18), [38, 43, 17, 2]),
    "no_valid_path": (.014, .52, (7, 20), (6, 30), [20, 42, 31, 7]),
    "network_timeout": (.018, .70, (3, 12), (3, 24), [45, 38, 15, 2]),
    "telemetry_upload_delay": (.014, .82, (2, 7), (2, 16), [62, 30, 8, 0]),
    "motor_fault": (.006, .10, (18, 55), (25, 95), [0, 14, 38, 48]),
    "battery_fault": (.005, .18, (12, 38), (18, 70), [2, 24, 42, 32]),
    "route_blocked_materials": (.020, .38, (8, 28), (8, 44), [12, 43, 35, 10]),
    "temporary_barrier": (.012, .45, (6, 22), (6, 36), [18, 44, 30, 8]),
    "gate_locked": (.010, .08, (10, 30), (12, 48), [5, 35, 43, 17]),
    "escort_unavailable": (.008, .12, (8, 26), (10, 42), [8, 38, 40, 14]),
    "checkpoint_obstructed_by_work": (.012, .28, (7, 24), (8, 40), [10, 42, 36, 12]),
    "traffic_yield_timeout": (.016, .74, (3, 12), (3, 20), [40, 42, 16, 2]),
    "dock_queue_blocked": (.010, .55, (5, 18), (5, 30), [24, 45, 25, 6]),
    "low_battery_return": (.008, .42, (6, 20), (10, 42), [10, 38, 38, 14]),
    "charging_dock_fault": (.004, .22, (10, 32), (15, 60), [4, 30, 42, 24]),
}

GROUND_TRUTH = {
    "seed": SEED, "synthetic": True,
    "design": {"weeks": WEEKS, "sites": list(SITES), "zones_per_site": 3,
               "robots": len(SITES) * ROBOTS_PER_SITE,
               "missions_per_site_day": MISSIONS_PER_SITE_DAY,
               "expected_missions": WEEKS * WEEKDAYS * len(SITES) * MISSIONS_PER_SITE_DAY},
    "injected_patterns": [
        {"id": "GT-01", "pattern": "Harbor Construction / North Deck / CP-07 localization hotspot through week 9; map/configuration fix in week 10."},
        {"id": "GT-02", "pattern": "Environment and customer-process blockages concentrated at 06:00 and 14:00 shift changes."},
        {"id": "GT-03", "pattern": "Summit Industrial / Utilities / CP-12 connectivity dead zone; partial network remediation in week 12."},
        {"id": "GT-04", "pattern": "Cedar Logistics / Sortation / CP-04 narrow-door planning oscillation; software 2.4 reduces it."},
        {"id": "GT-05", "pattern": "Northgate dock congestion rises with demand and harms priority SLA through queue/traffic delay."},
        {"id": "GT-06", "pattern": "Mesa Energy low-light/dust conditions raise perception incidents, especially early shift."},
        {"id": "GT-07", "pattern": "Two degraded-battery robots have elevated low-battery and battery-fault rates."},
        {"id": "GT-08", "pattern": "Software 2.4 improves planning/localization but has a temporary connectivity regression during early rollout."},
        {"id": "GT-09", "pattern": "High demand, poor network quality, low starting battery, and high site activity interact to raise intervention risk."},
    ],
    "software_rollout": {"2.3": "Baseline through week 6; remaining sites migrate weeks 7-9.",
                         "2.4": "Staggered rollout weeks 7-9; all sites by week 10.",
                         "2.5": "Staggered rollout weeks 13-15; all sites by week 16."},
    "not_modeled": ["Raw LiDAR/camera frames", "SLAM internals", "motor control",
                    "individual human behavior", "real customer prevalence"],
}


def clamp(v, lo, hi): return max(lo, min(hi, v))


def software_version(site, week):
    idx = list(SITES).index(site)
    if week <= 6: return "2.3"
    if week <= 9: return "2.4" if week >= 7 + idx % 3 else "2.3"
    if week <= 12: return "2.4"
    if week <= 15: return "2.5" if week >= 13 + idx % 3 else "2.4"
    return "2.5"


def robot_profiles():
    out = {}
    for si, site in enumerate(SITES):
        for i in range(ROBOTS_PER_SITE):
            rid = f"R-{si * ROBOTS_PER_SITE + i + 1:02d}"
            degraded = rid in {"R-07", "R-16"}
            out[rid] = {"site": site, "age_months": 5 + ((si * 7 + i * 3) % 19),
                        "health_score": .68 if degraded else .86 + ((si + i) % 5) * .025,
                        "battery_health_pct": 76.0 if degraded else 91.0 + ((si * 2 + i) % 8),
                        "degraded_battery": degraded}
    return out


def make_event(rng, symptom, checkpoint, probability):
    base, auto_p, op_range, restore_range, weights = SYMPTOMS[symptom]
    severity_factor = max(probability / max(base, .001), .4)
    auto = rng.random() < clamp(auto_p + .14 - .035 * severity_factor ** .5, .05, .95)
    operator = 0.0 if auto else round(rng.uniform(*op_range) * rng.uniform(.85, 1.25), 1)
    restore = rng.uniform(*restore_range)
    if auto: restore = min(restore, rng.uniform(1, 7))
    impact = rng.choices(["none", "delayed", "partial", "aborted"], weights=weights, k=1)[0]
    if auto and impact in {"aborted", "partial"}: impact = "delayed"
    return {"symptom_code": symptom, "checkpoint": checkpoint, "auto_recovered": auto,
            "intervention_required": not auto, "operator_minutes": operator,
            "restore_minutes": round(restore, 1), "mission_impact": impact,
            "safety_event": symptom == "obstacle_not_detected" and rng.random() < .025,
            "escalation_level": "none" if auto else ("L2" if operator >= 18 or impact == "aborted" else "L1")}


def generate():
    rng = random.Random(SEED)
    profiles = robot_profiles()
    by_site = defaultdict(list)
    for rid, p in profiles.items(): by_site[p["site"]].append(rid)
    missions, incidents, events = [], [], []
    repeat_counts = Counter()
    mseq = iseq = eseq = 0

    for week in range(1, WEEKS + 1):
        for weekday in range(WEEKDAYS):
            day = START + timedelta(days=(week - 1) * 7 + weekday)
            for site, cfg in SITES.items():
                for daily in range(MISSIONS_PER_SITE_DAY):
                    mseq += 1
                    mid = f"M-{mseq:05d}"
                    zone = cfg["zones"][daily % 3]
                    shift_hour, shift = SHIFTS[(daily // 3 + weekday) % 3]
                    scheduled = datetime.combine(day, time(shift_hour, (daily * 7 + weekday * 11) % 55))
                    rid = by_site[site][(daily + weekday + week) % ROBOTS_PER_SITE]
                    prof = profiles[rid]
                    version = software_version(site, week)
                    priority = rng.random() < .22
                    demand = clamp(rng.gauss(cfg["demand"] + (.08 if weekday in {0, 4} else 0), .16), .08, 1)
                    activity = clamp(rng.gauss(cfg["activity"] + (.12 if shift_hour in {6, 14} else -.04), .14), .05, 1)
                    congestion = clamp(.18 + .52 * demand + .24 * activity + rng.gauss(0, .09), .02, 1)
                    network = clamp(rng.gauss(cfg["network"], .09), .25, .99)
                    localization = clamp(rng.gauss(cfg["localization"], .08), .30, .99)
                    lighting = clamp(rng.gauss(cfg["lighting"] - (.10 if shift_hour == 6 else 0), .09), .25, .99)
                    dust = clamp(rng.gauss(.48 if site == "Mesa Energy" else .22, .14), 0, 1)
                    battery = clamp(rng.gauss(78 if prof["degraded_battery"] else 88, 11), 32, 100)
                    distance = round(rng.uniform(180, 620) * (1.12 if zone in {"Yard", "Switchyard"} else 1), 1)
                    cp_sched = rng.randint(6, 12)
                    visited = rng.sample(CHECKPOINTS, cp_sched)
                    primary = visited[0]
                    queue = max(0.0, rng.gauss(2 + 13 * congestion ** 2 + (5 if site == "Northgate Warehouse" and zone == "Outbound" else 0), 3.5))
                    dispatch = round(queue + rng.uniform(0, 3), 1)
                    actual = scheduled + timedelta(minutes=dispatch)
                    sla_min = 70 if priority else 120
                    deadline = scheduled + timedelta(minutes=sla_min)
                    risk_mult = (.72 + .48 * demand + .34 * activity + .42 * (1 - network)
                                 + .36 * (1 - localization) + (.22 if battery < 55 else 0)
                                 + (.18 if demand > .82 and network < .72 else 0))
                    version_mult = {"2.3": 1.0, "2.4": .92, "2.5": .86}[version]
                    evs = []

                    def maybe(symptom, p, checkpoint=None):
                        p = clamp(p * .56, 0, .92)
                        if rng.random() < p:
                            evs.append(make_event(rng, symptom, checkpoint or rng.choice(visited), p))

                    if site == "Harbor Construction" and zone == "North Deck":
                        maybe("pose_confidence_drop", .34 if week <= 9 else .055, "CP-07")
                    if shift_hour in {6, 14}:
                        maybe("route_blocked_materials", .105 + .10 * activity)
                        maybe("checkpoint_obstructed_by_work", .055 + .06 * activity)
                        maybe("escort_unavailable", .028)
                    else:
                        maybe("route_blocked_materials", .025 + .025 * activity)
                    if site == "Summit Industrial" and zone == "Utilities":
                        maybe("network_timeout", .30 if week <= 11 else .13, "CP-12")
                    if site == "Cedar Logistics" and zone == "Sortation":
                        maybe("path_oscillation", .24 if version == "2.3" else .10 if version == "2.4" else .07, "CP-04")
                    if site == "Northgate Warehouse" and zone == "Outbound":
                        maybe("dock_queue_blocked", .04 + .20 * congestion ** 2, "CP-10")
                        maybe("traffic_yield_timeout", .03 + .13 * congestion)
                    if site == "Mesa Energy":
                        maybe("object_misclassified", .025 + .11 * dust * (1.15 - lighting))
                        maybe("obstacle_not_detected", .006 + .025 * dust * (1.1 - lighting))
                    if prof["degraded_battery"]:
                        maybe("low_battery_return", .11 if battery < 70 else .055)
                        maybe("battery_fault", .035)
                    if battery < 48: maybe("low_battery_return", .10)

                    for symptom, (base, *_rest) in SYMPTOMS.items():
                        p = base * risk_mult * version_mult
                        cat = classify_failure(symptom)
                        if cat == "localization":
                            p *= 1.55 - localization
                            if version != "2.3": p *= .82
                        elif cat == "planning" and version != "2.3": p *= .78
                        elif cat == "connectivity":
                            p *= 1.65 - network
                            if version == "2.4" and week <= 10: p *= 1.22
                            if version == "2.5": p *= .88
                        elif cat == "perception": p *= .75 + .65 * dust + .45 * (1 - lighting)
                        elif cat == "traffic_congestion": p *= .55 + 1.15 * congestion
                        elif cat == "battery_power": p *= 1.25 - battery / 130
                        elif cat == "hardware": p *= 1.45 - prof["health_score"]
                        maybe(symptom, p)

                    missed = sum(rng.randint(1, 2) if e["mission_impact"] == "partial"
                                 else rng.randint(3, cp_sched) if e["mission_impact"] == "aborted" else 0
                                 for e in evs)
                    cp_done = max(0, cp_sched - missed)
                    status = ("aborted" if any(e["mission_impact"] == "aborted" for e in evs)
                              else "partial" if cp_done < cp_sched else "completed")
                    restore_total = sum(e["restore_minutes"] for e in evs)
                    traffic = round(max(0.0, rng.gauss(1.5 + 11 * congestion ** 2, 2.5)) +
                                    sum(e["restore_minutes"] * .35 for e in evs
                                        if classify_failure(e["symptom_code"]) == "traffic_congestion"), 1)
                    service = cp_done * rng.uniform(2.4, 3.8)
                    duration = round(dispatch + distance / rng.uniform(34, 46) + service
                                     + restore_total * .62 + traffic, 1)
                    finish = scheduled + timedelta(minutes=duration)
                    sla_met = status == "completed" and finish <= deadline
                    op_minutes = round(sum(e["operator_minutes"] for e in evs), 1)
                    interventions = sum(e["intervention_required"] for e in evs)
                    findings = rng.randint(0, 8) if status != "aborted" else rng.randint(0, 2)
                    findings_acted = sum(rng.random() < (.66 if priority else .56) for _ in range(findings))
                    battery_end = round(clamp(battery - distance * .018 - service * .22 - restore_total * .08, 4, 100), 1)
                    latency = round(max(.5, rng.gauss(3 + 18 * (1 - network), 2.5) +
                                        sum(e["restore_minutes"] * .25 for e in evs
                                            if classify_failure(e["symptom_code"]) == "connectivity")), 1)
                    missions.append({
                        "mission_id": mid, "site": site, "zone": zone, "route": f"{zone} Route",
                        "primary_checkpoint": primary, "visited_checkpoints": ";".join(sorted(visited)),
                        "robot_id": rid, "robot_age_months": prof["age_months"],
                        "robot_health_score": round(prof["health_score"], 3),
                        "battery_health_pct": prof["battery_health_pct"],
                        "software_version": version,
                        "scheduled_start": scheduled.isoformat(timespec="minutes"),
                        "actual_start": actual.isoformat(timespec="minutes"),
                        "finish_time": finish.isoformat(timespec="minutes"),
                        "deadline": deadline.isoformat(timespec="minutes"),
                        "week": week, "weekday": weekday + 1, "shift": shift,
                        "shift_start_hour": shift_hour, "priority": str(priority).lower(),
                        "demand_level": round(demand, 3), "site_activity": round(activity, 3),
                        "congestion_forecast": round(congestion, 3),
                        "network_quality": round(network, 3),
                        "localization_quality": round(localization, 3),
                        "lighting_quality": round(lighting, 3), "dust_level": round(dust, 3),
                        "battery_start_pct": round(battery, 1), "battery_end_pct": battery_end,
                        "queue_delay_minutes": round(queue, 1),
                        "dispatch_delay_minutes": dispatch, "traffic_delay_minutes": traffic,
                        "route_distance_m": distance, "status": status,
                        "sla_met": str(sla_met).lower(), "sla_minutes": sla_min,
                        "checkpoints_scheduled": cp_sched, "checkpoints_completed": cp_done,
                        "duration_minutes": duration,
                        "operating_minutes": round(max(1.0, duration - dispatch), 1),
                        "incident_count": len(evs), "intervention_count": interventions,
                        "intervention_required": str(interventions > 0).lower(),
                        "operator_minutes": op_minutes, "data_latency_minutes": latency,
                        "findings": findings, "findings_acted_on": findings_acted,
                    })

                    def add_event(ts, typ, state, checkpoint="", category="", severity="", details=""):
                        nonlocal eseq
                        eseq += 1
                        elapsed = max(0, (ts - scheduled).total_seconds() / 60)
                        events.append({"event_id": f"E-{eseq:06d}", "mission_id": mid,
                                       "timestamp": ts.isoformat(timespec="minutes"), "site": site,
                                       "zone": zone, "robot_id": rid, "event_type": typ,
                                       "robot_state": state, "checkpoint": checkpoint,
                                       "category": category, "severity": severity,
                                       "battery_pct": round(clamp(battery - elapsed * .28, 3, 100), 1),
                                       "localization_quality": round(localization, 3),
                                       "network_quality": round(network, 3), "details": details})

                    add_event(scheduled, "mission_scheduled", "queued", primary,
                              details=f"priority={str(priority).lower()};demand={demand:.2f}")
                    add_event(actual, "mission_dispatched", "navigating", primary,
                              details=f"queue_delay_min={queue:.1f};software={version}")
                    add_event(actual + timedelta(minutes=max(3, duration * .45)), "state_snapshot",
                              "inspecting", rng.choice(visited),
                              details=f"congestion={congestion:.2f};activity={activity:.2f}")
                    for offset, e in enumerate(evs):
                        iseq += 1
                        cat = classify_failure(e["symptom_code"])
                        key = "|".join([site, zone, e["checkpoint"], cat])
                        repeat_counts[key] += 1
                        ts = min(finish - timedelta(minutes=1),
                                 actual + timedelta(minutes=5 + offset * 9 + rng.uniform(0, 18)))
                        severity = assign_severity(safety_event=e["safety_event"],
                                                   mission_impact=e["mission_impact"],
                                                   restore_minutes=e["restore_minutes"],
                                                   repeat_count=repeat_counts[key])
                        incidents.append({
                            "incident_id": f"I-{iseq:05d}", "mission_id": mid,
                            "timestamp": ts.isoformat(timespec="minutes"), "site": site,
                            "zone": zone, "route": f"{zone} Route", "checkpoint": e["checkpoint"],
                            "robot_id": rid, "software_version": version, "week": week,
                            "shift": shift, "symptom_code": e["symptom_code"], "category": cat,
                            "severity": severity, "safety_event": str(e["safety_event"]).lower(),
                            "auto_recovered": str(e["auto_recovered"]).lower(),
                            "intervention_required": str(e["intervention_required"]).lower(),
                            "escalation_level": e["escalation_level"],
                            "operator_minutes": e["operator_minutes"],
                            "restore_minutes": e["restore_minutes"],
                            "mission_impact": e["mission_impact"],
                            "localization_quality": round(localization, 3),
                            "network_quality": round(network, 3),
                            "battery_pct": round(clamp(battery - offset * 3.5, 3, 100), 1),
                        })
                        add_event(ts, "incident_detected",
                                  "recovering" if e["auto_recovered"] else "awaiting_operator",
                                  e["checkpoint"], cat, severity,
                                  f"symptom={e['symptom_code']};impact={e['mission_impact']}")
                        add_event(min(finish, ts + timedelta(minutes=e["restore_minutes"])),
                                  "auto_recovered" if e["auto_recovered"] else "operator_intervention_complete",
                                  "navigating" if status != "aborted" else "returning",
                                  e["checkpoint"], cat, severity,
                                  f"restore_min={e['restore_minutes']:.1f};operator_min={e['operator_minutes']:.1f}")
                    add_event(finish, "mission_finished",
                              "docked" if status == "completed" else "returned_for_review", primary,
                              details=f"status={status};sla_met={str(sla_met).lower()};checkpoints={cp_done}/{cp_sched}")
    return missions, incidents, events, GROUND_TRUTH


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator='\n'); w.writeheader(); w.writerows(rows)


def main():
    missions, incidents, events, truth = generate()
    write_csv(DATA / "missions.csv", missions)
    write_csv(DATA / "interventions.csv", incidents)  # incident-level; intervention flag is explicit
    write_csv(DATA / "telemetry_events.csv", events)
    (DATA / "ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    n = sum(r["intervention_required"] == "true" for r in incidents)
    print(f"Generated {len(missions):,} missions, {len(incidents):,} incidents "
          f"({n:,} operator interventions), {len(events):,} events (seed={SEED}).")


if __name__ == "__main__":
    main()
