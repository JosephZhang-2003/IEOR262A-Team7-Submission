"""Check amended scope, complete paired cells, preserved data and resume behavior."""
import contextlib
import csv
import hashlib
import io
import itertools
import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import run_long120_extension as extension
from run_part3 import BASE, VARIANTS


class LongExtensionTests(unittest.TestCase):
    def test_three_added_cases_preserve_balanced_selected_cohort(self):
        self.assertEqual(extension.CASES,[(701,4),(702,8),(703,2)])
        self.assertFalse(set(extension.CASES)&set(extension.RETAINED_CASES))
        cells=extension.paths()
        self.assertEqual(len(cells),108)
        self.assertEqual(len({str(c[0]) for c in cells}),108)
        cases=extension.CASES+extension.RETAINED_CASES
        self.assertEqual({s:sum(x==s for x,q in cases) for s in [701,702,703]},dict.fromkeys([701,702,703],2))
        self.assertEqual({q:sum(x==q for s,x in cases) for q in [2,4,8]},dict.fromkeys([2,4,8],2))

    def test_deferred_case_cannot_start_optimization(self):
        with (patch.object(extension.run_supplement,'worker',side_effect=AssertionError('Deferred case cannot run')),
              contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(extension.worker(701,8,'base'),0)

    def test_new_grid_has_actual_results_and_exact_preserved_evidence(self):
        plan=json.loads((extension.DEST/'plan.json').read_text())
        status=json.loads((extension.DEST/'status.json').read_text())
        self.assertEqual((plan['expected_new_mips'],status['completed_mips']),(108,108))
        self.assertEqual(status['stage'],'complete')
        self.assertEqual({(r['seed'],r['ratio']) for r in plan['cases']},set(extension.CASES))
        for cell in extension.paths():
            self.assertTrue(extension.retained(cell),str(cell[0]))
            p=cell[0];r=json.loads(p.read_text())
            old=ROOT/'results'/p.parent.parent.name/p.parent.name/p.name
            self.assertEqual(r['data_sha256'],json.loads(old.read_text())['data_sha256'])
            self.assertEqual(r['optimal'],r['status']=='optimal')
            self.assertTrue(p.with_suffix('.log').is_file())
            if r['variant']=='baseline':
                self.assertTrue(p.with_suffix('.lp').is_file())
        for rel,h in plan['existing_evidence_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest(),h,rel)
        actual=[p for p in (extension.DEST/'long120/results').glob('*/*/*.json') if p.stem in VARIANTS]
        self.assertEqual(len(actual),108)
        batches=list(csv.DictReader((ROOT/'results/long120_batch_summaries.csv').open()))
        self.assertEqual(len(batches),108)
        self.assertTrue(all(int(r['n'])==int(r['n_planned'])==3 for r in batches))
        budget=list(csv.DictReader((ROOT/'results/long120_budget_pairs.csv').open()))
        self.assertEqual(len(budget),324)
        self.assertEqual(len({(r['seed'],r['ratio'],r['track'],r['strong'],r['variant']) for r in budget}),324)
        self.assertTrue(all(float(r['ten_time_limit'])==10 and float(r['long_time_limit'])==120 for r in budget))
        self.assertTrue(all((ROOT/r[k]).is_file() for r in budget for k in ['ten_file','long_file']))
        resume=json.loads((extension.DEST/'resume_plan.json').read_text())
        self.assertEqual(resume['completed_cells_before_resume'],95)
        self.assertEqual(len(resume['missing_cells']),13)
        for rel,h in resume['completed_native_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest(),h,rel)
        interrupted=list(extension.DEST.glob('long120/results/*/*/interrupted_runs/*/interruption_record.json'))
        self.assertEqual(len(interrupted),1)
        self.assertTrue(all((ROOT/f).is_file() for f in resume['archived_uncommitted_files']))

    def test_completed_extension_resume_does_not_start_or_rewrite(self):
        watched=[extension.DEST/n for n in ['plan.json','environment.json','status.json','outcomes.json']]
        before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
        with (patch.object(sys,'argv',['runner']),patch.object(extension,'license_probe',
                side_effect=AssertionError('Completed extension must not start a solver session')),
              contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(extension.main(),0)
        self.assertEqual(before,{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in watched})


if __name__=='__main__':unittest.main(verbosity=2)
