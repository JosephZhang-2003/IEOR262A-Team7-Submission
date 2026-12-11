"""Offline checks for root objective arithmetic and completion semantics."""
import csv
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from root_lp_measure import linear_objective, completed_root_value, node_relaxation_objective
from collect_root_lp_grid import jobs


class RootLPTests(unittest.TestCase):
    def test_linear_objective_includes_constant_and_all_variables(self):
        self.assertAlmostEqual(linear_objective([2, -3, 0.5], [4, 5, 6], 7), 3)
        with self.assertRaises(ValueError):
            linear_objective([1], [1, 2])
        with self.assertRaises(ValueError):
            linear_objective([math.inf], [1])

    def test_current_node_relaxation_is_used(self):
        class FakeNode:
            def cbGetNodeRel(self, variables):
                self.seen = variables
                return [2, 3]
        node = FakeNode()
        variables = ["opening", "shipment"]
        self.assertEqual(node_relaxation_objective(node, variables, [10, 2], 1), 27)
        self.assertEqual(node.seen, variables)

    def test_only_a_completed_root_produces_a_final_value(self):
        samples = [{"root_lp_objective": 10}, {"root_lp_objective": 12}]
        self.assertIsNone(completed_root_value(samples, False))
        self.assertEqual(completed_root_value(samples, True), 12)
        self.assertIsNone(completed_root_value([], True))
        self.assertIsNone(completed_root_value([{"bound": 12}], True))

    def test_archived_audit_reports_the_actual_coverage(self):
        with (ROOT / "results/root_measurement_audit.csv").open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 144)
        self.assertEqual(sum(r["matches_displayed_precision"] == "True" for r in rows), 126)
        self.assertEqual(sum(r["matches_displayed_precision"] == "False" for r in rows), 18)
        self.assertTrue(all(r["final_root_lp_captured"] == "False" for r in rows))
        self.assertTrue(all((ROOT / r["log"]).is_file() for r in rows))

    def test_diagnostic_grid_is_complete_without_accessing_gurobi(self):
        full = jobs(["S", "L"])
        self.assertEqual(len(full), 144)
        self.assertEqual(len(set(full)), 144)
        self.assertEqual(len(jobs(["S"])), 72)
        self.assertEqual({x[-1] for x in full}, {"all_cuts", "implied_cuts"})


if __name__ == "__main__":
    unittest.main()
