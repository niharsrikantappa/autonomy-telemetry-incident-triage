#!/usr/bin/env python3
"""Build SQLite, run SQL, compute KPIs, charts, dashboard, report, and PDF."""
from __future__ import annotations

import base64
import csv
import html
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from triage import CATEGORY_OWNERS, compute_kpis, detect_repeat_failures, pareto, safe_divide

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SQL = ROOT / "sql"
MEDIA = ROOT / "media"
REPORTS = ROOT / "reports"
NAVY = "#17365D"
TEAL = "#0F766E"
ORANGE = "#D97706"
GRAY = "#64748B"


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_database(missions, interventions) -> dict:
    db_path = DATA / "telemetry.db"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript((SQL / "01_schema.sql").read_text(encoding="utf-8"))
    conn.executemany(
        f"INSERT INTO missions VALUES ({','.join('?' for _ in missions[0])})",
        [tuple(row.values()) for row in missions])
    conn.executemany(
        f"INSERT INTO interventions VALUES ({','.join('?' for _ in interventions[0])})",
        [tuple(row.values()) for row in interventions])
    conn.commit()

    sql_results = {}
    for filename in ["02_kpis.sql", "03_failure_pareto.sql", "04_repeat_failures_economics.sql"]:
        statements = [s.strip() for s in (SQL / filename).read_text(encoding="utf-8").split(";") if s.strip()]
        sql_results[filename] = []
        for statement in statements:
            # Strip leading comments for sqlite execution safety; keep SQL files readable.
            lines = [line for line in statement.splitlines() if not line.strip().startswith("--")]
            query = "\n".join(lines).strip()
            if query:
                sql_results[filename].append([dict(r) for r in conn.execute(query).fetchall()])
    conn.close()
    return sql_results


def grouped_rate(missions, interventions, mission_field):
    mission_counts = Counter(m[mission_field] for m in missions)
    mission_by_id = {m["mission_id"]: m for m in missions}
    incident_counts = Counter(mission_by_id[i["mission_id"]][mission_field] for i in interventions)
    return {
        str(k): {
            "missions": mission_counts[k],
            "interventions": incident_counts[k],
            "interventions_per_mission": safe_divide(incident_counts[k], mission_counts[k]),
        } for k in sorted(mission_counts, key=lambda x: str(x))
    }


def weekly_trend(missions, interventions):
    weeks = sorted({int(m["week"]) for m in missions})
    mission_by_id = {m["mission_id"]: m for m in missions}
    rows = []
    for week in weeks:
        wm = [m for m in missions if int(m["week"]) == week]
        wi = [i for i in interventions if int(mission_by_id[i["mission_id"]]["week"]) == week]
        rows.append({
            "week": week,
            "missions": len(wm),
            "mission_success_rate": safe_divide(sum(m["status"] == "completed" for m in wm), len(wm)),
            "checkpoint_completion_rate": safe_divide(
                sum(int(m["checkpoints_completed"]) for m in wm),
                sum(int(m["checkpoints_scheduled"]) for m in wm)),
            "interventions": len(wi),
            "interventions_per_mission": safe_divide(len(wi), len(wm)),
            "operator_minutes": round(sum(float(i["operator_minutes"]) for i in wi), 1),
        })
    return rows


def hotspot_analysis(interventions):
    groups = {}
    for row in interventions:
        key = (row["site"], row["route"], row["checkpoint"], row["category"])
        g = groups.setdefault(key, {
            "site": row["site"], "route": row["route"], "checkpoint": row["checkpoint"],
            "category": row["category"], "incidents": 0, "operator_minutes": 0.0,
            "mission_damaging": 0, "high_severity": 0,
        })
        g["incidents"] += 1
        g["operator_minutes"] += float(row["operator_minutes"])
        g["mission_damaging"] += row["mission_impact"] in {"partial", "aborted"}
        g["high_severity"] += row["severity"] in {"SEV 1", "SEV 2"}
    rows = sorted(groups.values(), key=lambda r: (-r["incidents"], -r["operator_minutes"]))
    for row in rows:
        row["operator_minutes"] = round(row["operator_minutes"], 1)
    return rows


