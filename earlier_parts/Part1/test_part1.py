"""Required numerical consistency checks and small model counterexamples.

Run: python -m unittest -v test_part1
The small solves require a functioning Gurobi installation/license.
"""
import csv
import json
import unittest
from pathlib import Path

import pyomo.environ as pyo

from cfl_part1 import BASE_SETTINGS, build_cfl

ROOT = Path(__file__).resolve().parent


def toy_instance():
    return dict(I=[0],J=[0],f=[100],q=[20],d=[10],c={(0,0):0},q2=[40],f2=[160])


def tiny_solve(model):
    result=pyo.SolverFactory("gurobi_direct").solve(model,options={**BASE_SETTINGS,"OutputFlag":0})
    if result.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise AssertionError(str(result.solver.termination_condition))
    return pyo.value(model.obj)


class Part1Tests(unittest.TestCase):
    def test_base_strengthening_cuts_fractional_optimum(self):
        t=toy_instance()
        self.assertAlmostEqual(tiny_solve(build_cfl(t,relax=True)),50)
        self.assertAlmostEqual(tiny_solve(build_cfl(t,relax=True,strong=True)),100)
        self.assertAlmostEqual(tiny_solve(build_cfl(t)),100)
        self.assertAlmostEqual(tiny_solve(build_cfl(t,strong=True)),100)

    def test_modular_strengthening_preserves_integer_optimum(self):
        t=toy_instance()
        self.assertAlmostEqual(tiny_solve(build_cfl(t,track="modular",relax=True)),40)
        self.assertAlmostEqual(tiny_solve(build_cfl(t,track="modular",relax=True,strong=True)),100)
        self.assertAlmostEqual(tiny_solve(build_cfl(t,track="modular")),100)
        self.assertAlmostEqual(tiny_solve(build_cfl(t,track="modular",strong=True)),100)

    def test_total_capacity_is_lp_redundant(self):
        t=toy_instance();m=build_cfl(t,relax=True)
        before=tiny_solve(m)
        m.total_capacity=pyo.Constraint(expr=sum(t["q"][i]*m.y[i] for i in m.I)>=sum(t["d"]))
        self.assertAlmostEqual(tiny_solve(m),before)

    def test_base_fractional_witness(self):
        t=toy_instance();m=build_cfl(t,relax=True,strong=True)
        m.y[0].value=.5;m.x[0,0].value=10
        self.assertEqual(pyo.value(m.capacity[0].body),0)
        self.assertEqual(pyo.value(m.demand[0].body),10)
        self.assertGreater(pyo.value(m.link[0,0].body),0)

    def test_modular_fractional_witness(self):
        t=toy_instance();m=build_cfl(t,track="modular",relax=True,strong=True)
        m.ys[0].value=.5;m.yl[0].value=0;m.x[0,0].value=10
        self.assertLessEqual(pyo.value(m.exclusive[0].body),1)
        self.assertEqual(pyo.value(m.capacity[0].body),0)
        self.assertGreater(pyo.value(m.link[0,0].body),0)

    def test_modular_links_do_not_claim_complete_hull(self):
        # A concrete point in the compact modular LP, outside the local hull.
        t=dict(I=[0],J=[0,1,2],f=[100],q=[10],q2=[20],f2=[160],
               d=[5,5,5],c={(0,j):0 for j in range(3)})
        m=build_cfl(t,track="modular",strong=True,relax=True)
        m.ys[0].value=.5;m.yl[0].value=.5
        for j in t["J"]:m.x[0,j].value=5
        self.assertLessEqual(pyo.value(m.capacity[0].body),0)
        for j in t["J"]:self.assertLessEqual(pyo.value(m.link[0,j].body),0)
        # Valid for integer local states: total shipment <= 10*ys+15*yl.
        self.assertGreater(15,10*.5+15*.5)

    def test_saved_experiment_consistency(self):
        data=json.loads((ROOT/"results"/"part1_results.json").read_text())
        self.assertEqual(data["metadata"]["team"],7)
        self.assertIn(data["metadata"]["seed"],[701,702,703])
        self.assertTrue(all(v is True for v in data["consistency_checks"].values()))
        self.assertEqual(len(data["runs"]),8)
        for r in data["runs"]:
            self.assertTrue(r["optimal"])
            self.assertTrue(r["checks"]["passed"])
            self.assertAlmostEqual(r["objective"],r["fixed_cost"]+r["shipping_cost"],places=6)

    def test_saved_csv_solutions_independently(self):
        # Rebuild every reported objective and feasibility residual from raw CSVs.
        data=json.loads((ROOT/"results"/"part1_results.json").read_text())
        inst=json.loads((ROOT/"results"/"instance.json").read_text())
        for r in data["runs"]:
            tag=f"{r['track']}_{'strong' if r['strong'] else 'original'}_{'lp' if r['relaxation'] else 'ip'}"
            with (ROOT/"results"/f"{tag}_openings.csv").open() as f:
                op={int(z["site_zero_based"]):z for z in csv.DictReader(f)}
            x={(i,j):0. for i in inst["I"] for j in inst["J"]}
            with (ROOT/"results"/f"{tag}_shipments.csv").open() as f:
                for z in csv.DictReader(f):x[int(z["site_zero_based"]),int(z["customer_zero_based"])]=float(z["quantity"])
            ys={i:float(op[i]["small_or_base"]) for i in inst["I"]}
            yl={i:float(op[i]["large"]) for i in inst["I"]}
            for j in inst["J"]:self.assertAlmostEqual(sum(x[i,j] for i in inst["I"]),inst["d"][j],places=5)
            for i in inst["I"]:
                self.assertGreaterEqual(ys[i],-1e-6);self.assertGreaterEqual(yl[i],-1e-6)
                self.assertLessEqual(ys[i]+yl[i],1+1e-6)
                self.assertLessEqual(sum(x[i,j] for j in inst["J"]),inst["q"][i]*ys[i]+inst["q2"][i]*yl[i]+1e-5)
                if not r["relaxation"]:
                    self.assertAlmostEqual(ys[i],round(ys[i]),places=6)
                    self.assertAlmostEqual(yl[i],round(yl[i]),places=6)
                if r["strong"] or not r["relaxation"]:
                    for j in inst["J"]:self.assertLessEqual(x[i,j],inst["d"][j]*(ys[i]+yl[i])+1e-5)
            self.assertGreaterEqual(min(x.values()),-1e-6)
            obj=sum(inst["f"][i]*ys[i]+inst["f2"][i]*yl[i] for i in inst["I"])
            obj+=sum(inst["shipping_cost_matrix"][i][j]*v for (i,j),v in x.items())
            self.assertAlmostEqual(obj,r["objective"],places=5)


if __name__=="__main__":
    unittest.main()
