"""Mathematical and evidence checks; failures are retained in the report."""
import itertools
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pyomo.environ as pyo

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'vendor'))
from cfl_data import generate
from cfl_part1 import build_cfl, BASE_SETTINGS
from run_part3 import VARIANTS, primal_heuristic, validate_start
from collect_results import gap_interval


def objective(model):
    solver=pyo.SolverFactory('gurobi_direct',manage_env=True,options={'OutputFlag':0})
    result=solver.solve(model,options={**BASE_SETTINGS,'OutputFlag':0},load_solutions=False)
    if str(result.solver.termination_condition)!='optimal':solver.close();return None
    model.solutions.load_from(result)
    val=pyo.value(model.obj);solver.close();return val


class Part3Tests(unittest.TestCase):
    def test_small_IPs_against_exhaustive_opening_patterns(self):
        inst=generate(3,4,2,701)
        for track in ['base','modular']:
            vals=[]
            for pattern in itertools.product(range(2 if track=='base' else 3),repeat=3):
                cap=sum(inst['q'][i] if v==1 else inst['q2'][i] if v==2 else 0 for i,v in enumerate(pattern))
                if cap<sum(inst['d']):continue
                model=build_cfl(inst,track=track,strong=False,relax=True)
                for i,v in enumerate(pattern):
                    if track=='base':model.y[i].fix(int(v==1))
                    else:model.ys[i].fix(int(v==1));model.yl[i].fix(int(v==2))
                val=objective(model)
                if val is not None:vals.append(val)
            exact=min(vals)
            for strong in [False,True]:
                self.assertAlmostEqual(objective(build_cfl(inst,track=track,strong=strong)),exact,places=5)
                lp=objective(build_cfl(inst,track=track,strong=strong,relax=True))
                self.assertLessEqual(lp,exact+1e-5)

    def test_primal_heuristic_is_feasible_without_IP_benchmark(self):
        inst=generate(5,10,2,702)
        with tempfile.TemporaryDirectory() as tmp:
            for track in ['base','modular']:
                start=primal_heuristic(inst,track,Path(tmp)/track)
                validate_start(inst,start,track)

    def test_ratio_example(self):
        # One site, one customer, q=r*d. Weak LP cost f/r; linked LP/IP cost f.
        for r in [2,4,8]:
            inst=dict(I=[0],J=[0],f=[100],q=[10*r],d=[10],c={(0,0):0},q2=[20*r],f2=[160])
            self.assertAlmostEqual(objective(build_cfl(inst,relax=True)),100/r,places=6)
            self.assertAlmostEqual(objective(build_cfl(inst,strong=True,relax=True)),100,places=6)
            self.assertAlmostEqual(objective(build_cfl(inst,track='modular',relax=True)),80/r,places=6)
            self.assertAlmostEqual(objective(build_cfl(inst,track='modular',strong=True,relax=True)),100,places=6)
            self.assertAlmostEqual(objective(build_cfl(inst,track='modular')),100,places=6)

    def test_gap_intervals_contain_every_feasible_optimum(self):
        lo,hi=gap_interval(60,80,100)
        for z in [80,90,100]:self.assertTrue(lo-1e-10<=1-60/z<=hi+1e-10)

    def test_nine_prescribed_variants(self):
        self.assertEqual(len(VARIANTS),9)
        self.assertEqual(VARIANTS['implied_cuts'],{'ImpliedCuts':2})
        self.assertEqual(VARIANTS['heuristics'],{'Heuristics':.05})
        for key,value in VARIANTS.items():
            self.assertLessEqual(len(value),1)

    def test_recorded_checks_and_complete_prescribed_grid(self):
        import csv
        checks=list(csv.DictReader(io.StringIO((ROOT/'results/consistency_checks.csv').read_text())))
        self.assertTrue(checks)
        self.assertTrue(all(r['passed']=='True' for r in checks))
        rows=list(csv.DictReader(io.StringIO((ROOT/'results/experiments.csv').read_text())))
        small=[r for r in rows if r['family']=='S']
        self.assertEqual(len(small),3*3*2*2*9)
        self.assertTrue(all(r['status']=='optimal' for r in small))
        self.assertEqual(len(rows),648)
        self.assertTrue(all(r['source']=='new Pyomo/Gurobi run' for r in rows))
        self.assertTrue(all(r['status'] in ['optimal','time_limit'] for r in rows))
        self.assertTrue(all(float(r['time_limit'])==10 for r in rows))
        lps=list((ROOT/'results').glob('[SL]_*/*/lp.json'))
        self.assertEqual(len(lps),72)
        self.assertTrue(all(json.loads(p.read_text())['optimal'] for p in lps))
        scaling=list(csv.DictReader(io.StringIO((ROOT/'results/scaling.csv').read_text())))
        self.assertEqual(len(scaling),20)
        self.assertTrue(all(r['source']=='new run' for r in scaling))
        audited=list(csv.DictReader(io.StringIO((ROOT/'results/primal_audit.csv').read_text())))
        self.assertGreaterEqual(len(audited),360)
        self.assertTrue(all(r['passed']=='True' for r in audited))

    def test_missing_and_censored_results_are_not_numeric_zeroes(self):
        import csv
        rows=list(csv.DictReader(io.StringIO((ROOT/'results/experiments.csv').read_text())))
        for row in rows:
            if row['status']=='not_run_license':
                self.assertEqual(row['objective'],'');self.assertEqual(row['nodes'],'');self.assertEqual(row['seconds'],'')
            if row['objective']=='':
                self.assertEqual(row.get('first_incumbent_seconds',''),'')
                self.assertEqual(row.get('solver_gap',''),'')
                self.assertEqual(row['optimal'],'False')
            if row['status']=='time_limit':
                self.assertEqual(row['optimal'],'False')
                self.assertGreaterEqual(float(row['seconds']),9.99)


if __name__=='__main__':unittest.main(verbosity=2)