ACTION_LIBRARY = {
    "localization": ("Validate map/features and pose-confidence thresholds at the hotspot; add relocalization trigger and acceptance retest.", 0.55),
    "environment_change": ("Create shift-change route-clearance ownership, staging exclusion zone, and pre-mission route check.", 0.50),
    "connectivity": ("Survey dead zone, add access point or store-and-forward rule, and alert on upload latency.", 0.60),
    "planning": ("Review doorway geometry, inflation/controller settings, and oscillation recovery; rerun narrow-passage acceptance test.", 0.45),
    "perception": ("Collect failure examples, review sensor cleanliness/lighting, and validate detection threshold changes in simulation before release.", 0.35),
    "hardware": ("Inspect failure mode, stock spare, add preventive-maintenance trigger, and define field-swap SLA.", 0.40),
    "customer_process": ("Name customer owner, publish access/escort procedure, and add pre-mission readiness confirmation.", 0.50),
    "unknown": ("Complete TPM triage and assign a named engineering or operations owner.", 0.25),
}


def corrective_actions(hotspots, interventions):
    """Rank actions by observed burden. Expected reduction is a planning estimate."""
    actions = []
    for h in hotspots[:10]:
        action, reduction = ACTION_LIBRARY[h["category"]]
        impact_score = (
            h["incidents"] * 2.0
            + h["operator_minutes"] / 10.0
            + h["mission_damaging"] * 3.0
            + h["high_severity"] * 5.0
        )
        actions.append({
            **h,
            "action": action,
            "owner": CATEGORY_OWNERS[h["category"]],
            "expected_incident_reduction_pct": reduction,
            "estimated_incidents_avoided_per_12_weeks": round(h["incidents"] * reduction, 1),
            "estimated_operator_minutes_saved": round(h["operator_minutes"] * reduction, 1),
            "impact_score": round(impact_score, 1),
        })
    return sorted(actions, key=lambda r: -r["impact_score"])


def pattern_checks(missions, interventions):
    mission_by_id = {m["mission_id"]: m for m in missions}
    alpha_early = [m for m in missions if m["site"] == "Alpha Construction" and m["route"] == "North Route" and int(m["week"]) <= 8]
    alpha_late = [m for m in missions if m["site"] == "Alpha Construction" and m["route"] == "North Route" and int(m["week"]) >= 9]
    alpha_loc_early = [i for i in interventions if i["site"] == "Alpha Construction" and i["checkpoint"] == "CP-07" and i["category"] == "localization" and int(mission_by_id[i["mission_id"]]["week"]) <= 8]
    alpha_loc_late = [i for i in interventions if i["site"] == "Alpha Construction" and i["checkpoint"] == "CP-07" and i["category"] == "localization" and int(mission_by_id[i["mission_id"]]["week"]) >= 9]
    shift = {}
    for hour in [6, 10, 14]:
        ms = [m for m in missions if int(m["shift_start_hour"]) == hour]
        blockages = [i for i in interventions if int(mission_by_id[i["mission_id"]]["shift_start_hour"]) == hour and i["category"] in {"environment_change", "customer_process"}]
        shift[str(hour)] = {
            "missions": len(ms), "blockages": len(blockages),
            "blockages_per_mission": safe_divide(len(blockages), len(ms)),
        }
    return {
        "alpha_cp07_localization": {
            "weeks_1_8_missions": len(alpha_early),
            "weeks_1_8_incidents": len(alpha_loc_early),
            "weeks_1_8_rate": safe_divide(len(alpha_loc_early), len(alpha_early)),
            "weeks_9_12_missions": len(alpha_late),
            "weeks_9_12_incidents": len(alpha_loc_late),
            "weeks_9_12_rate": safe_divide(len(alpha_loc_late), len(alpha_late)),
        },
        "shift_blockages": shift,
    }


