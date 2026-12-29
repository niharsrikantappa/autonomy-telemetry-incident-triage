#!/usr/bin/env python3
"""Build SQLite, run SQL, compute v2 analytics, charts, dashboard, reports, PDF."""
from __future__ import annotations

import base64
import csv
import html
import json
import sqlite3
import textwrap
import time
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch

from analytics import (
    OPERATOR_RATE, PLATFORM_COST_PER_MISSION, bootstrap_mission_kpis,
    category_pareto, changepoint_scan, corrective_actions, data_quality,
    headline_kpis, hotspot_scan, key_comparisons, repeat_clusters,
    risk_model, stratified, weekly_trend,
)
from triage import detect_repeat_failures

ROOT = Path(__file__).resolve().parents[1]
DATA, SQL, MEDIA, REPORTS, DOCS = ROOT / "data", ROOT / "sql", ROOT / "media", ROOT / "reports", ROOT / "docs"
NAVY, TEAL, ORANGE, GRAY, RED = "#17365D", "#0F766E", "#D97706", "#64748B", "#B42318"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.titlesize": 12,
                     "axes.labelsize": 10, "axes.edgecolor": "#CBD5E1",
                     "axes.grid": True, "grid.color": "#E2E8F0", "grid.linewidth": .6})


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pct(v, digits=1): return f"{v * 100:.{digits}f}%"
def pp(v, digits=1): return f"{v * 100:+.{digits}f} pp"
def money(v): return f"${v:,.2f}"
def label(s): return str(s).replace("_", " ")


def build_database(missions, incidents, events):
    db_path = DATA / "telemetry.db"
    if db_path.exists(): db_path.unlink()
    conn = sqlite3.connect(db_path); conn.row_factory = sqlite3.Row
    conn.executescript((SQL / "01_schema.sql").read_text(encoding="utf-8"))
    for table, rows in [("missions", missions), ("incidents", incidents),
                        ("telemetry_events", events)]:
        cols = list(rows[0].keys())
        conn.executemany(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
            [tuple(r[c] for c in cols) for r in rows])
    conn.commit()
    results = {}
    for path in sorted(SQL.glob("0[2-9]_*.sql")):
        uncommented = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines()
                                if not line.strip().startswith("--"))
        statements = [s.strip() for s in uncommented.split(";") if s.strip()]
        results[path.name] = []
        for statement in statements:
            query = statement.strip()
            if query:
                results[path.name].append([dict(r) for r in conn.execute(query).fetchall()])
    conn.close()
    return results


def save_fig(fig, name):
    fig.tight_layout(); fig.savefig(MEDIA / name, dpi=180, bbox_inches="tight"); plt.close(fig)


