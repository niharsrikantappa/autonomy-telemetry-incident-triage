import csv
import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from analytics import (FORBIDDEN_FEATURES, NUMERIC_FEATURES, auc_score, bh_fdr,
                       category_pareto, corrective_actions, data_quality,
                       headline_kpis, hotspot_scan, poisson_sf, risk_model,
                       two_proportion, wilson)
from generate_data import generate


def read(name):
    with (ROOT / "data" / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class StatisticsTests(unittest.TestCase):
    def test_wilson_bounds(self):
        lo, hi = wilson(90, 100)
        self.assertLess(lo, .9); self.assertGreater(hi, .9)
        self.assertEqual(wilson(0, 0), [0.0, 0.0])

    def test_two_proportion_effects(self):
        result = two_proportion(20, 100, 10, 100)
        self.assertAlmostEqual(result["difference_b_minus_a"], -.1)
        self.assertAlmostEqual(result["relative_risk_b_vs_a"], .5)
        self.assertLess(result["difference_ci95"][1], 0)

    def test_bh_fdr_monotone_and_bounded(self):
        q = bh_fdr([.001, .01, .04, .5])
        self.assertTrue(all(0 <= x <= 1 for x in q))
        self.assertLess(q[0], q[-1])

    def test_poisson_sf(self):
        self.assertEqual(poisson_sf(0, 2), 1.0)
        self.assertLess(poisson_sf(10, 2), .001)
        self.assertGreater(poisson_sf(2, 2), .5)

    def test_auc_perfect_and_random_direction(self):
        self.assertEqual(auc_score([0, 0, 1, 1], [.1, .2, .8, .9]), 1.0)
        self.assertEqual(auc_score([0, 0, 1, 1], [.9, .8, .2, .1]), 0.0)


class GeneratedDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.missions = read("missions.csv")
        cls.incidents = read("interventions.csv")
        cls.events = read("telemetry_events.csv")
        cls.summary = json.loads((ROOT / "reports" / "summary.json").read_text())

    def test_scale_and_denominators(self):
        self.assertEqual(len(self.missions), 12600)
        self.assertGreater(len(self.incidents), 3000)
        self.assertGreater(len(self.events), 50000)
        self.assertEqual(len({m["site"] for m in self.missions}), 5)
        self.assertEqual(len({(m["site"], m["zone"]) for m in self.missions}), 15)
        self.assertEqual(len({m["robot_id"] for m in self.missions}), 20)

    def test_generation_reproducible_sample(self):
        missions, incidents, events, truth = generate()
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in missions[:5]], self.missions[:5])
        self.assertEqual(len(incidents), len(self.incidents))
        self.assertEqual(len(events), len(self.events))
        self.assertTrue(truth["synthetic"])

    def test_data_quality_passes(self):
        quality = data_quality(self.missions, self.incidents, self.events)
        self.assertTrue(quality["passed"], quality)

    def test_headline_kpis_match_summary(self):
        kpis = headline_kpis(self.missions, self.incidents, self.events)
        for key in ["scheduled_missions", "incidents", "operator_interventions",
                    "completion_rate", "sla_rate", "interventions_per_task",
                    "cost_per_completed"]:
            self.assertAlmostEqual(kpis[key], self.summary["kpis"][key], places=9)

    def test_pareto_burden_shares_sum_to_one(self):
        pareto = category_pareto(self.incidents)
        self.assertAlmostEqual(sum(r["operator_burden_share"] for r in pareto), 1.0)
        self.assertEqual(pareto[0]["category"], "environment_change")

    def test_hotspot_screen_thresholds_and_fdr(self):
        hotspots = hotspot_scan(self.missions, self.incidents)
        self.assertTrue(hotspots)
        self.assertTrue(all(h["exposure_checkpoint_visits"] >= 80 for h in hotspots))
        self.assertTrue(all(h["incidents"] >= 8 for h in hotspots))
        confirmed = [h for h in hotspots if h["evidence"] == "confirmed_screen"]
        self.assertGreaterEqual(len(confirmed), 5)
        self.assertTrue(all(h["q_value_bh"] < .05 for h in confirmed))

    def test_risk_model_temporal_and_no_leakage(self):
        self.assertTrue(FORBIDDEN_FEATURES.isdisjoint(NUMERIC_FEATURES))
        model = self.summary["risk_model"]
        self.assertEqual(model["train_weeks"], "1-12")
        self.assertEqual(model["test_weeks"], "13-18")
        self.assertGreater(model["test_auc"], .55)
        self.assertLess(model["test_brier"], model["baseline_brier"] + .01)
        self.assertGreater(model["top_decile"]["lift_vs_base"], 1.1)

    def test_action_ranking_and_sensitivity(self):
        actions = corrective_actions(hotspot_scan(self.missions, self.incidents),
                                     category_pareto(self.incidents),
                                     self.missions, self.incidents)
        self.assertEqual(actions[0]["rank"], 1)
        self.assertEqual(actions[0]["title"], "Shift-change route-clearance program")
        for action in actions:
            e = action["expected_operator_minutes_saved_per_week"]
            self.assertLessEqual(e["low"], e["base"])
            self.assertLessEqual(e["base"], e["high"])
            self.assertTrue(action["validation_plan"])

    def test_sql_database_counts(self):
        conn = sqlite3.connect(ROOT / "data" / "telemetry.db")
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM missions").fetchone()[0], 12600)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0], len(self.incidents))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM telemetry_events").fetchone()[0], len(self.events))
            row = conn.execute("""
                SELECT ROUND(1.0*SUM(intervention_count)/COUNT(*),4)
                FROM missions""").fetchone()[0]
            self.assertAlmostEqual(row, round(self.summary["kpis"]["interventions_per_task"], 4))
        finally:
            conn.close()

    def test_readme_headlines_present(self):
        readme = (ROOT / "README.md").read_text()
        self.assertIn("12,600 missions", readme)
        self.assertIn("93.9%", readme)
        self.assertIn("91.0%", readme)
        self.assertIn("0.144", readme)
        self.assertNotIn("FieldAI", readme)


if __name__ == "__main__":
    unittest.main()
