"""Solver-independent checks of Part 2 oracle, sources, and rounding."""
from itertools import product
import csv
from pathlib import Path
import unittest

import numpy as np

from lagrangian import Lagrangian
from make_report import results_text

ROOT = Path(__file__).resolve().parent


def small_instance():
    q, q2, d, f, f2 = [2, 3, 2], [4, 6, 4], [2, 3], [4, 6, 5], [7, 9, 8]
    cost = [[1, 4], [2, 2], [0, 3]]
    return dict(I=list(range(3)), J=list(range(2)), q=q, q2=q2, d=d, f=f,
                f2=f2, c={(i, j): cost[i][j] for i in range(3) for j in range(2)})


def enumerate_value(inst, track, prices, boxed, cover):
    """Enumerate all integer shipment vertices and opening-mode patterns."""
    state_keys = [("q", "f")] + ([("q2", "f2")] if track == "modular" else [])
    candidates = []
    for i in inst["I"]:
        options = [(0, 0.0)]
        for cap_key, cost_key in state_keys:
            cap = inst[cap_key][i]
            bounds = [min(cap, d) if boxed else cap for d in inst["d"]]
            reduced = min(
                sum((inst["c"][i, j] - prices[j]) * x[j] for j in inst["J"])
                for x in product(*(range(b + 1) for b in bounds)) if sum(x) <= cap
            )
            options.append((cap, inst[cost_key][i] + reduced))
        candidates.append(options)
    feasible = [sum(cost for _, cost in modes) for modes in product(*candidates)
                if not cover or sum(cap for cap, _ in modes) >= sum(inst["d"])]
    return float(np.dot(inst["d"], prices) + min(feasible))


class OfflineOracleTests(unittest.TestCase):
    def test_oracle_and_supergradient_against_enumeration(self):
        inst = small_instance()
        price = np.array([4.0, 4.0])
        for track, boxed, cover in product(("base", "modular"), (False, True), (False, True)):
            with self.subTest(track=track, boxed=boxed, cover=cover):
                oracle = Lagrangian(inst, track)
                result = oracle.evaluate(price, boxed=boxed, cover=cover)
                self.assertAlmostEqual(result.value, enumerate_value(inst, track, price, boxed, cover))
                for other_price in (np.array([1., -3.]), np.array([7., 5.]), np.array([4., 4.01])):
                    other = oracle.evaluate(other_price, boxed=boxed, cover=cover)
                    self.assertLessEqual(other.value, result.value + result.gradient @ (other_price-price) + 1e-8)

    def test_part1_path_and_report_template_are_present(self):
        self.assertTrue((ROOT.parent / "Part1/cfl_data.py").is_file())
        self.assertTrue((ROOT.parent / "Part1/results/part1_results.json").is_file())
        self.assertTrue((ROOT / "source/report_template.tex").is_file())

    def test_report_rounds_maximum_shortfall_outward(self):
        with (ROOT / "results/summary.csv").open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            for key in ("hull", "boxed_warm", "boxed_cold", "unboxed_cold", "unboxed_warm", "lp",
                        "cover", "strong", "cover_initial", "unboxed_warm_initial", "boxed_warm_initial"):
                row[key] = float(row[key])
            row["ip_optimal"] = row["ip_optimal"] == "True"
            row["ip_bound"] = float(row["ip_bound"])
            row["ip"] = float(row["ip"])
        report = results_text(rows, "L")
        self.assertIn(r"within 0.02\% of the hull", report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