def make_charts(summary):
    MEDIA.mkdir(parents=True, exist_ok=True)
    pareto, weekly = summary["category_pareto"], summary["weekly_trend"]
    # 1 burden Pareto
    fig, ax = plt.subplots(figsize=(9, 5.2))
    rows = pareto[::-1]
    ax.barh([label(r["category"]) for r in rows], [r["operator_minutes"] for r in rows], color=TEAL)
    ax.set_xlabel("Operator minutes over 18 weeks"); ax.set_title("Operator-burden Pareto by failure category")
    for i, r in enumerate(rows):
        ax.text(r["operator_minutes"] + 180, i, f"{r['operator_minutes']:,.0f} ({pct(r['operator_burden_share'])})", va="center", fontsize=8.5)
    ax.set_xlim(0, max(r["operator_minutes"] for r in rows) * 1.24); save_fig(fig, "failure_pareto.png")
    # 2 weekly trend
    fig, ax1 = plt.subplots(figsize=(9, 4.8)); weeks = [r["week"] for r in weekly]
    ax1.plot(weeks, [r["interventions_per_task"] for r in weekly], marker="o", color=ORANGE, label="Interventions/task")
    ax1.set_xlabel("Week"); ax1.set_ylabel("Interventions per task", color=ORANGE); ax1.set_xticks(weeks)
    ax2 = ax1.twinx(); ax2.grid(False)
    ax2.plot(weeks, [r["sla_rate"] * 100 for r in weekly], marker="s", color=NAVY, label="SLA %")
    ax2.set_ylabel("SLA attainment (%)", color=NAVY)
    for x, txt in [(6.5, "2.4 rollout"), (9.5, "CP-07 fix"), (12.5, "2.5 rollout")]:
        ax1.axvline(x, color=GRAY, ls="--", lw=1); ax1.text(x + .08, ax1.get_ylim()[1] * .96, txt, fontsize=7.5, color=GRAY, rotation=90, va="top")
    ax1.set_title("Weekly intervention rate and SLA attainment"); save_fig(fig, "weekly_trend.png")
    # 3 site-zone heatmap
    heat = summary["site_zone_heatmap"]
    matrix = np.array([[heat[s][z] for z in heat[s]] for s in heat])
    fig, ax = plt.subplots(figsize=(9, 5.4))
    im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
    ax.set_xticks([])
    ax.set_yticks(range(len(heat)), list(heat.keys()))
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            ax.text(j, i, f"{list(heat.values())[i].keys().__iter__().__next__() if False else list(list(heat.values())[i].keys())[j]}\n{matrix[i,j]:.3f}", ha="center", va="center", fontsize=8.5,
                    color="white" if matrix[i, j] > np.nanmax(matrix) * .72 else NAVY)
    ax.set_title("Interventions per task by site and zone")
    fig.colorbar(im, ax=ax, label="Interventions/task"); save_fig(fig, "site_zone_heatmap.png")
    # 4 hotspots
    top = summary["hotspots_confirmed"][:8][::-1]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    labels = [f"{r['site'].split()[0]} {r['zone']} {r['checkpoint']}\n{label(r['category'])}" for r in top]
    ax.barh(labels, [r["observed_expected_ratio"] for r in top], color=NAVY)
    ax.set_xlabel("Observed / expected incidents (exposure-adjusted)"); ax.set_title("Confirmed hotspot screen (BH q < 0.05)")
    for i, r in enumerate(top): ax.text(r["observed_expected_ratio"] + .7, i, f"{r['observed_expected_ratio']:.1f}x", va="center", fontsize=8.5)
    save_fig(fig, "hotspots.png")
    # 5 fix validation
    comps = summary["key_comparisons"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.6), sharey=True)
    for ax, key, title in [(axes[0], "harbor_cp07_localization_fix", "Harbor CP-07 localization"),
                           (axes[1], "summit_cp12_connectivity_remediation", "Summit CP-12 connectivity")]:
        c = comps[key]; rates = [c["a_rate"] * 100, c["b_rate"] * 100]
        errs = [[rates[0] - c["a_wilson95"][0] * 100, c["a_wilson95"][1] * 100 - rates[0]],
                [rates[1] - c["b_wilson95"][0] * 100, c["b_wilson95"][1] * 100 - rates[1]]]
        ax.bar(["Before", "After"], rates, color=[GRAY, TEAL], yerr=np.array(errs).T, capsize=5)
        ax.set_title(title); ax.set_ylabel("Incidents per mission (%)")
        for i, v in enumerate(rates): ax.text(i, v + .7, f"{v:.1f}%", ha="center", fontweight="bold")
    fig.suptitle("Pre-specified fix validation with Wilson 95% intervals", fontweight="bold")
    save_fig(fig, "fix_validation.png")
    # 6 shift/demand
    shift = summary["stratification"]["shift"]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = np.arange(len(shift))
    ax.bar(x - .18, [r["interventions_per_task"] for r in shift], width=.36, color=ORANGE, label="Interventions/task")
    ax.bar(x + .18, [r["operator_minutes_per_completed"] for r in shift], width=.36, color=NAVY, label="Operator min/completed")
    ax.set_xticks(x, [r["group"] for r in shift]); ax.set_title("Shift pattern: intervention rate and operator burden")
    ax.legend(frameon=False); save_fig(fig, "shift_pattern.png")
    # 7 risk model ROC + calibration
    risk = summary["risk_model"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.6))
    axes[0].plot([r["fpr"] for r in risk["roc"]], [r["tpr"] for r in risk["roc"]], color=TEAL, lw=2)
    axes[0].plot([0, 1], [0, 1], color=GRAY, ls="--"); axes[0].set_xlabel("False positive rate")
    axes[0].set_ylabel("True positive rate"); axes[0].set_title(f"Temporal test ROC (AUC {risk['test_auc']:.3f})")
    cal = risk["calibration"]
    axes[1].plot([r["mean_predicted"] for r in cal], [r["observed_rate"] for r in cal], marker="o", color=NAVY)
    axes[1].plot([0, .25], [0, .25], color=GRAY, ls="--")
    axes[1].set_xlabel("Mean predicted intervention risk"); axes[1].set_ylabel("Observed rate")
    axes[1].set_title("Calibration on weeks 13-18")
    save_fig(fig, "risk_model.png")
    # 8 action backlog sensitivity
    actions = summary["corrective_actions"][:8][::-1]
    fig, ax = plt.subplots(figsize=(9, 5.4))
    base = np.array([a["expected_operator_minutes_saved_per_week"]["base"] for a in actions])
    low = np.array([a["expected_operator_minutes_saved_per_week"]["low"] for a in actions])
    high = np.array([a["expected_operator_minutes_saved_per_week"]["high"] for a in actions])
    ax.barh([textwrap.shorten(a["title"], 48) for a in actions], base, color=TEAL,
            xerr=[base - low, high - base], capsize=4)
    ax.set_xlabel("Expected operator minutes saved per week (planning estimate)")
    ax.set_title("Corrective-action backlog with low/base/high sensitivity")
    save_fig(fig, "action_backlog.png")
    # Backward-compatible operator burden chart
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.bar(weeks, [r["operator_minutes"] for r in weekly], color=TEAL)
    ax.set_xlabel("Week"); ax.set_ylabel("Operator minutes"); ax.set_xticks(weeks)
    ax.set_title("Operator burden by week"); save_fig(fig, "operator_burden.png")


def site_zone_heatmap(missions):
    sites = {}
    for site in sorted({m["site"] for m in missions}):
        zones = []
        for m in missions:
            if m["site"] == site and m["zone"] not in zones: zones.append(m["zone"])
        sites[site] = {}
        for zone in zones:
            subset = [m for m in missions if m["site"] == site and m["zone"] == zone]
            sites[site][zone] = sum(int(m["intervention_count"]) for m in subset) / len(subset)
    return sites


def write_csv(path, rows):
    if not rows: return
    flat = []
    for row in rows:
        item = {}
        for k, v in row.items():
            item[k] = json.dumps(v) if isinstance(v, (dict, list)) else v
        flat.append(item)
    fields = []
    for row in flat:
        for k in row:
            if k not in fields: fields.append(k)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator='\n'); w.writeheader(); w.writerows(flat)


def action_table_md(actions, limit=10):
    lines = ["| Rank | Action | Scope | Owner | Expected operator min/week saved (low/base/high) | Effort | Evidence |",
             "|---:|---|---|---|---:|---|---|"]
    for a in actions[:limit]:
        e = a["expected_operator_minutes_saved_per_week"]
        lines.append(f"| {a['rank']} | {a['title']} | {a['scope']} | {a['owner']} | "
                     f"{e['low']:.1f} / {e['base']:.1f} / {e['high']:.1f} | {a['effort']} | {label(a['evidence'])} |")
    return "\n".join(lines)


