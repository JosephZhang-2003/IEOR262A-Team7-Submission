"""Verify the completed assigned grid, fixed controls, retained evidence and resume."""
import contextlib
import csv
import hashlib
import io
import itertools
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import run_final_L120 as final
from run_part3 import BASE, VARIANTS
from audit_solver_logs import number, display_tolerance


class FinalL120Tests(unittest.TestCase):
    def test_final_three_complete_assigned_seed_ratio_grid(self):
        self.assertEqual(final.CASES,[(701,8),(702,2),(703,4)])
        self.assertFalse(set(final.CASES)&set(final.RETAINED_CASES))
        cases=final.CASES+final.RETAINED_CASES
        self.assertEqual(set(cases),set(itertools.product([701,702,703],[2,4,8])))
        self.assertEqual(len(cases),9)
        cells=final.paths()
        self.assertEqual(len(cells),108)
        self.assertEqual(len({str(c[0]) for c in cells}),108)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'baseline.json';p.write_text('{"status":')
            self.assertFalse(final.retained((p,701,8,'base',False,'baseline')))
            self.assertEqual(p.read_text(),'{"status":')  # raw partial evidence stays available for archiving

    def test_actual_final_results_and_all_nine_paired_cases(self):
        plan=json.loads((final.DEST/'plan.json').read_text())
        status=json.loads((final.DEST/'status.json').read_text())
        self.assertEqual((status['stage'],status['completed_mips']),('complete',108))
        self.assertEqual((plan['expected_new_mips'],plan['expected_retained_mips'],plan['expected_complete_mips']),(108,216,324))
        for cell in final.paths():
            self.assertTrue(final.retained(cell),str(cell[0]))
            p=cell[0];r=json.loads(p.read_text())
            old=json.loads((ROOT/'results'/p.parent.parent.name/p.parent.name/p.name).read_text())
            self.assertEqual(r['data_sha256'],old['data_sha256'])
            self.assertEqual(r['optimal'],r['status']=='optimal')
            self.assertTrue(p.with_suffix('.log').is_file())
            log=p.with_suffix('.log').read_text()
            self.assertIn('Optimal solution found' if r['optimal'] else 'Time limit reached',log)
            self.assertIn('Thread count was 1 ',log)
            terminal=re.findall(r'Best objective ([^,]+), best bound ([^,]+),',log)
            self.assertTrue(terminal,str(p))
            for field,token in zip(['objective','bound'],terminal[-1]):
                value=number(token)
                if r[field] is None:self.assertIsNone(value)
                else:
                    self.assertIsNotNone(value)
                    self.assertLessEqual(abs(r[field]-value),display_tolerance(token),str(p))
            for k,v in (BASE|VARIANTS[r['variant']]|dict(TimeLimit=120)).items():
                if k in r['effective_parameters']:self.assertEqual(r['effective_parameters'][k],v)
            if r['variant']=='baseline':self.assertTrue(p.with_suffix('.lp').is_file())
        pairs=list(csv.DictReader((ROOT/'results/long120_budget_pairs.csv').open()))
        actual={(int(r['seed']),int(r['ratio']),r['track'],r['strong'],r['variant']) for r in pairs}
        expected=set(itertools.product([701,702,703],[2,4,8],['base','modular'],['False','True'],VARIANTS))
        self.assertEqual((len(pairs),actual),(324,expected))
        self.assertTrue(all(float(r['ten_time_limit'])==10 and float(r['long_time_limit'])==120 for r in pairs))
        groups=list(csv.DictReader((ROOT/'results/grouped_results.csv').open()))
        self.assertTrue(all(int(r['n'])==int(r['n_planned'])==9 for r in groups))
        summaries=list(csv.DictReader((ROOT/'results/long120_budget_summaries.csv').open()))
        self.assertEqual(len(summaries),36)
        for s in summaries:
            paired=[r for r in pairs if all(r[k]==s[k] for k in ['track','strong','variant'])]
            common=[r for r in paired if r['ten_solver_gap'] and r['long_solver_gap']]
            self.assertEqual(int(s['n_pairs']),9)
            self.assertEqual(int(s['n_common_gap']),len(common))
            for label in ['ten','long']:
                self.assertEqual(int(s[label+'_feasible']),sum(bool(r[label+'_objective']) for r in paired))
                self.assertEqual(int(s[label+'_n_bound']),sum(bool(r[label+'_bound']) for r in paired))
                if common:self.assertAlmostEqual(float(s[label+'_mean_gap_common']),
                    sum(float(r[label+'_solver_gap']) for r in common)/len(common))

    def test_prior_native_evidence_and_hardware_are_preserved(self):
        plan=json.loads((final.DEST/'plan.json').read_text())
        self.assertEqual(plan['representative_curve_case'],dict(seed=701,ratio=8))
        self.assertEqual((plan['max_solver_processes'],plan['solver_threads']),(2,1))
        self.assertTrue(plan['existing_evidence_sha256'])
        for rel,h in plan['existing_evidence_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest(),h,rel)
        initial=json.loads((ROOT/'supplement/environment.json').read_text())
        current=json.loads((final.DEST/'environment.json').read_text())
        for field in ['cpu_model','logical_cpus','affinity_cpus','memory_gib','platform',
                      'python','numpy','pyomo','gurobi','solver_threads','long_concurrency']:
            self.assertEqual(initial[field],current[field],field)

    def test_completed_resume_has_no_solver_or_metadata_mutation(self):
        watched=[final.DEST/n for n in ['plan.json','environment.json','status.json','outcomes.json']]
        before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
        with (patch.object(sys,'argv',['runner']),patch.object(final,'license_probe',
              side_effect=AssertionError('Completed batch must not acquire a new solver session')),
              patch.object(final.run_supplement,'worker',side_effect=AssertionError('Completed native records must not rerun')),
              contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(final.main(),0)
        self.assertEqual(before,{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in watched})


if __name__=='__main__':unittest.main(verbosity=2)
