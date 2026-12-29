"""Failure classification, severity assignment, KPI, and repeat-failure logic.

These functions are deliberately small and testable. They encode the TPM
triage rules used by the analysis pipeline; they do not claim to diagnose a
real robot from raw sensor data.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from typing import Iterable, Mapping

SYMPTOM_TO_CATEGORY = {
    "pose_confidence_drop": "localization",
    "map_match_failure": "localization",
    "object_misclassified": "perception",
    "obstacle_not_detected": "perception",
    "path_oscillation": "planning",
    "no_valid_path": "planning",
    "network_timeout": "connectivity",
    "telemetry_upload_delay": "connectivity",
    "motor_fault": "hardware",
    "battery_fault": "hardware",
    "route_blocked_materials": "environment_change",
    "temporary_barrier": "environment_change",
    "gate_locked": "customer_process",
    "escort_unavailable": "customer_process",
    "checkpoint_obstructed_by_work": "customer_process",
    "traffic_yield_timeout": "traffic_congestion",
    "dock_queue_blocked": "traffic_congestion",
    "low_battery_return": "battery_power",
    "charging_dock_fault": "battery_power",
}

CATEGORY_OWNERS = {
    "perception": "Autonomy engineering",
    "localization": "Autonomy engineering",
    "planning": "Autonomy engineering",
    "connectivity": "Field operations / IT",
    "hardware": "Field operations",
    "environment_change": "Customer site operations",
    "customer_process": "Customer site operations",
    "traffic_congestion": "Deployment operations",
    "battery_power": "Field operations",
    "unknown": "TPM triage",
}


def classify_failure(symptom_code: str) -> str:
    """Map a logged symptom code to a deployment failure category."""
    return SYMPTOM_TO_CATEGORY.get((symptom_code or "").strip().lower(), "unknown")


def assign_severity(*, safety_event: bool, mission_impact: str,
                    restore_minutes: float, repeat_count: int = 1) -> str:
    """Assign SEV 1-4 using safety first, then mission and restore impact.

    SEV 1: safety/security event.
    SEV 2: aborted mission, long restoration, or a repeat failure that has
           become an operating-pattern problem.
    SEV 3: partial/delayed mission or meaningful operator intervention.
    SEV 4: recovered with no material mission impact.
    """
    impact = (mission_impact or "").strip().lower()
    if safety_event:
        return "SEV 1"
    if impact == "aborted" or restore_minutes >= 45:
        return "SEV 2"
    if impact in {"partial", "delayed"} or restore_minutes >= 10:
        return "SEV 3"
    return "SEV 4"


def safe_divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def compute_kpis(missions: Iterable[Mapping], interventions: Iterable[Mapping],
                 *, operator_rate_per_hour: float = 45.0,
                 platform_cost_per_mission: float = 18.0) -> dict:
    """Compute headline deployment KPIs from mission and intervention rows."""
    missions = list(missions)
    interventions = list(interventions)
    scheduled = len(missions)
    completed = sum(1 for m in missions if m["status"] == "completed")
    partial = sum(1 for m in missions if m["status"] == "partial")
    aborted = sum(1 for m in missions if m["status"] == "aborted")
    checkpoints_scheduled = sum(int(m["checkpoints_scheduled"]) for m in missions)
    checkpoints_completed = sum(int(m["checkpoints_completed"]) for m in missions)
    operating_hours = sum(float(m["duration_minutes"]) for m in missions) / 60.0
    operator_minutes = sum(float(i["operator_minutes"]) for i in interventions)
    auto_recovered = sum(1 for i in interventions if str(i["auto_recovered"]).lower() in {"true", "1", "yes"})
    restore_values = [float(i["restore_minutes"]) for i in interventions]
    operator_cost = operator_minutes / 60.0 * operator_rate_per_hour
    total_cost = operator_cost + scheduled * platform_cost_per_mission
    findings = sum(int(m["findings"]) for m in missions)
    findings_acted = sum(int(m["findings_acted_on"]) for m in missions)
    return {
        "scheduled_missions": scheduled,
        "completed_missions": completed,
        "partial_missions": partial,
        "aborted_missions": aborted,
        "mission_success_rate": safe_divide(completed, scheduled),
        "checkpoint_completion_rate": safe_divide(checkpoints_completed, checkpoints_scheduled),
        "interventions": len(interventions),
        "interventions_per_mission": safe_divide(len(interventions), scheduled),
        "interventions_per_operating_hour": safe_divide(len(interventions), operating_hours),
        "operating_hours": operating_hours,
        "auto_recovery_rate": safe_divide(auto_recovered, len(interventions)),
        "mean_restore_minutes": safe_divide(sum(restore_values), len(restore_values)),
        "operator_minutes": operator_minutes,
        "operator_minutes_per_completed_inspection": safe_divide(operator_minutes, completed),
        "operator_cost": operator_cost,
        "total_pilot_operating_cost": total_cost,
        "cost_per_completed_inspection": safe_divide(total_cost, completed),
        "findings": findings,
        "findings_acted_on": findings_acted,
        "findings_action_rate": safe_divide(findings_acted, findings),
        "mean_data_latency_minutes": safe_divide(
            sum(float(m["data_latency_minutes"]) for m in missions), scheduled),
    }


def repeat_key(row: Mapping) -> str:
    return "|".join([
        str(row["site"]), str(row.get("zone", row.get("route", ""))), str(row["checkpoint"]),
        str(row["category"]),
    ])


def detect_repeat_failures(interventions: Iterable[Mapping], *,
                           minimum_count: int = 5,
                           window_days: int = 14) -> list[dict]:
    """Detect site/route/checkpoint/category clusters inside a rolling window.

    A cluster is reported once, using the densest observed window. This is a
    triage signal, not proof of root cause.
    """
    grouped: dict[str, list[Mapping]] = defaultdict(list)
    for row in interventions:
        grouped[repeat_key(row)].append(row)

    results = []
    for key, rows in grouped.items():
        ordered = sorted(rows, key=lambda r: r["timestamp"])
        best: list[Mapping] = []
        for start in range(len(ordered)):
            start_dt = datetime.fromisoformat(str(ordered[start]["timestamp"]))
            window = []
            for row in ordered[start:]:
                dt = datetime.fromisoformat(str(row["timestamp"]))
                if (dt - start_dt).days <= window_days:
                    window.append(row)
                else:
                    break
            if len(window) > len(best):
                best = window
        if len(best) >= minimum_count:
            first = best[0]
            results.append({
                "repeat_key": key,
                "site": first["site"],
                "route": first.get("route", ""),
                "zone": first.get("zone", first.get("route", "")),
                "checkpoint": first["checkpoint"],
                "category": first["category"],
                "window_count": len(best),
                "total_count": len(rows),
                "window_start": str(best[0]["timestamp"])[:10],
                "window_end": str(best[-1]["timestamp"])[:10],
                "operator_minutes": round(sum(float(r["operator_minutes"]) for r in rows), 1),
                "owner": CATEGORY_OWNERS.get(str(first["category"]), "TPM triage"),
            })
    return sorted(results, key=lambda r: (-r["window_count"], -r["operator_minutes"]))


def pareto(interventions: Iterable[Mapping], field: str = "category") -> list[dict]:
    rows = list(interventions)
    counts = Counter(str(r[field]) for r in rows)
    total = len(rows)
    cumulative = 0
    output = []
    for name, count in counts.most_common():
        cumulative += count
        output.append({
            "name": name,
            "count": count,
            "share": safe_divide(count, total),
            "cumulative_share": safe_divide(cumulative, total),
            "operator_minutes": round(sum(float(r["operator_minutes"]) for r in rows if str(r[field]) == name), 1),
        })
    return output