def write_reports(summary):
    k, c, risk = summary["kpis"], summary["key_comparisons"], summary["risk_model"]
    pareto, actions = summary["category_pareto"], summary["corrective_actions"]
    boot = summary["bootstrap_ci95"]
    top2_share = sum(r["operator_burden_share"] for r in pareto[:2])
    harbor, summit, shift = c["harbor_cp07_localization_fix"], c["summit_cp12_connectivity_remediation"], c["shift_change_blockages"]
    findings = f"""# Autonomy Telemetry and Incident Triage Findings (v2)

**Author:** Nihar Srikantappa  
**Dataset:** Deterministic synthetic operations telemetry, 18 weeks, five sites, 15 zones, 20 robots
**Scale:** {k['scheduled_missions']:,} missions, {k['incidents']:,} incidents, {k['operator_interventions']:,} operator interventions, {k['telemetry_events']:,} telemetry events
**Scope:** Synthetic data for deployment analytics. Not customer or production robot telemetry.

## Executive decision summary

Completion was {pct(k['completion_rate'])} (Wilson 95% CI {pct(k['completion_wilson95'][0])} to {pct(k['completion_wilson95'][1])}) and SLA attainment was {pct(k['sla_rate'])} ({pct(k['sla_wilson95'][0])} to {pct(k['sla_wilson95'][1])}). The fleet recorded {k['interventions_per_task']:.3f} operator interventions per task and {k['interventions_per_operating_hour']:.3f} per operating hour. Auto-recovery handled {pct(k['auto_recovery_rate'])} of incidents. Operator burden was {k['operator_minutes_per_completed']:.2f} minutes per completed inspection; cost was {money(k['cost_per_completed'])} per completed inspection under explicit assumptions of ${OPERATOR_RATE:.0f}/hour loaded operator cost and ${PLATFORM_COST_PER_MISSION:.0f} platform allocation per scheduled mission.

The central finding is operational, not purely algorithmic: environment change and customer process together account for {pct(top2_share)} of operator burden. Expansion should therefore be gated on site readiness and shift-change route clearance as much as autonomy software quality.

## Headline KPIs and uncertainty

| KPI | Estimate | 95% interval |
|---|---:|---:|
| Completion | {pct(k['completion_rate'])} | {pct(boot['completion'][0])} to {pct(boot['completion'][1])} (mission bootstrap) |
| SLA attainment | {pct(k['sla_rate'])} | {pct(boot['sla'][0])} to {pct(boot['sla'][1])} (mission bootstrap) |
| Checkpoint completion | {pct(k['checkpoint_completion_rate'])} | {pct(boot['checkpoint_completion'][0])} to {pct(boot['checkpoint_completion'][1])} |
| Interventions/task | {k['interventions_per_task']:.3f} | {boot['interventions_per_task'][0]:.3f} to {boot['interventions_per_task'][1]:.3f} |
| Interventions/operating hour | {k['interventions_per_operating_hour']:.3f} | {boot['interventions_per_operating_hour'][0]:.3f} to {boot['interventions_per_operating_hour'][1]:.3f} |
| Operator min/completed | {k['operator_minutes_per_completed']:.2f} | {boot['operator_minutes_per_completed'][0]:.2f} to {boot['operator_minutes_per_completed'][1]:.2f} |
| Cost/completed | {money(k['cost_per_completed'])} | {money(boot['cost_per_completed'][0])} to {money(boot['cost_per_completed'][1])} |
| Auto-recovery | {pct(k['auto_recovery_rate'])} | {pct(k['auto_recovery_wilson95'][0])} to {pct(k['auto_recovery_wilson95'][1])} (Wilson) |
| Fleet utilization | {pct(k['fleet_utilization'])} | Denominator: {k['available_fleet_hours']:,} available fleet-hours |

Restore time is skewed: mean {k['mean_restore_minutes']:.1f} minutes, median {k['median_restore_minutes']:.1f}, p90 {k['p90_restore_minutes']:.1f}. For incidents requiring an operator, mean restore was {k['mean_intervention_restore_minutes']:.1f} minutes and median {k['median_intervention_restore_minutes']:.1f}.

## What is driving burden?

{chr(10).join(f"- **{label(r['category'])}:** {r['incidents']:,} incidents, {r['operator_minutes']:,.1f} operator minutes ({pct(r['operator_burden_share'])} of burden), {pct(r['auto_recovery_rate'])} auto-recovery. Owner: {r['owner']}." for r in pareto)}

Incident count alone would misrank the work. Connectivity and perception generate many incidents but mostly auto-recover; environment, customer-process, and hardware incidents consume disproportionate operator time.

## Confirmed patterns and effect sizes

- **Shift-change blockages:** {pct(shift['b_rate'])} of shift-change missions had an environment/customer blockage versus {pct(shift['a_rate'])} at mid shift, a difference of {pp(shift['difference_b_minus_a'])} (95% CI {pp(shift['difference_ci95'][0])} to {pp(shift['difference_ci95'][1])}; relative risk {shift['relative_risk_b_vs_a']:.2f}).
- **Harbor CP-07 localization fix:** incident rate fell from {pct(harbor['a_rate'])} per North Deck mission in weeks 1-9 to {pct(harbor['b_rate'])} in weeks 10-18 ({pp(harbor['difference_b_minus_a'])}; 95% CI {pp(harbor['difference_ci95'][0])} to {pp(harbor['difference_ci95'][1])}; relative risk {harbor['relative_risk_b_vs_a']:.2f}). The exploratory changepoint scan also selected the split after week {summary['changepoint']['best_split']['split_after_week']}, but confirmation uses the pre-specified week-10 comparison.
- **Summit CP-12 connectivity remediation:** rate fell from {pct(summit['a_rate'])} to {pct(summit['b_rate'])} per Utilities mission ({pp(summit['difference_b_minus_a'])}; relative risk {summit['relative_risk_b_vs_a']:.2f}). Residual risk remains high enough to keep infrastructure remediation open.
- **Priority SLA:** priority missions attained SLA at {pct(c['priority_sla']['b_rate'])} versus {pct(c['priority_sla']['a_rate'])} for routine missions. Priority work needs dispatch protection, not merely a tighter deadline.
- **Software cohorts are exploratory:** staggered rollout confounds version with calendar time and site mix. Version comparisons should not be read as causal release effects without a controlled rollout or difference-in-differences design.

## Hotspot screen

The scan tested site/zone/checkpoint/category cells with at least 80 checkpoint visits and eight incidents. Expected counts use fleet-wide category rate per checkpoint visit; Benjamini-Hochberg q-values control false discovery across the screen. {len(summary['hotspots_confirmed'])} cells met q < 0.05 and observed/expected ratio at least 1.5.

{chr(10).join(f"- **{h['site']} / {h['zone']} / {h['checkpoint']} / {label(h['category'])}:** {h['incidents']} incidents vs {h['expected_incidents']:.1f} expected ({h['observed_expected_ratio']:.1f}x), {h['operator_minutes']:.1f} operator minutes, q={h['q_value_bh']:.2g}." for h in summary['hotspots_confirmed'])}

Exploratory cells remain in `reports/hotspot_scan.csv`; they are investigation leads, not confirmed defects.

## Early-warning risk score

An interpretable logistic model predicts whether a mission will require operator intervention using only pre-dispatch features. Training used weeks 1-12 ({risk['train_n']:,} missions); temporal testing used weeks 13-18 ({risk['test_n']:,}). Test AUC was {risk['test_auc']:.3f}, Brier score {risk['test_brier']:.3f} versus {risk['baseline_brier']:.3f} for the train base-rate forecast. At the train top-20% risk threshold, precision was {pct(risk['test_metrics_at_threshold']['precision'])}, recall {pct(risk['test_metrics_at_threshold']['recall'])}, and specificity {pct(risk['test_metrics_at_threshold']['specificity'])}. The highest-risk decile had a {pct(risk['top_decile']['observed_intervention_rate'])} observed intervention rate, {risk['top_decile']['lift_vs_base']:.2f}x the test base rate, and captured {pct(risk['top_decile']['share_of_interventions_captured'])} of interventions.

Use the score to pre-position operator coverage, stagger dispatch, or run readiness checks. Do not use it as a causal explanation or production ML claim. Leakage controls exclude status, SLA, duration, incident counts, operator minutes, traffic delay, end battery, and findings.

## Corrective-action backlog

{action_table_md(actions)}

Savings are planning estimates with low/base/high sensitivity. Systemic programs and hotspot fixes overlap, so savings are not additive. Each action requires a pre-registered validation window with exposure denominators, operator minutes, completion, SLA, and safety checks.

## Expansion gate recommendation

Do not expand solely because completion exceeds a threshold. Require four consecutive weeks with: intervention rate and operator minutes inside the staffing budget; no unresolved SEV 1 pattern; confirmed hotspots owned with validation dates; priority SLA protected during shift change; and site-readiness compliance measured directly. The current synthetic fleet is technically productive but operationally exposed at shift change and customer-access boundaries.

## Limitations

- Synthetic injected patterns demonstrate method, not real-world prevalence or customer ROI.
- Event telemetry is lifecycle/state level; no raw sensor, map, SLAM, or control data.
- Hotspot expected counts assume a fleet-wide category baseline and do not prove root cause.
- Software-version comparisons are calendar-confounded by staggered rollout.
- Risk model performance is temporal within the same synthetic generating process; site holdout AUC was {risk['site_holdout_mesa_energy']['auc']:.3f} for Mesa Energy.
- Cost excludes robot capital, parts, customer labor, facilities, and support overhead beyond stated allocations.
"""
    (REPORTS / "findings-report.md").write_text(findings, encoding="utf-8")

    backlog = "# Corrective-Action Backlog\n\n" + action_table_md(actions, 20) + """

## Ranking method

Priority score = expected base operator minutes saved per week × evidence confidence ÷ effort units.
Effectiveness assumptions are explicit planning inputs. Low/base/high sensitivity uses 0.55x, 1.0x,
and 1.35x the base saving. Programs overlap hotspot fixes; do not sum savings across rows.

## Validation standard

For each action, pre-register the exposure denominator, baseline window, success threshold,
operator-minute budget, completion/SLA guardrails, and safety stop rule before implementation.
Report the after period with Wilson or bootstrap intervals and retain exploratory findings separately
from confirmed improvements.
"""
    (REPORTS / "corrective-action-backlog.md").write_text(backlog, encoding="utf-8")


