"""Statistical, hotspot, risk-model, and corrective-action analytics for v2.

Only pre-dispatch features enter the risk model. Ground-truth injected
patterns are never read here; findings are estimated from mission/incident
records and then reported with uncertainty and evidence thresholds.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime
from statistics import NormalDist

import numpy as np

from triage import CATEGORY_OWNERS, safe_divide

Z95 = NormalDist().inv_cdf(0.975)
OPERATOR_RATE = 48.0
PLATFORM_COST_PER_MISSION = 6.0


def as_bool(v) -> bool:
    return str(v).lower() in {"true", "1", "yes"}


def wilson(successes: int, n: int) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = successes / n
    denom = 1 + Z95 * Z95 / n
    centre = (p + Z95 * Z95 / (2 * n)) / denom
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95 * Z95 / (4 * n * n)) / denom
    return [max(0.0, centre - half), min(1.0, centre + half)]


def two_proportion(a_success: int, a_n: int, b_success: int, b_n: int) -> dict:
    """Compare B versus A; returns rates, difference CI, RR, OR, z, p, Cohen h."""
    pa, pb = safe_divide(a_success, a_n), safe_divide(b_success, b_n)
    diff = pb - pa
    se = math.sqrt(safe_divide(pa * (1 - pa), a_n) + safe_divide(pb * (1 - pb), b_n))
    pooled = safe_divide(a_success + b_success, a_n + b_n)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / max(a_n, 1) + 1 / max(b_n, 1)))
    z = diff / se_pooled if se_pooled else 0.0
    p_value = 2 * (1 - NormalDist().cdf(abs(z)))
    # Haldane-Anscombe correction only for odds ratio stability.
    odds_a = (a_success + .5) / (a_n - a_success + .5)
    odds_b = (b_success + .5) / (b_n - b_success + .5)
    return {
        "a_success": a_success, "a_n": a_n, "a_rate": pa, "a_wilson95": wilson(a_success, a_n),
        "b_success": b_success, "b_n": b_n, "b_rate": pb, "b_wilson95": wilson(b_success, b_n),
        "difference_b_minus_a": diff,
        "difference_ci95": [diff - Z95 * se, diff + Z95 * se],
        "relative_risk_b_vs_a": safe_divide(pb, pa),
        "odds_ratio_b_vs_a": odds_b / odds_a,
        "cohens_h": 2 * math.asin(math.sqrt(pb)) - 2 * math.asin(math.sqrt(pa)),
        "z": z, "p_value": p_value,
    }


def bh_fdr(p_values: list[float]) -> list[float]:
    """Benjamini-Hochberg q-values in original order."""
    n = len(p_values)
    order = np.argsort(p_values)
    q = np.empty(n)
    running = 1.0
    for rank_index in range(n - 1, -1, -1):
        idx = order[rank_index]
        rank = rank_index + 1
        running = min(running, p_values[idx] * n / rank)
        q[idx] = min(1.0, running)
    return q.tolist()


def poisson_sf(k: int, lam: float) -> float:
    """P(X >= k) for Poisson(lam), stable enough for hotspot counts."""
    if k <= 0:
        return 1.0
    if lam <= 0:
        return 0.0
    # Sum lower tail in log space.
    terms = [math.exp(-lam + j * math.log(lam) - math.lgamma(j + 1)) for j in range(k)]
    return clamp01(1 - sum(terms))


def clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def bootstrap_mission_kpis(missions, incidents, reps=800, seed=20261229):
    """Mission-cluster bootstrap for ratio KPIs."""
    rng = np.random.default_rng(seed)
    by_mission = defaultdict(list)
    for row in incidents:
        by_mission[row["mission_id"]].append(row)
    n = len(missions)
    completed = np.array([m["status"] == "completed" for m in missions], dtype=float)
    sla = np.array([as_bool(m["sla_met"]) for m in missions], dtype=float)
    interventions = np.array([float(m["intervention_count"]) for m in missions])
    operator = np.array([float(m["operator_minutes"]) for m in missions])
    operating_h = np.array([float(m["operating_minutes"]) for m in missions]) / 60
    cp_done = np.array([float(m["checkpoints_completed"]) for m in missions])
    cp_sched = np.array([float(m["checkpoints_scheduled"]) for m in missions])
    draws = {k: [] for k in ["completion", "sla", "interventions_per_task",
                             "interventions_per_operating_hour",
                             "operator_minutes_per_completed", "cost_per_completed",
                             "checkpoint_completion"]}
    for _ in range(reps):
        idx = rng.integers(0, n, n)
        comp = completed[idx].sum()
        draws["completion"].append(comp / n)
        draws["sla"].append(sla[idx].sum() / n)
        draws["interventions_per_task"].append(interventions[idx].sum() / n)
        draws["interventions_per_operating_hour"].append(interventions[idx].sum() / operating_h[idx].sum())
        draws["operator_minutes_per_completed"].append(operator[idx].sum() / comp)
        cost = operator[idx].sum() / 60 * OPERATOR_RATE + n * PLATFORM_COST_PER_MISSION
        draws["cost_per_completed"].append(cost / comp)
        draws["checkpoint_completion"].append(cp_done[idx].sum() / cp_sched[idx].sum())
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
            for k, v in draws.items()}


def headline_kpis(missions, incidents, events):
    n = len(missions)
    completed = sum(m["status"] == "completed" for m in missions)
    partial = sum(m["status"] == "partial" for m in missions)
    aborted = sum(m["status"] == "aborted" for m in missions)
    sla = sum(as_bool(m["sla_met"]) for m in missions)
    cp_sched = sum(int(m["checkpoints_scheduled"]) for m in missions)
    cp_done = sum(int(m["checkpoints_completed"]) for m in missions)
    operating_hours = sum(float(m["operating_minutes"]) for m in missions) / 60
    operator_minutes = sum(float(i["operator_minutes"]) for i in incidents)
    interventions = sum(as_bool(i["intervention_required"]) for i in incidents)
    auto = sum(as_bool(i["auto_recovered"]) for i in incidents)
    restore = np.array([float(i["restore_minutes"]) for i in incidents])
    intervention_restore = np.array([float(i["restore_minutes"]) for i in incidents
                                     if as_bool(i["intervention_required"])])
    findings = sum(int(m["findings"]) for m in missions)
    findings_acted = sum(int(m["findings_acted_on"]) for m in missions)
    total_cost = operator_minutes / 60 * OPERATOR_RATE + n * PLATFORM_COST_PER_MISSION
    # Fleet availability denominator: 20 robots x 18 weeks x 5 days x 12 h.
    available_hours = 20 * 18 * 5 * 12
    return {
        "scheduled_missions": n, "completed_missions": completed,
        "partial_missions": partial, "aborted_missions": aborted,
        "completion_rate": completed / n, "completion_wilson95": wilson(completed, n),
        "sla_rate": sla / n, "sla_wilson95": wilson(sla, n),
        "checkpoint_completion_rate": cp_done / cp_sched,
        "checkpoints_scheduled": cp_sched, "checkpoints_completed": cp_done,
        "incidents": len(incidents), "operator_interventions": interventions,
        "incidents_per_task": len(incidents) / n,
        "interventions_per_task": interventions / n,
        "interventions_per_operating_hour": interventions / operating_hours,
        "operating_hours": operating_hours,
        "fleet_utilization": operating_hours / available_hours,
        "available_fleet_hours": available_hours,
        "auto_recovery_rate": auto / len(incidents),
        "auto_recovery_wilson95": wilson(auto, len(incidents)),
        "mean_restore_minutes": float(restore.mean()),
        "median_restore_minutes": float(np.median(restore)),
        "p90_restore_minutes": float(np.percentile(restore, 90)),
        "mean_intervention_restore_minutes": float(intervention_restore.mean()),
        "median_intervention_restore_minutes": float(np.median(intervention_restore)),
        "operator_minutes": operator_minutes,
        "operator_minutes_per_completed": operator_minutes / completed,
        "total_operating_cost": total_cost,
        "cost_per_completed": total_cost / completed,
        "findings": findings, "findings_acted_on": findings_acted,
        "findings_action_rate": findings_acted / findings if findings else 0,
        "telemetry_events": len(events),
        "sites": len({m["site"] for m in missions}),
        "zones": len({(m["site"], m["zone"]) for m in missions}),
        "robots": len({m["robot_id"] for m in missions}),
        "weeks": max(int(m["week"]) for m in missions),
    }


def category_pareto(incidents):
    total_inc = len(incidents)
    total_op = sum(float(i["operator_minutes"]) for i in incidents)
    rows = []
    for category in sorted({i["category"] for i in incidents}):
        subset = [i for i in incidents if i["category"] == category]
        op = sum(float(i["operator_minutes"]) for i in subset)
        rows.append({
            "category": category, "incidents": len(subset),
            "incident_share": len(subset) / total_inc,
            "operator_interventions": sum(as_bool(i["intervention_required"]) for i in subset),
            "operator_minutes": op, "operator_burden_share": op / total_op,
            "auto_recovery_rate": np.mean([as_bool(i["auto_recovered"]) for i in subset]),
            "mean_restore_minutes": float(np.mean([float(i["restore_minutes"]) for i in subset])),
            "mission_damaging": sum(i["mission_impact"] in {"partial", "aborted"} for i in subset),
            "high_severity": sum(i["severity"] in {"SEV 1", "SEV 2"} for i in subset),
            "owner": CATEGORY_OWNERS.get(category, "TPM triage"),
        })
    rows.sort(key=lambda r: -r["operator_minutes"])
    cumulative = 0.0
    for row in rows:
        cumulative += row["operator_burden_share"]
        row["cumulative_burden_share"] = cumulative
    return rows


def stratified(missions, incidents, field):
    mission_by_id = {m["mission_id"]: m for m in missions}
    groups = {}
    for m in missions:
        key = str(m[field])
        g = groups.setdefault(key, {"group": key, "missions": 0, "completed": 0,
                                    "sla": 0, "interventions": 0, "incidents": 0,
                                    "operator_minutes": 0.0, "operating_hours": 0.0})
        g["missions"] += 1
        g["completed"] += m["status"] == "completed"
        g["sla"] += as_bool(m["sla_met"])
        g["operating_hours"] += float(m["operating_minutes"]) / 60
    for i in incidents:
        key = str(mission_by_id[i["mission_id"]][field])
        g = groups[key]
        g["incidents"] += 1
        g["interventions"] += as_bool(i["intervention_required"])
        g["operator_minutes"] += float(i["operator_minutes"])
    for g in groups.values():
        g["completion_rate"] = g["completed"] / g["missions"]
        g["completion_wilson95"] = wilson(g["completed"], g["missions"])
        g["sla_rate"] = g["sla"] / g["missions"]
        g["sla_wilson95"] = wilson(g["sla"], g["missions"])
        g["interventions_per_task"] = g["interventions"] / g["missions"]
        g["operator_minutes_per_completed"] = g["operator_minutes"] / max(g["completed"], 1)
    return sorted(groups.values(), key=lambda r: r["group"])


def weekly_trend(missions, incidents):
    rows = stratified(missions, incidents, "week")
    for row in rows:
        row["week"] = int(row.pop("group"))
    return rows


def hotspot_scan(missions, incidents, minimum_exposure=80, minimum_incidents=8):
    """Exposure-adjusted site/zone/checkpoint/category scan with BH FDR.

    Exposure is missions whose visited-checkpoint set includes the checkpoint.
    Expected count uses the fleet-wide category incident rate per checkpoint
    visit. This is a screening method, not root-cause proof.
    """
    exposure = Counter()
    for m in missions:
        for cp in m["visited_checkpoints"].split(";"):
            exposure[(m["site"], m["zone"], cp)] += 1
    total_visits = sum(exposure.values())
    category_rate = {cat: count / total_visits for cat, count in
                     Counter(i["category"] for i in incidents).items()}
    grouped = defaultdict(list)
    for i in incidents:
        grouped[(i["site"], i["zone"], i["checkpoint"], i["category"])].append(i)
    rows = []
    for (site, zone, cp, cat), subset in grouped.items():
        exp = exposure[(site, zone, cp)]
        expected = exp * category_rate[cat]
        if exp < minimum_exposure or len(subset) < minimum_incidents:
            continue
        rows.append({
            "site": site, "zone": zone, "checkpoint": cp, "category": cat,
            "exposure_checkpoint_visits": exp, "incidents": len(subset),
            "incidents_per_100_visits": 100 * len(subset) / exp,
            "expected_incidents": expected,
            "observed_expected_ratio": len(subset) / expected if expected else 0,
            "operator_interventions": sum(as_bool(i["intervention_required"]) for i in subset),
            "operator_minutes": sum(float(i["operator_minutes"]) for i in subset),
            "mission_damaging": sum(i["mission_impact"] in {"partial", "aborted"} for i in subset),
            "high_severity": sum(i["severity"] in {"SEV 1", "SEV 2"} for i in subset),
            "p_value": poisson_sf(len(subset), expected),
            "owner": CATEGORY_OWNERS.get(cat, "TPM triage"),
        })
    q_values = bh_fdr([r["p_value"] for r in rows]) if rows else []
    for row, q in zip(rows, q_values):
        row["q_value_bh"] = q
        row["evidence"] = ("confirmed_screen" if q < .05 and row["observed_expected_ratio"] >= 1.5
                           else "exploratory")
    return sorted(rows, key=lambda r: (-r["operator_minutes"], r["q_value_bh"]))


def repeat_clusters(incidents, minimum_count=12, window_days=14):
    grouped = defaultdict(list)
    for i in incidents:
        grouped[(i["site"], i["zone"], i["checkpoint"], i["category"])].append(i)
    out = []
    for key, rows in grouped.items():
        ordered = sorted(rows, key=lambda r: r["timestamp"])
        dates = [datetime.fromisoformat(r["timestamp"]) for r in ordered]
        best = []
        right = 0
        for left in range(len(ordered)):
            right = max(right, left)
            while right < len(ordered) and (dates[right] - dates[left]).days <= window_days:
                right += 1
            if right - left > len(best):
                best = ordered[left:right]
        if len(best) >= minimum_count:
            out.append({"site": key[0], "zone": key[1], "checkpoint": key[2],
                        "category": key[3], "window_count": len(best),
                        "total_count": len(rows), "window_start": best[0]["timestamp"][:10],
                        "window_end": best[-1]["timestamp"][:10],
                        "operator_minutes": sum(float(r["operator_minutes"]) for r in rows),
                        "owner": CATEGORY_OWNERS.get(key[3], "TPM triage")})
    return sorted(out, key=lambda r: (-r["window_count"], -r["operator_minutes"]))


def rate_for(missions, incidents, mission_pred, incident_pred):
    ms = [m for m in missions if mission_pred(m)]
    ids = {m["mission_id"] for m in ms}
    count = sum(1 for i in incidents if i["mission_id"] in ids and incident_pred(i))
    return count, len(ms)


def key_comparisons(missions, incidents):
    comparisons = {}
    # Harbor CP-07 localization before/after week 10, denominator North Deck missions.
    a = rate_for(missions, incidents,
                 lambda m: m["site"] == "Harbor Construction" and m["zone"] == "North Deck" and int(m["week"]) <= 9,
                 lambda i: i["checkpoint"] == "CP-07" and i["category"] == "localization")
    b = rate_for(missions, incidents,
                 lambda m: m["site"] == "Harbor Construction" and m["zone"] == "North Deck" and int(m["week"]) >= 10,
                 lambda i: i["checkpoint"] == "CP-07" and i["category"] == "localization")
    comparisons["harbor_cp07_localization_fix"] = {
        "label": "Harbor North Deck CP-07 localization incidents per mission, weeks 10-18 vs 1-9",
        **two_proportion(a[0], a[1], b[0], b[1])}
    # Summit connectivity remediation.
    a = rate_for(missions, incidents,
                 lambda m: m["site"] == "Summit Industrial" and m["zone"] == "Utilities" and int(m["week"]) <= 11,
                 lambda i: i["checkpoint"] == "CP-12" and i["category"] == "connectivity")
    b = rate_for(missions, incidents,
                 lambda m: m["site"] == "Summit Industrial" and m["zone"] == "Utilities" and int(m["week"]) >= 12,
                 lambda i: i["checkpoint"] == "CP-12" and i["category"] == "connectivity")
    comparisons["summit_cp12_connectivity_remediation"] = {
        "label": "Summit Utilities CP-12 connectivity incidents per mission, weeks 12-18 vs 1-11",
        **two_proportion(a[0], a[1], b[0], b[1])}
    # Shift-change blockages: mission has at least one environment/customer incident.
    def mission_has(mission, categories):
        return any(i["mission_id"] == mission["mission_id"] and i["category"] in categories
                   for i in incidents_by_mission[mission["mission_id"]])
    incidents_by_mission = defaultdict(list)
    for i in incidents:
        incidents_by_mission[i["mission_id"]].append(i)
    for name, pred_a, pred_b, label in [
        ("shift_change_blockages", lambda m: int(m["shift_start_hour"]) == 10,
         lambda m: int(m["shift_start_hour"]) in {6, 14},
         "Missions with environment/customer blockage, shift-change vs mid shift"),
        ("priority_sla", lambda m: not as_bool(m["priority"]), lambda m: as_bool(m["priority"]),
         "SLA attainment, priority vs routine missions"),
        ("high_demand_intervention", lambda m: float(m["demand_level"]) < .65,
         lambda m: float(m["demand_level"]) >= .85,
         "Operator intervention required, high vs lower demand"),
        ("poor_network_intervention", lambda m: float(m["network_quality"]) >= .85,
         lambda m: float(m["network_quality"]) < .70,
         "Operator intervention required, poor vs strong network quality"),
        ("low_battery_intervention", lambda m: float(m["battery_start_pct"]) >= 75,
         lambda m: float(m["battery_start_pct"]) < 55,
         "Operator intervention required, low vs adequate starting battery"),
    ]:
        A = [m for m in missions if pred_a(m)]; B = [m for m in missions if pred_b(m)]
        if name == "shift_change_blockages":
            a_s = sum(mission_has(m, {"environment_change", "customer_process"}) for m in A)
            b_s = sum(mission_has(m, {"environment_change", "customer_process"}) for m in B)
        elif name == "priority_sla":
            a_s = sum(as_bool(m["sla_met"]) for m in A); b_s = sum(as_bool(m["sla_met"]) for m in B)
        else:
            a_s = sum(as_bool(m["intervention_required"]) for m in A)
            b_s = sum(as_bool(m["intervention_required"]) for m in B)
        comparisons[name] = {"label": label, **two_proportion(a_s, len(A), b_s, len(B))}
    # Software cohorts. Staggered rollout confounds calendar time, so label exploratory.
    for version in ["2.4", "2.5"]:
        A = [m for m in missions if m["software_version"] == "2.3"]
        B = [m for m in missions if m["software_version"] == version]
        comparisons[f"software_{version}_intervention"] = {
            "label": f"Operator intervention required, software {version} vs 2.3 (staggered-rollout cohort; exploratory)",
            **two_proportion(sum(as_bool(m["intervention_required"]) for m in A), len(A),
                             sum(as_bool(m["intervention_required"]) for m in B), len(B))}
    return comparisons


def changepoint_scan(missions, incidents):
    """Scan weekly Harbor CP-07 rate for the strongest single level shift."""
    weekly = []
    for week in range(1, 19):
        ms = [m for m in missions if m["site"] == "Harbor Construction"
              and m["zone"] == "North Deck" and int(m["week"]) == week]
        ids = {m["mission_id"] for m in ms}
        count = sum(i["mission_id"] in ids and i["checkpoint"] == "CP-07"
                    and i["category"] == "localization" for i in incidents)
        weekly.append({"week": week, "missions": len(ms), "incidents": count,
                       "rate": count / len(ms) if ms else 0})
    best = None
    for split in range(3, 16):
        a = weekly[:split]; b = weekly[split:]
        comp = two_proportion(sum(x["incidents"] for x in a), sum(x["missions"] for x in a),
                              sum(x["incidents"] for x in b), sum(x["missions"] for x in b))
        score = abs(comp["difference_b_minus_a"]) / max(math.sqrt(
            comp["a_rate"] * (1 - comp["a_rate"]) / comp["a_n"] +
            comp["b_rate"] * (1 - comp["b_rate"]) / comp["b_n"]), 1e-9)
        if best is None or score > best["score"]:
            best = {"split_after_week": split, "score": score, **comp}
    return {"series": weekly, "best_split": best,
            "note": "Exploratory scan; split selection inflates significance, so use the pre-specified week-10 comparison for confirmation."}


# ---------------- Risk model ----------------
NUMERIC_FEATURES = [
    "demand_level", "site_activity", "congestion_forecast", "network_quality",
    "localization_quality", "lighting_quality", "dust_level", "battery_start_pct",
    "battery_health_pct", "robot_health_score", "robot_age_months",
    "queue_delay_minutes", "route_distance_m", "checkpoints_scheduled",
]
CATEGORICAL_FEATURES = ["site", "site_zone", "shift", "shift_change", "software_version", "priority", "primary_checkpoint"]
FORBIDDEN_FEATURES = {"status", "sla_met", "incident_count", "intervention_count",
                      "operator_minutes", "duration_minutes", "traffic_delay_minutes",
                      "battery_end_pct", "findings", "findings_acted_on"}


def design_matrix(rows, categories=None, means=None, stds=None):
    rows = [{**r, "site_zone": f"{r['site']} / {r['zone']}",
             "shift_change": str(int(r["shift_start_hour"]) in {6, 14}).lower()} for r in rows]
    numeric = np.array([[float(r[f]) for f in NUMERIC_FEATURES] for r in rows], dtype=float)
    # Interpretable interaction terms known before dispatch.
    demand = numeric[:, 0]; congestion = numeric[:, 2]; network = numeric[:, 3]
    localization = numeric[:, 4]; battery = numeric[:, 7]
    activity = numeric[:, 1]; queue = numeric[:, 11]
    interactions = np.column_stack([
        demand * congestion, demand * (1 - network), demand * activity,
        congestion ** 2, queue / 20.0,
        (battery < 55).astype(float), (network < .70).astype(float),
        (localization < .75).astype(float),
        (numeric[:, 8] < 85).astype(float),
    ])
    numeric = np.column_stack([numeric, interactions])
    numeric_names = NUMERIC_FEATURES + ["demand_x_congestion", "demand_x_poor_network",
                                        "demand_x_activity", "congestion_squared",
                                        "queue_delay_scaled", "low_battery_flag",
                                        "poor_network_flag", "poor_localization_flag",
                                        "degraded_battery_health_flag"]
    if means is None:
        means = numeric.mean(axis=0); stds = numeric.std(axis=0); stds[stds == 0] = 1
    numeric = (numeric - means) / stds
    if categories is None:
        categories = {f: sorted({str(r[f]) for r in rows}) for f in CATEGORICAL_FEATURES}
    blocks = [np.ones((len(rows), 1)), numeric]
    names = ["intercept"] + numeric_names
    for field in CATEGORICAL_FEATURES:
        values = categories[field][1:]  # reference category omitted
        block = np.array([[1.0 if str(r[field]) == v else 0.0 for v in values] for r in rows])
        blocks.append(block)
        names.extend([f"{field}={v}" for v in values])
    return np.column_stack(blocks), names, categories, means, stds


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


def fit_logistic(X, y, l2=1.0, iterations=700, lr=0.08):
    weights = np.zeros(X.shape[1])
    for _ in range(iterations):
        p = sigmoid(X @ weights)
        grad = X.T @ (p - y) / len(y)
        grad[1:] += l2 * weights[1:] / len(y)
        weights -= lr * grad
    return weights


def auc_score(y, p):
    y = np.asarray(y); p = np.asarray(p)
    order = np.argsort(p)
    ranks = np.empty(len(p), dtype=float)
    ranks[order] = np.arange(1, len(p) + 1)
    # Average ranks for ties.
    sorted_p = p[order]
    i = 0
    while i < len(p):
        j = i
        while j + 1 < len(p) and sorted_p[j + 1] == sorted_p[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = ranks[order[i:j + 1]].mean()
        i = j + 1
    pos = y.sum(); neg = len(y) - pos
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def classification_metrics(y, p, threshold=0.5):
    y = np.asarray(y); pred = np.asarray(p) >= threshold
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    return {"threshold": threshold, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else 0,
            "recall": tp / (tp + fn) if tp + fn else 0,
            "specificity": tn / (tn + fp) if tn + fp else 0,
            "accuracy": (tp + tn) / len(y),
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0}


def risk_model(missions):
    train = [m for m in missions if int(m["week"]) <= 12]
    test = [m for m in missions if int(m["week"]) >= 13]
    y_train = np.array([as_bool(m["intervention_required"]) for m in train], dtype=float)
    y_test = np.array([as_bool(m["intervention_required"]) for m in test], dtype=float)
    X_train, names, cats, means, stds = design_matrix(train)
    X_test, *_ = design_matrix(test, cats, means, stds)
    weights = fit_logistic(X_train, y_train)
    p_train = sigmoid(X_train @ weights); p_test = sigmoid(X_test @ weights)
    # Operating threshold chosen on train to flag roughly top 20% risk.
    threshold = float(np.quantile(p_train, .80))
    top_n = max(1, int(round(.10 * len(test))))
    top_idx = np.argsort(-p_test)[:top_n]
    calibration = []
    for lo in np.arange(0, 1, .1):
        mask = (p_test >= lo) & (p_test < lo + .1 if lo < .9 else p_test <= 1)
        if mask.sum() >= 20:
            calibration.append({"bin_low": round(float(lo), 1), "bin_high": round(float(lo + .1), 1),
                                "n": int(mask.sum()), "mean_predicted": float(p_test[mask].mean()),
                                "observed_rate": float(y_test[mask].mean())})
    # ROC points for charting.
    roc = []
    for t in np.linspace(0, 1, 41):
        met = classification_metrics(y_test, p_test, float(t))
        roc.append({"threshold": float(t), "fpr": 1 - met["specificity"], "tpr": met["recall"]})
    coefficients = sorted(
        [{"feature": n, "coefficient": float(w), "odds_ratio_per_sd_or_level": float(math.exp(w))}
         for n, w in zip(names, weights) if n != "intercept"],
        key=lambda r: -abs(r["coefficient"]))
    # Site holdout stress test: train excluding Mesa, test Mesa.
    hold_train = [m for m in missions if m["site"] != "Mesa Energy" and int(m["week"]) <= 12]
    hold_test = [m for m in missions if m["site"] == "Mesa Energy" and int(m["week"]) >= 13]
    Xh, _, hc, hm, hs = design_matrix(hold_train)
    yh = np.array([as_bool(m["intervention_required"]) for m in hold_train], dtype=float)
    wh = fit_logistic(Xh, yh, iterations=450)
    Xt, *_ = design_matrix(hold_test, hc, hm, hs)
    yt = np.array([as_bool(m["intervention_required"]) for m in hold_test], dtype=float)
    ph = sigmoid(Xt @ wh)
    return {
        "target": "operator intervention required during mission",
        "feature_timing": "pre-dispatch only",
        "numeric_features": NUMERIC_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "forbidden_leakage_features": sorted(FORBIDDEN_FEATURES),
        "train_weeks": "1-12", "test_weeks": "13-18",
        "train_n": len(train), "test_n": len(test),
        "train_base_rate": float(y_train.mean()), "test_base_rate": float(y_test.mean()),
        "train_auc": auc_score(y_train, p_train), "test_auc": auc_score(y_test, p_test),
        "test_brier": float(np.mean((p_test - y_test) ** 2)),
        "baseline_brier": float(np.mean((y_train.mean() - y_test) ** 2)),
        "operating_threshold_top20_train": threshold,
        "test_metrics_at_threshold": classification_metrics(y_test, p_test, threshold),
        "test_metrics_at_0_5": classification_metrics(y_test, p_test, .5),
        "top_decile": {"n": top_n, "observed_intervention_rate": float(y_test[top_idx].mean()),
                       "lift_vs_base": float(y_test[top_idx].mean() / y_test.mean()),
                       "share_of_interventions_captured": float(y_test[top_idx].sum() / y_test.sum())},
        "calibration": calibration, "roc": roc,
        "top_coefficients": coefficients[:15],
        "site_holdout_mesa_energy": {"train_n": len(hold_train), "test_n": len(hold_test),
                                     "auc": auc_score(yt, ph),
                                     "brier": float(np.mean((ph - yt) ** 2))},
        "limitations": "Interpretable logistic scorecard on synthetic data; not production ML and not a causal model.",
    }


ACTION_LIBRARY = {
    "environment_change": ("Shift-change route-clearance owner, staging exclusion zones, and pre-dispatch route check.", .45, "Medium", 3),
    "customer_process": ("Named customer access owner, readiness confirmation, and escort/gate escalation SLA.", .42, "Low-Medium", 2),
    "localization": ("Map/feature validation, pose-confidence threshold review, relocalization trigger, and acceptance retest.", .55, "Medium", 3),
    "connectivity": ("Dead-zone survey, access-point remediation or store-and-forward rule, and latency alert.", .52, "Medium", 3),
    "planning": ("Narrow-passage geometry/controller tuning and regression acceptance test.", .45, "Medium", 3),
    "perception": ("Failure-example review, sensor cleaning/lighting controls, and threshold validation before release.", .32, "Medium", 3),
    "hardware": ("Preventive-maintenance trigger, spare/field-swap SLA, and failure-mode inspection.", .38, "Medium", 3),
    "traffic_congestion": ("Dispatch staggering, dock reservation, priority lane, and congestion-aware assignment.", .40, "Low-Medium", 2),
    "battery_power": ("Battery-health retirement threshold, charge-reserve policy, and dock maintenance.", .48, "Low-Medium", 2),
    "unknown": ("Complete triage and assign named owner.", .20, "Low", 1),
}


def corrective_actions(hotspots, pareto, missions=None, incidents=None, weeks=18):
    """Rank systemic programs and hotspot actions.

    Savings are planning estimates and are not additive where programs overlap
    a hotspot. Priority score is expected weekly operator minutes saved,
    adjusted for evidence confidence and implementation effort.
    """
    actions = []

    def add(*, title, scope, category, incidents_n, operator_minutes, mission_damaging,
            high_severity, effectiveness, effort, effort_units, confidence, owner,
            evidence, action):
        weekly_op = operator_minutes / weeks
        base_saved = weekly_op * effectiveness
        missions_per_week = (len(missions) / weeks) if missions else 700
        actions.append({
            "title": title, "scope": scope, "site": scope, "zone": "", "checkpoint": "",
            "category": category, "incidents": incidents_n,
            "operator_minutes": operator_minutes,
            "mission_damaging": mission_damaging, "high_severity": high_severity,
            "action": action, "owner": owner, "evidence": evidence,
            "effectiveness_assumption": effectiveness, "effort": effort,
            "effort_units": effort_units, "evidence_confidence": confidence,
            "observed_operator_minutes_per_week": weekly_op,
            "expected_operator_minutes_saved_per_week": {
                "low": base_saved * .55, "base": base_saved, "high": base_saved * 1.35},
            "expected_incidents_avoided_per_week": incidents_n / weeks * effectiveness,
            "expected_sla_gain_pp_per_week": (
                mission_damaging / weeks * effectiveness / missions_per_week * 100),
            "priority_score": base_saved * confidence / effort_units,
            "validation_plan": ("Pre-register 4-week before/after incident rate with exposure denominator, "
                                "operator minutes/week, completion and SLA; require no safety regression."),
        })

    if missions and incidents:
        by_id = {m["mission_id"]: m for m in missions}
        systemic = [
            ("Shift-change route-clearance program", "Fleet-wide, 06:00 and 14:00",
             "environment_change",
             [i for i in incidents if i["category"] in {"environment_change", "customer_process"}
              and int(by_id[i["mission_id"]]["shift_start_hour"]) in {6, 14}],
             .35, "Medium", 3, .95, "Customer site operations + deployment TPM",
             "confirmed_comparison",
             "Named route-clearance owner at each shift change, staging exclusion zones, pre-dispatch route check, and escalation timer."),
            ("Customer access readiness system", "Fleet-wide",
             "customer_process",
             [i for i in incidents if i["category"] == "customer_process"],
             .34, "Low-Medium", 2, .90, "Customer site operations",
             "confirmed_pareto",
             "Readiness confirmation for gates/escorts/work areas, named access owner, and access-failure escalation SLA."),
            ("Hardware preventive-maintenance and field-swap program", "Fleet-wide robot cohort",
             "hardware", [i for i in incidents if i["category"] == "hardware"],
             .38, "Medium", 3, .82, "Field operations", "confirmed_pareto",
             "Health-triggered inspection, spare robot/parts coverage, and field-swap SLA for motor and related faults."),
            ("Degraded-battery cohort intervention", "Robots with battery health below 85%",
             "battery_power",
             [i for i in incidents if i["category"] == "battery_power"
              and float(by_id[i["mission_id"]]["battery_health_pct"]) < 85],
             .50, "Low-Medium", 2, .86, "Field operations", "cohort_signal",
             "Replace or restrict degraded batteries, raise dispatch charge reserve, and audit charging docks."),
            ("Priority dispatch and dock-congestion control", "Priority missions and congested docks",
             "traffic_congestion",
             [i for i in incidents if i["category"] == "traffic_congestion"],
             .36, "Low-Medium", 2, .88, "Deployment operations", "confirmed_pareto",
             "Stagger dispatch, reserve dock windows, protect priority lanes, and use congestion-aware assignment."),
        ]
        for title, scope, cat, subset, eff, effort, units, conf, owner, evidence, action in systemic:
            if subset:
                add(title=title, scope=scope, category=cat, incidents_n=len(subset),
                    operator_minutes=sum(float(i["operator_minutes"]) for i in subset),
                    mission_damaging=sum(i["mission_impact"] in {"partial", "aborted"} for i in subset),
                    high_severity=sum(i["severity"] in {"SEV 1", "SEV 2"} for i in subset),
                    effectiveness=eff, effort=effort, effort_units=units, confidence=conf,
                    owner=owner, evidence=evidence, action=action)

    candidates = [h for h in hotspots if h["evidence"] == "confirmed_screen"][:10]
    for h in candidates:
        action, effectiveness, effort, effort_units = ACTION_LIBRARY[h["category"]]
        confidence = .92 if h["q_value_bh"] < .01 else .80
        add(title=f"{h['site']} {h['zone']} {h['checkpoint']} {h['category'].replace('_', ' ')} fix",
            scope=f"{h['site']} / {h['zone']} / {h['checkpoint']}", category=h["category"],
            incidents_n=h["incidents"], operator_minutes=h["operator_minutes"],
            mission_damaging=h["mission_damaging"], high_severity=h["high_severity"],
            effectiveness=effectiveness, effort=effort, effort_units=effort_units,
            confidence=confidence, owner=h["owner"], evidence=h["evidence"], action=action)
        actions[-1].update({"site": h["site"], "zone": h["zone"], "checkpoint": h["checkpoint"],
                            "exposure_checkpoint_visits": h["exposure_checkpoint_visits"],
                            "observed_expected_ratio": h["observed_expected_ratio"],
                            "q_value_bh": h["q_value_bh"]})
    actions.sort(key=lambda r: -r["priority_score"])
    for idx, action in enumerate(actions, 1):
        action["rank"] = idx
    return actions

def data_quality(missions, incidents, events):
    mission_ids = [m["mission_id"] for m in missions]
    mission_set = set(mission_ids)
    checks = {
        "duplicate_mission_ids": len(mission_ids) - len(mission_set),
        "incidents_missing_mission": sum(i["mission_id"] not in mission_set for i in incidents),
        "events_missing_mission": sum(e["mission_id"] not in mission_set for e in events),
        "checkpoint_completed_gt_scheduled": sum(
            int(m["checkpoints_completed"]) > int(m["checkpoints_scheduled"]) for m in missions),
        "negative_operator_minutes": sum(float(i["operator_minutes"]) < 0 for i in incidents),
        "auto_recovered_with_operator_minutes": sum(
            as_bool(i["auto_recovered"]) and float(i["operator_minutes"]) > 0 for i in incidents),
        "intervention_without_operator_minutes": sum(
            as_bool(i["intervention_required"]) and float(i["operator_minutes"]) <= 0 for i in incidents),
        "mission_incident_count_mismatch": 0,
        "mission_intervention_count_mismatch": 0,
        "finish_before_scheduled": sum(m["finish_time"] < m["scheduled_start"] for m in missions),
        "rates_outside_0_1": sum(not (0 <= float(m[f]) <= 1) for m in missions for f in
                                 ["demand_level", "site_activity", "congestion_forecast",
                                  "network_quality", "localization_quality", "lighting_quality", "dust_level"]),
    }
    inc_counts = Counter(i["mission_id"] for i in incidents)
    int_counts = Counter(i["mission_id"] for i in incidents if as_bool(i["intervention_required"]))
    checks["mission_incident_count_mismatch"] = sum(
        int(m["incident_count"]) != inc_counts[m["mission_id"]] for m in missions)
    checks["mission_intervention_count_mismatch"] = sum(
        int(m["intervention_count"]) != int_counts[m["mission_id"]] for m in missions)
    return {"checks": checks, "passed": all(v == 0 for v in checks.values()),
            "mission_rows": len(missions), "incident_rows": len(incidents), "event_rows": len(events)}