def make_charts(kpis, category_pareto, weekly, hotspots):
    MEDIA.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.titlesize": 12, "axes.labelsize": 10})

    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    labels = [r["name"].replace("_", " ") for r in category_pareto]
    counts = [r["count"] for r in category_pareto]
    ax.barh(labels[::-1], counts[::-1], color=TEAL)
    ax.set_xlabel("Interventions")
    ax.set_title("Failure Pareto by category")
    for i, value in enumerate(counts[::-1]):
        ax.text(value + 1, i, str(value), va="center", fontsize=9)
    fig.tight_layout(); fig.savefig(MEDIA / "failure_pareto.png", dpi=180); plt.close(fig)

    fig, ax1 = plt.subplots(figsize=(8.5, 4.6))
    weeks = [r["week"] for r in weekly]
    ax1.plot(weeks, [r["interventions_per_mission"] for r in weekly], marker="o", color=ORANGE, label="Interventions / mission")
    ax1.set_xlabel("Pilot week"); ax1.set_ylabel("Interventions per mission", color=ORANGE)
    ax1.tick_params(axis="y", labelcolor=ORANGE); ax1.set_xticks(weeks)
    ax2 = ax1.twinx()
    ax2.plot(weeks, [r["mission_success_rate"] * 100 for r in weekly], marker="s", color=NAVY, label="Mission success %")
    ax2.set_ylabel("Mission success (%)", color=NAVY); ax2.tick_params(axis="y", labelcolor=NAVY)
    ax1.axvline(8.5, color=GRAY, linestyle="--", linewidth=1)
    ax1.text(8.58, ax1.get_ylim()[1] * 0.94, "CP-07 fix", fontsize=8, color=GRAY)
    ax1.set_title("Weekly deployment trend")
    fig.tight_layout(); fig.savefig(MEDIA / "weekly_trend.png", dpi=180); plt.close(fig)

    top = hotspots[:8][::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    labels = [f"{r['site'].split()[0]} {r['checkpoint']} · {r['category'].replace('_',' ')}" for r in top]
    ax.barh(labels, [r["incidents"] for r in top], color=NAVY)
    ax.set_xlabel("Incidents")
    ax.set_title("Top intervention hotspots")
    for i, row in enumerate(top):
        ax.text(row["incidents"] + 0.4, i, str(row["incidents"]), va="center", fontsize=9)
    fig.tight_layout(); fig.savefig(MEDIA / "hotspots.png", dpi=180); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.bar(weeks, [r["operator_minutes"] for r in weekly], color=TEAL)
    ax.set_xlabel("Pilot week"); ax.set_ylabel("Operator minutes"); ax.set_xticks(weeks)
    ax.set_title("Operator burden by week")
    fig.tight_layout(); fig.savefig(MEDIA / "operator_burden.png", dpi=180); plt.close(fig)


def pct(value): return f"{value * 100:.1f}%"
def money(value): return f"${value:,.2f}"


def write_dashboard(kpis, category_pareto, weekly, hotspots, actions, repeats, patterns):
    def img_tag(filename, alt):
        encoded = base64.b64encode((MEDIA / filename).read_bytes()).decode()
        return f'<img alt="{html.escape(alt)}" src="data:image/png;base64,{encoded}">'

    cards = [
        ("Mission success", pct(kpis["mission_success_rate"])),
        ("Checkpoint completion", pct(kpis["checkpoint_completion_rate"])),
        ("Interventions / mission", f"{kpis['interventions_per_mission']:.3f}"),
        ("Interventions / operating hour", f"{kpis['interventions_per_operating_hour']:.3f}"),
        ("Auto-recovery", pct(kpis["auto_recovery_rate"])),
        ("Mean restore", f"{kpis['mean_restore_minutes']:.1f} min"),
        ("Operator min / completed inspection", f"{kpis['operator_minutes_per_completed_inspection']:.1f}"),
        ("Cost / completed inspection", money(kpis["cost_per_completed_inspection"])),
    ]
    card_html = "".join(f'<div class="card"><span>{html.escape(k)}</span><strong>{html.escape(v)}</strong></div>' for k, v in cards)
    pareto_rows = "".join(
        f"<tr><td>{html.escape(r['name'].replace('_',' '))}</td><td>{r['count']}</td><td>{pct(r['share'])}</td><td>{pct(r['cumulative_share'])}</td><td>{r['operator_minutes']:.1f}</td></tr>"
        for r in category_pareto)
    action_rows = "".join(
        f"<tr><td>{i}</td><td>{html.escape(a['site'])}<br>{html.escape(a['route'])} · {html.escape(a['checkpoint'])}</td><td>{html.escape(a['category'].replace('_',' '))}</td><td>{a['incidents']}</td><td>{html.escape(a['action'])}</td><td>{html.escape(a['owner'])}</td><td>{a['estimated_operator_minutes_saved']:.1f}</td></tr>"
        for i, a in enumerate(actions[:6], 1))
    repeat_rows = "".join(
        f"<tr><td>{html.escape(r['site'])}</td><td>{html.escape(r['route'])}</td><td>{html.escape(r['checkpoint'])}</td><td>{html.escape(r['category'].replace('_',' '))}</td><td>{r['window_count']}</td><td>{r['total_count']}</td><td>{html.escape(r['owner'])}</td></tr>"
        for r in repeats[:8])
    alpha = patterns["alpha_cp07_localization"]
    dashboard = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Autonomy Telemetry and Incident Triage Dashboard</title>
<style>
body{{font-family:Inter,Arial,sans-serif;margin:0;background:#f4f7f9;color:#172033}}header{{background:#17365d;color:white;padding:28px 36px}}main{{max-width:1180px;margin:auto;padding:24px}}h1{{margin:0 0 8px}}h2{{color:#17365d;margin-top:34px}}.sub{{color:#d7e6f2}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}}.card,.panel{{background:white;border:1px solid #dbe4ea;border-radius:14px;padding:18px;box-shadow:0 2px 8px #0000000d}}.card span{{display:block;color:#64748b;font-size:13px}}.card strong{{font-size:28px;color:#17365d}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:18px}}img{{width:100%;height:auto}}table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{text-align:left;padding:9px;border-bottom:1px solid #e2e8f0;vertical-align:top}}th{{color:#17365d}}.note{{background:#e8f3f1;border-left:5px solid #0f766e;padding:16px;border-radius:8px}}footer{{color:#64748b;padding:28px 36px}}
</style></head><body>
<header><h1>Autonomy Telemetry and Incident Triage</h1><div class="sub">Synthetic 12-week deployment dataset · TPM portfolio project by Nihar Srikantappa</div></header>
<main>
<p class="note"><strong>Honest scope:</strong> deterministic synthetic telemetry for deployment-analysis practice. Not FieldAI or customer data.</p>
<h2>Headline KPIs</h2><section class="cards">{card_html}</section>
<p>{kpis['scheduled_missions']} scheduled missions · {kpis['completed_missions']} completed · {kpis['partial_missions']} partial · {kpis['aborted_missions']} aborted · {kpis['interventions']} interventions · {kpis['operating_hours']:.1f} operating hours.</p>
<div class="grid">
<section class="panel"><h2>Failure Pareto</h2>{img_tag('failure_pareto.png','Failure Pareto chart')}</section>
<section class="panel"><h2>Weekly trend</h2>{img_tag('weekly_trend.png','Weekly trend chart')}</section>
<section class="panel"><h2>Hotspots</h2>{img_tag('hotspots.png','Hotspot chart')}</section>
<section class="panel"><h2>Operator burden</h2>{img_tag('operator_burden.png','Operator burden chart')}</section>
</div>
<h2>What changed after the CP-07 fix?</h2>
<p>Alpha Construction CP-07 localization incidents fell from {alpha['weeks_1_8_incidents']} in {alpha['weeks_1_8_missions']} North Route missions during weeks 1-8 ({pct(alpha['weeks_1_8_rate'])} per mission) to {alpha['weeks_9_12_incidents']} in {alpha['weeks_9_12_missions']} missions during weeks 9-12 ({pct(alpha['weeks_9_12_rate'])} per mission).</p>
<h2>Failure Pareto table</h2><section class="panel"><table><tr><th>Category</th><th>Incidents</th><th>Share</th><th>Cumulative</th><th>Operator min</th></tr>{pareto_rows}</table></section>
<h2>Repeat-failure clusters</h2><section class="panel"><table><tr><th>Site</th><th>Route</th><th>Checkpoint</th><th>Category</th><th>Densest 14-day count</th><th>Total</th><th>Owner</th></tr>{repeat_rows}</table></section>
<h2>Prioritized corrective actions</h2><section class="panel"><table><tr><th>#</th><th>Hotspot</th><th>Category</th><th>Incidents</th><th>Action</th><th>Owner</th><th>Est. operator min saved</th></tr>{action_rows}</table>
<p>Estimated savings are planning assumptions, not measured results. Impact ranking uses observed incidents, operator burden, mission damage, and high-severity count.</p></section>
</main><footer>Generated by src/analyze.py from data/missions.csv and data/interventions.csv.</footer></body></html>"""
    (ROOT / "dashboard.html").write_text(dashboard, encoding="utf-8")


def write_report(kpis, category_pareto, weekly, hotspots, actions, repeats, patterns, severity_counts):
    alpha = patterns["alpha_cp07_localization"]
    shift = patterns["shift_blockages"]
    top_categories = ", ".join(f"{r['name'].replace('_',' ')} ({r['count']}, {pct(r['share'])})" for r in category_pareto[:3])
    action_lines = "\n".join(
        f"{i}. **{a['site']} / {a['route']} / {a['checkpoint']} — {a['category'].replace('_',' ')}**: {a['action']} Owner: {a['owner']}. Observed burden: {a['incidents']} incidents and {a['operator_minutes']:.1f} operator minutes. Planning estimate: {a['estimated_incidents_avoided_per_12_weeks']:.1f} incidents and {a['estimated_operator_minutes_saved']:.1f} operator minutes avoided per 12 weeks."
        for i, a in enumerate(actions[:6], 1))
    repeat_lines = "\n".join(
        f"- {r['site']} / {r['route']} / {r['checkpoint']} / {r['category'].replace('_',' ')}: {r['window_count']} incidents in densest 14-day window, {r['total_count']} total, owner {r['owner']}."
        for r in repeats[:8]) or "- No repeat clusters met the threshold."
    last_week = weekly[-1]
    report = f"""# Autonomy Telemetry and Incident Triage Findings

**Author:** Nihar Srikantappa  
**Dataset:** Deterministic synthetic telemetry, 12 weeks, three sites  
**Honest scope:** Portfolio analysis of synthetic data. Not FieldAI or customer telemetry, and not a claim of robotics engineering experience.

## Executive summary

Across {kpis['scheduled_missions']} scheduled missions, mission success was {pct(kpis['mission_success_rate'])}, checkpoint completion was {pct(kpis['checkpoint_completion_rate'])}, and the system recorded {kpis['interventions']} interventions ({kpis['interventions_per_mission']:.3f} per mission; {kpis['interventions_per_operating_hour']:.3f} per operating hour). Auto-recovery handled {pct(kpis['auto_recovery_rate'])} of interventions. Mean restore time was {kpis['mean_restore_minutes']:.1f} minutes.

Operator burden totaled {kpis['operator_minutes']:.1f} minutes, or {kpis['operator_minutes_per_completed_inspection']:.1f} operator minutes per completed inspection. Using explicit planning assumptions of $45 loaded operator cost per hour and $18 platform allocation per scheduled mission, cost per completed inspection was {money(kpis['cost_per_completed_inspection'])}.

The main TPM lesson is that the intervention rate alone does not tell the team what to fix. The Pareto, hotspot, repeat-cluster, and shift-pattern views separate autonomy engineering work from site operations, connectivity, and customer-process work.

## Key findings

1. **Failure Pareto:** The top categories were {top_categories}. Corrective-action priority should follow burden and mission damage, not category count alone.
2. **Localization hotspot improved after the fix:** Alpha Construction CP-07 localization incidents were {alpha['weeks_1_8_incidents']} across {alpha['weeks_1_8_missions']} North Route missions in weeks 1-8 ({pct(alpha['weeks_1_8_rate'])} per mission), then {alpha['weeks_9_12_incidents']} across {alpha['weeks_9_12_missions']} missions in weeks 9-12 ({pct(alpha['weeks_9_12_rate'])} per mission). This supports keeping the fix and monitoring for regression.
3. **Blockages follow shift change:** Environment/customer-process blockages per mission were {shift['6']['blockages_per_mission']:.3f} at 06:00, {shift['10']['blockages_per_mission']:.3f} at 10:00, and {shift['14']['blockages_per_mission']:.3f} at 14:00. That pattern points first to staging discipline and route-clearance ownership, not planner tuning.
4. **Connectivity is a site-infrastructure issue:** Bravo Industrial CP-12 appears in the hotspot and repeat-cluster analysis, so the first action is dead-zone remediation or store-and-forward policy rather than treating every timeout as an autonomy defect.
5. **Severity mix:** {', '.join(f'{k}: {v}' for k, v in sorted(severity_counts.items()))}. Safety events remain a gate metric even when they are rare.
6. **Customer value signal:** {kpis['findings']} findings were generated and {kpis['findings_acted_on']} were acted on ({pct(kpis['findings_action_rate'])}). A deployment review should track this alongside robot reliability so technical success does not hide weak workflow adoption.

## Repeat-failure clusters

{repeat_lines}

## Prioritized corrective actions

{action_lines}

Impact ranking uses observed incident count, operator minutes, mission-damaging incidents, and high-severity incidents. Expected reduction percentages are planning estimates for prioritization, not measured outcomes.

## Weekly customer operating review summary

Latest week (week {last_week['week']}): {last_week['missions']} missions, {pct(last_week['mission_success_rate'])} mission success, {pct(last_week['checkpoint_completion_rate'])} checkpoint completion, {last_week['interventions']} interventions, {last_week['interventions_per_mission']:.3f} interventions per mission, and {last_week['operator_minutes']:.1f} operator minutes.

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
"""
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "findings-report.md").write_text(report, encoding="utf-8")


def write_pdf(kpis, category_pareto, actions, patterns):
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import FancyBboxPatch
    import textwrap
    alpha = patterns["alpha_cp07_localization"]
    fig = plt.figure(figsize=(8.5, 11), dpi=200)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 850); ax.set_ylim(0, 1100); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 1002), 850, 98, boxstyle="square,pad=0", facecolor=NAVY, edgecolor=NAVY))
    ax.text(48, 1062, "Autonomy Telemetry", fontsize=22, weight="bold", color="white", va="center")
    ax.text(48, 1032, "and Incident Triage Analyzer", fontsize=22, weight="bold", color="white", va="center")
    ax.text(802, 1062, "Nihar Srikantappa", fontsize=13, weight="bold", color="white", ha="right", va="center")
    ax.text(802, 1038, "Technical Program Mgmt", fontsize=10.5, color="#D7E6F2", ha="right", va="center")
    ax.text(802, 1018, "SQL · Python · Analytics", fontsize=10.5, color="#D7E6F2", ha="right", va="center")
    purpose = "Synthetic 12-week telemetry analysis that turns robot mission and intervention logs into failure Pareto, hotspot detection, repeat-failure clusters, intervention economics, and prioritized corrective actions."
    ax.text(48, 968, "\n".join(textwrap.wrap(purpose, 96)), fontsize=10.5, color="#1F2937", va="top", linespacing=1.35)
    metrics = [
        (pct(kpis["mission_success_rate"]), "mission success"),
        (pct(kpis["checkpoint_completion_rate"]), "checkpoint completion"),
        (f"{kpis['interventions_per_mission']:.3f}", "interventions / mission"),
        (money(kpis["cost_per_completed_inspection"]), "cost / completed inspection"),
    ]
    x = 48
    for value, label in metrics:
        ax.add_patch(FancyBboxPatch((x, 812), 174, 82, boxstyle="round,pad=6,rounding_size=10", facecolor="#E8F3F1", edgecolor="#C7E4DE"))
        ax.text(x + 87, 866, value, fontsize=19, weight="bold", color=NAVY, ha="center", va="center")
        ax.text(x + 87, 836, label, fontsize=8.5, color=GRAY, ha="center", va="center")
        x += 190
    pareto_img = plt.imread(MEDIA / "failure_pareto.png")
    trend_img = plt.imread(MEDIA / "weekly_trend.png")
    ax.imshow(pareto_img, extent=(48, 418, 520, 790), aspect="auto")
    ax.imshow(trend_img, extent=(432, 802, 520, 790), aspect="auto")
    ax.text(48, 492, "Key findings", fontsize=13, weight="bold", color=NAVY)
    findings = [
        f"Top failure categories: {', '.join(r['name'].replace('_',' ') for r in category_pareto[:3])}.",
        f"Alpha CP-07 localization rate fell from {pct(alpha['weeks_1_8_rate'])} to {pct(alpha['weeks_9_12_rate'])} per North Route mission after the week-9 fix.",
        "Blockages concentrate at shift-change starts, pointing to site staging and route-clearance ownership.",
        f"Auto-recovery handled {pct(kpis['auto_recovery_rate'])} of interventions; mean restore time was {kpis['mean_restore_minutes']:.1f} minutes.",
    ]
    y = 462
    for item in findings:
        wrapped = textwrap.wrap(item, 98)
        ax.text(48, y, "•", fontsize=11, color=TEAL, weight="bold", va="top")
        ax.text(68, y, "\n".join(wrapped), fontsize=10.2, color="#1F2937", va="top", linespacing=1.3)
        y -= 30 if len(wrapped) == 1 else 45
    ax.add_patch(FancyBboxPatch((48, 112), 754, 132, boxstyle="round,pad=10,rounding_size=12", facecolor=NAVY, edgecolor=NAVY))
    ax.text(72, 218, "TPM value", fontsize=13, weight="bold", color="white")
    value = "Separates perception, localization, planning, connectivity, hardware, environment-change, and customer-process failures; assigns owners; ranks corrective actions by observed burden; and connects intervention rate to staffing and expansion economics."
    ax.text(72, 190, "\n".join(textwrap.wrap(value, 94)), fontsize=10.3, color="#E2E8F0", va="top", linespacing=1.35)
    ax.text(48, 78, "Honest scope: deterministic synthetic data for portfolio analysis. Not FieldAI or customer telemetry.", fontsize=8.5, color=GRAY)
    ax.text(48, 42, "December 2026", fontsize=8.5, color=GRAY)
    with PdfPages(ROOT / "Autonomy_Telemetry_Incident_Triage_Analyzer.pdf") as pdf:
        pdf.savefig(fig, bbox_inches="tight", pad_inches=0)
    plt.close(fig)


def main():
    missions = read_csv(DATA / "missions.csv")
    interventions = read_csv(DATA / "interventions.csv")
    sql_results = build_database(missions, interventions)
    kpis = compute_kpis(missions, interventions)
    category_pareto = pareto(interventions, "category")
    weekly = weekly_trend(missions, interventions)
    hotspots = hotspot_analysis(interventions)
    actions = corrective_actions(hotspots, interventions)
    repeats = detect_repeat_failures(interventions)
    patterns = pattern_checks(missions, interventions)
    severity_counts = dict(Counter(i["severity"] for i in interventions))

    summary = {
        "kpis": kpis,
        "category_pareto": category_pareto,
        "weekly_trend": weekly,
        "top_hotspots": hotspots[:15],
        "corrective_actions": actions,
        "repeat_failures": repeats,
        "pattern_checks": patterns,
        "severity_counts": severity_counts,
        "site_rates": grouped_rate(missions, interventions, "site"),
        "sql_result_files": list(sql_results.keys()),
        "assumptions": {
            "operator_rate_per_hour": 45.0,
            "platform_cost_per_scheduled_mission": 18.0,
            "synthetic_data": True,
        },
    }
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    make_charts(kpis, category_pareto, weekly, hotspots)
    write_dashboard(kpis, category_pareto, weekly, hotspots, actions, repeats, patterns)
    write_report(kpis, category_pareto, weekly, hotspots, actions, repeats, patterns, severity_counts)
    write_pdf(kpis, category_pareto, actions, patterns)
    print(json.dumps(kpis, indent=2))
    print(f"Top corrective action: {actions[0]['site']} {actions[0]['checkpoint']} {actions[0]['category']}")
    print("Wrote SQLite DB, summary JSON, charts, dashboard, report, and one-page PDF.")


if __name__ == "__main__":
    main()