def write_readme(summary):
    k, c, risk, pareto, actions = (summary["kpis"], summary["key_comparisons"],
                                  summary["risk_model"], summary["category_pareto"],
                                  summary["corrective_actions"])
    top2 = sum(r["operator_burden_share"] for r in pareto[:2])
    readme = f"""# Autonomy Telemetry and Incident Triage Analyzer

Decision-grade autonomy operations analytics that turns mission, incident, and event telemetry into deployment KPIs, exposure-adjusted hotspots, fix validation, intervention-risk scoring, and a prioritized corrective-action backlog.

**V2 headline:** {k['scheduled_missions']:,} missions across five sites, 15 zones, and 20 robots over 18 weeks; {k['incidents']:,} incidents; {k['operator_interventions']:,} operator interventions; and {k['telemetry_events']:,} lifecycle/state telemetry events.

![Operator-burden Pareto](media/failure_pareto.png)

## Executive results

| Metric | Result |
|---|---:|
| Completion | {pct(k['completion_rate'])} |
| SLA attainment | {pct(k['sla_rate'])} |
| Checkpoint completion | {pct(k['checkpoint_completion_rate'])} |
| Incidents / task | {k['incidents_per_task']:.3f} |
| Operator interventions / task | {k['interventions_per_task']:.3f} |
| Interventions / operating hour | {k['interventions_per_operating_hour']:.3f} |
| Auto-recovery | {pct(k['auto_recovery_rate'])} |
| Median / p90 restore time | {k['median_restore_minutes']:.1f} / {k['p90_restore_minutes']:.1f} min |
| Operator minutes / completed inspection | {k['operator_minutes_per_completed']:.2f} |
| Cost / completed inspection | {money(k['cost_per_completed'])} |
| Fleet utilization | {pct(k['fleet_utilization'])} |
| Findings acted on | {k['findings_acted_on']:,} of {k['findings']:,} ({pct(k['findings_action_rate'])}) |

Cost uses explicit planning assumptions: ${OPERATOR_RATE:.0f} loaded operator cost per hour and ${PLATFORM_COST_PER_MISSION:.0f} platform allocation per scheduled mission. Intervals and denominators are in the findings report.

## Key findings

- **Site operations dominate burden.** Environment change and customer process account for {pct(top2)} of operator minutes, even though several autonomy categories generate frequent but mostly auto-recovered incidents.
- **Shift change is the operating fault line.** Environment/customer blockages affected {pct(c['shift_change_blockages']['b_rate'])} of shift-change missions versus {pct(c['shift_change_blockages']['a_rate'])} at mid shift (relative risk {c['shift_change_blockages']['relative_risk_b_vs_a']:.2f}).
- **Fix validation works when denominators are explicit.** Harbor CP-07 localization fell from {pct(c['harbor_cp07_localization_fix']['a_rate'])} to {pct(c['harbor_cp07_localization_fix']['b_rate'])} incidents per North Deck mission after week 9. Summit CP-12 connectivity fell from {pct(c['summit_cp12_connectivity_remediation']['a_rate'])} to {pct(c['summit_cp12_connectivity_remediation']['b_rate'])} after remediation, with residual risk still open.
- **Priority SLA needs protection.** Priority missions attained SLA at {pct(c['priority_sla']['b_rate'])} versus {pct(c['priority_sla']['a_rate'])} for routine missions.
- **Early warning is useful but modest.** A pre-dispatch logistic score achieved temporal-test AUC {risk['test_auc']:.3f}; the highest-risk decile had {risk['top_decile']['lift_vs_base']:.2f}x the base intervention rate. It is a staffing/readiness triage aid, not production ML.

![Fix validation](media/fix_validation.png)

![Risk model performance](media/risk_model.png)

## Top corrective actions

{action_table_md(actions, 6)}

Expected savings are planning estimates with sensitivity ranges in the backlog. Systemic programs overlap hotspot fixes, so savings are not additive.

![Corrective-action backlog](media/action_backlog.png)

## Portfolio sequence

1. [Autonomous Site Inspection Deployment Simulator](https://github.com/niharsrikantappa/autonomous-site-inspection-simulator): how autonomy missions fail, recover, and scale across a fleet.
2. [90-Day Autonomous Inspection Pilot Plan](https://github.com/niharsrikantappa/autonomous-inspection-pilot-plan): how to deploy with a customer.
3. **Autonomy Telemetry and Incident Triage Analyzer:** how to diagnose operations and decide what to fix first.

## Architecture

```text
src/generate_data.py
  -> data/missions.csv              (12,600 mission/task records)
  -> data/interventions.csv         (incident-level records; intervention flag explicit)
  -> data/telemetry_events.csv      (lifecycle/state events)
  -> data/ground_truth.json         (audit only; not used by analysis)

src/analyze.py + src/analytics.py + src/triage.py
  -> data/telemetry.db              (SQLite)
  -> sql/*.sql                      (KPIs, Pareto, hotspots, economics, fix validation)
  -> reports/summary.json
  -> reports/findings-report.md
  -> reports/corrective-action-backlog.md
  -> reports/hotspot_scan.csv
  -> media/*.png
  -> dashboard.html
  -> Autonomy_Telemetry_Incident_Triage_Analyzer.pdf
```

## Run

Requirements: Python 3.10+, NumPy, and matplotlib. SQLite is included with Python.

```bash
python3 src/run_all.py
python3 -m unittest discover -s tests -v
```

Open `dashboard.html` for the standalone executive dashboard.

## Scope and limitations

- Deterministic synthetic telemetry with documented injected patterns; not customer or production robot data.
- Event records are lifecycle/state telemetry, not raw LiDAR, camera, SLAM, map, or motor-control data.
- Hotspots use checkpoint-visit exposure, expected counts, and Benjamini-Hochberg FDR; they identify investigation targets, not proven root causes.
- Software-version cohorts are staggered and calendar-confounded, so version effects are exploratory.
- Risk scoring uses only pre-dispatch features and temporal validation; it is an interpretable triage scorecard, not a causal or production ML system.
- Corrective-action savings require validation after implementation.

## Documentation

- [Findings report](reports/findings-report.md)
- [Corrective-action backlog](reports/corrective-action-backlog.md)
- [Data dictionary](docs/data-dictionary.md)
- [Telemetry schema and event taxonomy](docs/telemetry-schema.md)
- [KPI definitions](docs/kpi-definitions.md)
- [Triage rules](docs/triage-rules.md)
- [Methods and statistical notes](docs/methods.md)
- [Ground truth and synthetic design](docs/ground-truth.md)
"""
    (ROOT / "README.md").write_text(readme, encoding="utf-8")


