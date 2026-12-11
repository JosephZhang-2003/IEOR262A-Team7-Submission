"""Independent checks of the demand-relaxed oracle and saved experiment results."""
from itertools import product
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from lagrangian import Lagrangian
from run_part2 import build_cfl, checks, family, hull_lp, solve

ROOT = Path(__file__).resolve().parent


def toy(q, q2, d, f, f2, c):
    return dict(I=list(range(len(q))), J=list(range(len(d))), q=q, q2=q2, d=d,
                f=f, f2=f2, c={(i, j): v for i, row in enumerate(c)
                                for j, v in enumerate(row)})


def enumerate_modes(inst, track, multipliers, boxed, cover):
    """Enumeration is valid here since integral capacities give integral vertices."""
    options = (("q", "f"),) if track == "base" else (("q", "f"), ("q2", "f2"))
    states = []
    for i in inst["I"]:
        row = [(0, 0)]
        for q, f in options:
            cap = inst[q][i]
            limits = [min(cap, d) if boxed else cap for d in inst["d"]]
            value = min(sum((inst["c"][i, j] - multipliers[j]) * x[j]
                            for j in inst["J"])
                        for x in product(*(range(limit+1) for limit in limits))
                        if sum(x) <= cap)
            row.append((cap, inst[f][i] + value))
        states.append(row)
    value = min(sum(cost for _, cost in pattern) for pattern in product(*states)
                if not cover or sum(cap for cap, _ in pattern) >= sum(inst["d"]))
    return np.dot(inst["d"], multipliers) + value


class Part2Tests(unittest.TestCase):
    def setUp(self):
        self.inst = toy([2, 3, 2], [4, 6, 4], [2, 3], [4, 6, 5],
                        [7, 9, 8], [[1, 4], [2, 2], [0, 3]])

    def test_oracle_and_supergradient(self):
        price = np.array([4., 4.])
        for track, boxed, cover in product(("base", "modular"), (False, True),
                                           (False, True)):
            with self.subTest(track=track, boxed=boxed, cover=cover):
                oracle = Lagrangian(self.inst, track)
                result = oracle.evaluate(price, boxed=boxed, cover=cover)
                self.assertAlmostEqual(result.value,
                    enumerate_modes(self.inst, track, price, boxed, cover))
                if cover:
                    self.assertGreaterEqual(sum(oracle.capacity[oracle.sites, result.modes]), 5)
                for shifted in (np.array([1., -3.]), np.array([7., 5.]),
                                np.array([4., 4.01])):
                    other = oracle.evaluate(shifted, boxed=boxed, cover=cover)
                    self.assertLessEqual(other.value,
                        result.value + result.gradient @ (shifted - price) + 1e-8)

    def test_cover_can_strictly_raise_the_bound(self):
        inst = toy([6, 6], [12, 12], [10], [6, 6], [10, 10], [[0], [0]])
        oracle = Lagrangian(inst, "base")
        self.assertAlmostEqual(oracle.evaluate(np.array([1.])).value, 10)
        self.assertAlmostEqual(oracle.evaluate(np.array([0.]), cover=True).value, 12)

    def test_modular_hull_strengthens_compact_formulation(self):
        inst = toy([10], [20], [5, 5, 5], [10], [20], [[0, 0, 0]])
        with tempfile.TemporaryDirectory() as directory:
            result = hull_lp(inst, Path(directory))
            model = build_cfl(inst, track="modular", strong=True, relax=True)
            compact = solve(model, Path(directory), "modular_compact")
        self.assertAlmostEqual(compact["objective"], 15)
        self.assertAlmostEqual(result["objective"], 20)
        price = np.array(result["duals"])
        self.assertAlmostEqual(Lagrangian(inst, "modular").evaluate(price).value, 20)

    def test_archived_part1_reference(self):
        old_path = ROOT.parent / "Part1_Team7/results/part1_results.json"
        new_path = ROOT / "results/S_s701_r4/evidence.json"
        old = json.loads(old_path.read_text())["runs"]
        new = json.loads(new_path.read_text())["tracks"]
        for row in old:
            if row["relaxation"]:
                key = "strong" if row["strong"] else "lp"
            else:
                key = "ip"
            value = new[row["track"]]["benchmarks"][key]["objective"]
            self.assertAlmostEqual(value, row["objective"], places=4)

    def test_saved_grid(self):
        for fam, seed, ratio in product(("S", "L"), (701, 702, 703), (2, 4, 8)):
            path = ROOT / f"results/{fam}_s{seed}_r{ratio}/evidence.json"
            data = json.loads(path.read_text())
            inst = family(fam, ratio=ratio, seed=seed)
            with self.subTest(family=fam, seed=seed, ratio=ratio):
                self.assertEqual((data["family"], data["seed"], data["ratio"]),
                                 (fam, seed, ratio))
                for track, item in data["tracks"].items():
                    refs, rows = item["benchmarks"], item["runs"]
                    self.assertIsNotNone(refs, f"Missing Gurobi benchmarks for {track}")
                    self.assertTrue(all(checks(refs, rows).values()))
                    for name in ("lp", "strong", "hull"):
                        self.assertTrue(refs[name]["optimal"])
                    self.assertIn(refs["ip"]["status"], {"optimal", "maxTimeLimit"})
                    if refs["ip"]["objective"] is not None:
                        self.assertLessEqual(refs["ip"]["bound"],
                                             refs["ip"]["objective"] + 1e-4)
                    if fam == "S":
                        self.assertTrue(refs["ip"]["optimal"])
                    oracle = Lagrangian(inst, track)
                    for tag, run in rows.items():
                        if tag.endswith("_certificate"):
                            continue
                        boxed = not tag.startswith("unboxed")
                        price = np.array(run["multipliers"])
                        result = oracle.evaluate(price, boxed=boxed, cover=tag == "cover")
                        self.assertAlmostEqual(result.value, run["best"], places=5)
                        self.assertAlmostEqual(max(line[0] for line in run["trace"]),
                                               run["best"], places=5)
                        self.assertAlmostEqual(run["trace"][run["best_at"]][0],
                                               run["best"], places=5)


if __name__ == "__main__":
    unittest.main()
