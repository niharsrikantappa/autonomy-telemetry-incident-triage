import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from triage import (assign_severity, classify_failure, compute_kpis,
                    detect_repeat_failures, pareto)


class ClassificationTests(unittest.TestCase):
    def test_known_symptoms(self):
        self.assertEqual(classify_failure("pose_confidence_drop"), "localization")
        self.assertEqual(classify_failure("network_timeout"), "connectivity")
        self.assertEqual(classify_failure("route_blocked_materials"), "environment_change")
        self.assertEqual(classify_failure("gate_locked"), "customer_process")

    def test_unknown_symptom(self):
        self.assertEqual(classify_failure("mystery_code"), "unknown")
        self.assertEqual(classify_failure(""), "unknown")


class SeverityTests(unittest.TestCase):
    def test_safety_is_sev1(self):
        self.assertEqual(assign_severity(
            safety_event=True, mission_impact="none", restore_minutes=1), "SEV 1")

    def test_aborted_is_sev2(self):
        self.assertEqual(assign_severity(
            safety_event=False, mission_impact="aborted", restore_minutes=5), "SEV 2")

    def test_partial_is_sev3(self):
        self.assertEqual(assign_severity(
            safety_event=False, mission_impact="partial", restore_minutes=5), "SEV 3")

    def test_recovered_no_impact_is_sev4(self):
        self.assertEqual(assign_severity(
            safety_event=False, mission_impact="none", restore_minutes=3), "SEV 4")

    def test_repeat_count_alone_does_not_inflate_severity(self):
        self.assertEqual(assign_severity(
            safety_event=False, mission_impact="delayed", restore_minutes=5,
            repeat_count=30), "SEV 3")


class KpiTests(unittest.TestCase):
    def test_kpi_math(self):
        missions = [
            {"status": "completed", "checkpoints_scheduled": 8,
             "checkpoints_completed": 8, "duration_minutes": 60,
             "data_latency_minutes": 10, "findings": 4, "findings_acted_on": 2},
            {"status": "partial", "checkpoints_scheduled": 8,
             "checkpoints_completed": 6, "duration_minutes": 60,
             "data_latency_minutes": 20, "findings": 2, "findings_acted_on": 1},
        ]
        interventions = [
            {"operator_minutes": 30, "auto_recovered": "false", "restore_minutes": 20},
            {"operator_minutes": 0, "auto_recovered": "true", "restore_minutes": 4},
        ]
        kpis = compute_kpis(missions, interventions)
        self.assertEqual(kpis["mission_success_rate"], 0.5)
        self.assertEqual(kpis["checkpoint_completion_rate"], 14 / 16)
        self.assertEqual(kpis["interventions_per_mission"], 1.0)
        self.assertEqual(kpis["interventions_per_operating_hour"], 1.0)
        self.assertEqual(kpis["auto_recovery_rate"], 0.5)
        self.assertEqual(kpis["mean_restore_minutes"], 12.0)
        self.assertEqual(kpis["operator_minutes_per_completed_inspection"], 30.0)
        # Operator cost: 0.5 hr * $45 = $22.50. Platform: 2 * $18 = $36.
        self.assertEqual(kpis["cost_per_completed_inspection"], 58.50)

    def test_empty_inputs_do_not_divide_by_zero(self):
        kpis = compute_kpis([], [])
        self.assertEqual(kpis["mission_success_rate"], 0.0)
        self.assertEqual(kpis["cost_per_completed_inspection"], 0.0)


class RepeatFailureTests(unittest.TestCase):
    def _row(self, day, checkpoint="CP-07", category="localization"):
        return {
            "timestamp": f"2026-10-{day:02d}T06:00",
            "site": "Alpha Construction", "route": "North Route",
            "checkpoint": checkpoint, "category": category,
            "operator_minutes": 10,
        }

    def test_detects_cluster_in_window(self):
        rows = [self._row(day) for day in [5, 6, 7, 8, 9]]
        result = detect_repeat_failures(rows, minimum_count=5, window_days=14)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["window_count"], 5)
        self.assertEqual(result[0]["owner"], "Autonomy engineering")

    def test_spread_out_events_are_not_a_cluster(self):
        rows = [self._row(day) for day in [1, 10, 20]]
        rows += [dict(self._row(1), timestamp="2026-11-05T06:00"),
                 dict(self._row(1), timestamp="2026-11-20T06:00")]
        result = detect_repeat_failures(rows, minimum_count=5, window_days=14)
        self.assertEqual(result, [])


class ParetoTests(unittest.TestCase):
    def test_pareto_share_and_cumulative(self):
        rows = [
            {"category": "localization", "operator_minutes": 10},
            {"category": "localization", "operator_minutes": 20},
            {"category": "connectivity", "operator_minutes": 5},
            {"category": "planning", "operator_minutes": 5},
        ]
        result = pareto(rows)
        self.assertEqual(result[0]["name"], "localization")
        self.assertEqual(result[0]["share"], 0.5)
        self.assertEqual(result[-1]["cumulative_share"], 1.0)


if __name__ == "__main__":
    unittest.main()