def write_dashboard(summary):
    k, risk, pareto, actions = summary["kpis"], summary["risk_model"], summary["category_pareto"], summary["corrective_actions"]
    def img(name, alt):
        return f'<img alt="{html.escape(alt)}" src="data:image/png;base64,{base64.b64encode((MEDIA/name).read_bytes()).decode()}">'
    cards = [("Completion", pct(k["completion_rate"])), ("SLA", pct(k["sla_rate"])),
             ("Interventions/task", f"{k['interventions_per_task']:.3f}"),
             ("Auto-recovery", pct(k["auto_recovery_rate"])),
             ("Operator min/completed", f"{k['operator_minutes_per_completed']:.2f}"),
             ("Cost/completed", money(k["cost_per_completed"])),
             ("Risk model AUC", f"{risk['test_auc']:.3f}"),
             ("Fleet utilization", pct(k["fleet_utilization"]))]
    card_html = "".join(f'<div class="card"><span>{html.escape(a)}</span><strong>{html.escape(b)}</strong></div>' for a, b in cards)
    pareto_rows = "".join(f"<tr><td>{label(r['category'])}</td><td>{r['incidents']:,}</td><td>{r['operator_minutes']:,.0f}</td><td>{pct(r['operator_burden_share'])}</td><td>{pct(r['auto_recovery_rate'])}</td><td>{html.escape(r['owner'])}</td></tr>" for r in pareto)
    action_rows = "".join(f"<tr><td>{a['rank']}</td><td>{html.escape(a['title'])}</td><td>{html.escape(a['owner'])}</td><td>{a['expected_operator_minutes_saved_per_week']['base']:.1f}</td><td>{a['effort']}</td><td>{label(a['evidence'])}</td></tr>" for a in actions[:10])
    hotspot_rows = "".join(f"<tr><td>{html.escape(h['site'])} / {html.escape(h['zone'])} / {h['checkpoint']}</td><td>{label(h['category'])}</td><td>{h['incidents']}</td><td>{h['expected_incidents']:.1f}</td><td>{h['observed_expected_ratio']:.1f}x</td><td>{h['operator_minutes']:.0f}</td></tr>" for h in summary["hotspots_confirmed"])
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Autonomy Telemetry and Incident Triage Dashboard v2</title><style>
body{{font-family:Inter,Arial,sans-serif;margin:0;background:#f4f7f9;color:#172033}}header{{background:#17365d;color:#fff;padding:30px 38px}}main{{max-width:1220px;margin:auto;padding:24px}}h1{{margin:0 0 8px}}h2{{color:#17365d;margin-top:34px}}.sub{{color:#d7e6f2}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:14px}}.card,.panel{{background:#fff;border:1px solid #dbe4ea;border-radius:14px;padding:18px;box-shadow:0 2px 8px #0001}}.card span{{display:block;color:#64748b;font-size:13px}}.card strong{{font-size:28px;color:#17365d}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:18px}}img{{width:100%;height:auto}}table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{text-align:left;padding:9px;border-bottom:1px solid #e2e8f0;vertical-align:top}}th{{color:#17365d}}.note{{background:#e8f3f1;border-left:5px solid #0f766e;padding:16px;border-radius:8px}}footer{{color:#64748b;padding:28px 38px}}
</style></head><body><header><h1>Autonomy Telemetry and Incident Triage</h1><div class="sub">V2 · 18 weeks · five sites · 20 robots · {k['scheduled_missions']:,} missions · {k['telemetry_events']:,} events</div></header><main>
<p class="note"><strong>Scope:</strong> deterministic synthetic operations telemetry. Not customer or production robot data. Injected ground truth is documented separately and is not used to discover findings.</p>
<h2>Executive scorecard</h2><section class="cards">{card_html}</section>
<p>{k['completed_missions']:,} completed · {k['partial_missions']:,} partial · {k['aborted_missions']:,} aborted · {k['incidents']:,} incidents · {k['operator_interventions']:,} operator interventions · {k['operating_hours']:,.1f} operating hours.</p>
<div class="grid">
<section class="panel"><h2>Operator-burden Pareto</h2>{img('failure_pareto.png','Pareto')}</section>
<section class="panel"><h2>Weekly trend</h2>{img('weekly_trend.png','Weekly trend')}</section>
<section class="panel"><h2>Site-zone heat map</h2>{img('site_zone_heatmap.png','Heat map')}</section>
<section class="panel"><h2>Confirmed hotspots</h2>{img('hotspots.png','Hotspots')}</section>
<section class="panel"><h2>Fix validation</h2>{img('fix_validation.png','Fix validation')}</section>
<section class="panel"><h2>Shift pattern</h2>{img('shift_pattern.png','Shift pattern')}</section>
<section class="panel"><h2>Risk model</h2>{img('risk_model.png','Risk model')}</section>
<section class="panel"><h2>Action backlog</h2>{img('action_backlog.png','Action backlog')}</section>
</div>
<h2>Failure Pareto table</h2><section class="panel"><table><tr><th>Category</th><th>Incidents</th><th>Operator min</th><th>Burden share</th><th>Auto-recovery</th><th>Owner</th></tr>{pareto_rows}</table></section>
<h2>Confirmed hotspot screen</h2><section class="panel"><table><tr><th>Location</th><th>Category</th><th>Observed</th><th>Expected</th><th>Ratio</th><th>Operator min</th></tr>{hotspot_rows}</table><p>Exposure-adjusted checkpoint-visit screen with Benjamini-Hochberg FDR. Investigation targets, not root-cause proof.</p></section>
<h2>Corrective-action backlog</h2><section class="panel"><table><tr><th>#</th><th>Action</th><th>Owner</th><th>Base min/week saved</th><th>Effort</th><th>Evidence</th></tr>{action_rows}</table><p>Savings are planning estimates and are not additive across overlapping programs.</p></section>
</main><footer>Generated by src/analyze.py. See reports/findings-report.md for intervals, methods, and limitations.</footer></body></html>"""
    (ROOT / "dashboard.html").write_text(doc, encoding="utf-8")


def write_pdf(summary):
    k, c, risk, actions = summary["kpis"], summary["key_comparisons"], summary["risk_model"], summary["corrective_actions"]
    with PdfPages(ROOT / "Autonomy_Telemetry_Incident_Triage_Analyzer.pdf") as pdf:
        for page in range(2):
            fig = plt.figure(figsize=(8.5, 11), dpi=200); fig.patch.set_facecolor("white")
            ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 850); ax.set_ylim(0, 1100); ax.axis("off")
            ax.add_patch(FancyBboxPatch((0, 1000), 850, 100, boxstyle="square,pad=0", facecolor=NAVY, edgecolor=NAVY))
            ax.text(48, 1062, "Autonomy Telemetry", fontsize=22, weight="bold", color="white", va="center")
            ax.text(48, 1030, "and Incident Triage Analyzer v2", fontsize=20, weight="bold", color="white", va="center")
            ax.text(802, 1062, "Nihar Srikantappa", fontsize=13, weight="bold", color="white", ha="right", va="center")
            ax.text(802, 1036, "Autonomy operations analytics", fontsize=10.5, color="#D7E6F2", ha="right", va="center")
            ax.text(802, 1016, f"Page {page+1} of 2", fontsize=9.5, color="#D7E6F2", ha="right", va="center")
            if page == 0:
                purpose = (f"{k['scheduled_missions']:,} synthetic missions across five sites and 20 robots, "
                           f"{k['incidents']:,} incidents, and {k['telemetry_events']:,} events analyzed for KPIs, "
                           "hotspots, fix validation, early-warning risk, economics, and corrective actions.")
                ax.text(48, 966, "\n".join(textwrap.wrap(purpose, 96)), fontsize=10.5, color="#1F2937", va="top", linespacing=1.35)
                metrics = [(pct(k["completion_rate"]), "completion"), (pct(k["sla_rate"]), "SLA attainment"),
                           (f"{k['interventions_per_task']:.3f}", "interventions / task"),
                           (money(k["cost_per_completed"]), "cost / completed")]
                x = 48
                for value, lab in metrics:
                    ax.add_patch(FancyBboxPatch((x, 812), 174, 82, boxstyle="round,pad=6,rounding_size=10", facecolor="#E8F3F1", edgecolor="#C7E4DE"))
                    ax.text(x + 87, 866, value, fontsize=19, weight="bold", color=NAVY, ha="center", va="center")
                    ax.text(x + 87, 836, lab, fontsize=8.5, color=GRAY, ha="center", va="center"); x += 190
                ax.imshow(plt.imread(MEDIA / "failure_pareto.png"), extent=(48, 418, 515, 790), aspect="auto")
                ax.imshow(plt.imread(MEDIA / "fix_validation.png"), extent=(432, 802, 515, 790), aspect="auto")
                ax.text(48, 488, "Decision findings", fontsize=13, weight="bold", color=NAVY)
                findings = [
                    "Environment change and customer process dominate operator burden; site readiness is an expansion gate.",
                    f"Shift-change blockages: {pct(c['shift_change_blockages']['b_rate'])} of missions vs {pct(c['shift_change_blockages']['a_rate'])} mid shift.",
                    f"Harbor CP-07 localization: {pct(c['harbor_cp07_localization_fix']['a_rate'])} to {pct(c['harbor_cp07_localization_fix']['b_rate'])} per mission after the fix.",
                    f"Priority SLA {pct(c['priority_sla']['b_rate'])} trails routine SLA {pct(c['priority_sla']['a_rate'])}; dispatch protection is required.",
                ]
                y = 458
                for item in findings:
                    wrapped = textwrap.wrap(item, 98)
                    ax.text(48, y, "•", fontsize=11, color=TEAL, weight="bold", va="top")
                    ax.text(68, y, "\n".join(wrapped), fontsize=10.2, color="#1F2937", va="top", linespacing=1.3)
                    y -= 30 if len(wrapped) == 1 else 45
                ax.add_patch(FancyBboxPatch((48, 112), 754, 126, boxstyle="round,pad=10,rounding_size=12", facecolor=NAVY, edgecolor=NAVY))
                ax.text(72, 212, "Operating implication", fontsize=13, weight="bold", color="white")
                ax.text(72, 184, "\n".join(textwrap.wrap(
                    "Do not scale on completion alone. Gate expansion on intervention budget, shift-change readiness, "
                    "priority SLA, confirmed hotspot ownership, and validated corrective actions.", 94)),
                    fontsize=10.3, color="#E2E8F0", va="top", linespacing=1.35)
            else:
                ax.text(48, 966, "Risk scoring and corrective-action backlog", fontsize=16, weight="bold", color=NAVY, va="top")
                ax.imshow(plt.imread(MEDIA / "risk_model.png"), extent=(48, 802, 650, 930), aspect="auto")
                ax.text(48, 622, "Early-warning score", fontsize=13, weight="bold", color=NAVY)
                risk_text = (f"Pre-dispatch logistic score, trained weeks 1-12 and tested weeks 13-18: AUC {risk['test_auc']:.3f}, "
                             f"Brier {risk['test_brier']:.3f}. Highest-risk decile lift {risk['top_decile']['lift_vs_base']:.2f}x. "
                             "Use for operator coverage and readiness checks; not causal or production ML.")
                ax.text(48, 594, "\n".join(textwrap.wrap(risk_text, 98)), fontsize=10.2, color="#1F2937", va="top", linespacing=1.35)
                ax.text(48, 518, "Top actions by expected weekly operator minutes saved", fontsize=13, weight="bold", color=NAVY)
                y = 488
                for a in actions[:6]:
                    e = a["expected_operator_minutes_saved_per_week"]
                    line = f"{a['rank']}. {a['title']} — {e['base']:.1f} min/week base ({e['low']:.1f} to {e['high']:.1f}); owner: {a['owner']}."
                    wrapped = textwrap.wrap(line, 98)
                    ax.text(48, y, "\n".join(wrapped), fontsize=9.8, color="#1F2937", va="top", linespacing=1.28)
                    y -= 28 if len(wrapped) == 1 else 42
                ax.add_patch(FancyBboxPatch((48, 112), 754, 104, boxstyle="round,pad=10,rounding_size=12", facecolor="#E8F3F1", edgecolor="#C7E4DE"))
                ax.text(72, 190, "Validation standard", fontsize=13, weight="bold", color=NAVY)
                ax.text(72, 162, "\n".join(textwrap.wrap(
                    "Pre-register exposure denominator, baseline, success threshold, SLA/completion guardrails, "
                    "and safety stop rule. Report after-period intervals; keep exploratory signals separate.", 94)),
                    fontsize=10.2, color="#1F2937", va="top", linespacing=1.35)
            ax.text(48, 76, "Scope: deterministic synthetic telemetry. Not customer or production robot data.", fontsize=8.5, color=GRAY)
            ax.text(48, 42, "December 2026", fontsize=8.5, color=GRAY)
            pdf.savefig(fig, bbox_inches="tight", pad_inches=0); plt.close(fig)


def main():
    started = time.time()
    missions, incidents, events = (read_csv(DATA / "missions.csv"),
                                  read_csv(DATA / "interventions.csv"),
                                  read_csv(DATA / "telemetry_events.csv"))
    sql_results = build_database(missions, incidents, events)
    kpis = headline_kpis(missions, incidents, events)
    pareto = category_pareto(incidents)
    hotspots = hotspot_scan(missions, incidents)
    summary = {
        "version": "2.0",
        "kpis": kpis,
        "bootstrap_ci95": bootstrap_mission_kpis(missions, incidents),
        "category_pareto": pareto,
        "weekly_trend": weekly_trend(missions, incidents),
        "stratification": {
            "site": stratified(missions, incidents, "site"),
            "zone": stratified(missions, incidents, "zone"),
            "shift": stratified(missions, incidents, "shift"),
            "software_version": stratified(missions, incidents, "software_version"),
            "robot_id": stratified(missions, incidents, "robot_id"),
            "priority": stratified(missions, incidents, "priority"),
        },
        "site_zone_heatmap": site_zone_heatmap(missions),
        "hotspots_all_screened": hotspots,
        "hotspots_confirmed": [h for h in hotspots if h["evidence"] == "confirmed_screen"],
        "repeat_clusters": repeat_clusters(incidents),
        "legacy_repeat_failures": detect_repeat_failures(incidents, minimum_count=12),
        "key_comparisons": key_comparisons(missions, incidents),
        "changepoint": changepoint_scan(missions, incidents),
        "risk_model": risk_model(missions),
        "severity_counts": dict(Counter(i["severity"] for i in incidents)),
        "data_quality": data_quality(missions, incidents, events),
        "sql_results": sql_results,
        "assumptions": {"operator_rate_per_hour": OPERATOR_RATE,
                        "platform_cost_per_scheduled_mission": PLATFORM_COST_PER_MISSION,
                        "synthetic_data": True,
                        "ground_truth_used_by_analysis": False},
    }
    summary["corrective_actions"] = corrective_actions(hotspots, pareto, missions, incidents)
    summary["runtime_seconds"] = time.time() - started
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_csv(REPORTS / "hotspot_scan.csv", hotspots)
    write_csv(REPORTS / "corrective_actions.csv", summary["corrective_actions"])
    write_csv(REPORTS / "category_pareto.csv", pareto)
    make_charts(summary)
    write_reports(summary)
    write_dashboard(summary)
    write_readme(summary)
    write_pdf(summary)
    print(json.dumps({k: kpis[k] for k in ["scheduled_missions", "completion_rate", "sla_rate",
                                           "incidents", "operator_interventions",
                                           "interventions_per_task", "auto_recovery_rate",
                                           "operator_minutes_per_completed", "cost_per_completed"]}, indent=2))
    print(f"Risk model temporal AUC: {summary['risk_model']['test_auc']:.3f}")
    print(f"Top action: {summary['corrective_actions'][0]['title']}")
    print(f"Wrote SQLite DB, SQL results, summary, charts, dashboard, reports, README, and PDF in {time.time()-started:.1f}s.")


if __name__ == "__main__":
    main()
