"""Check focused discrepancies and genuinely reference-free ascent evidence."""
import csv
import inspect
import json
from pathlib import Path
import unittest
import numpy as np

ROOT=Path(__file__).resolve().parents[1]


class InterpretationTests(unittest.TestCase):
    def test_exception_values_are_initially_equal_and_later_differ(self):
        with (ROOT/'results/root_lp_exceptions.csv').open() as h:rows=list(csv.DictReader(h))
        self.assertEqual([(r['case'],r['model']) for r in rows],[('S/703/4','C'),('S/703/8','C+')])
        for r in rows:
            a=json.loads((ROOT/r['baseline_source']).read_text());b=json.loads((ROOT/r['heuristic_source']).read_text())
            self.assertAlmostEqual(a['root_samples'][0]['root_lp_objective'],b['root_samples'][0]['root_lp_objective'],places=7)
            self.assertGreater(float(r['difference']),1e-5)
            self.assertEqual(r['internal_bound_history_available'],'False')
            self.assertIn('not identified',r['cause'])

    def test_target_free_optimizer_accepts_no_reference_and_honors_budget(self):
        from run_target_free import target_free
        self.assertEqual(list(inspect.signature(target_free).parameters),['oracle','boxed','updates'])
        class Oracle:
            demand=np.zeros(2)
            def evaluate(self,lam,boxed=True):
                from types import SimpleNamespace
                return SimpleNamespace(value=float(-np.sum((lam-1)**2)),gradient=2*(1-lam))
        a=target_free(Oracle(),True,7);b=target_free(Oracle(),True,7)
        self.assertEqual(a['evaluations'],8);self.assertEqual(a['updates'],7)
        self.assertEqual(a['trace'],b['trace'])

    def test_fixed_budget_experiments_and_preservation_checks(self):
        with (ROOT/'results/target_free_summary.csv').open() as h:rows=list(csv.DictReader(h))
        self.assertEqual(len(rows),8)
        for r in rows:
            self.assertEqual(int(r['target_free_updates']),2000)
            self.assertEqual(int(r['known_target_updates']),2000)
            self.assertLessEqual(float(r['target_free_best']),float(r['reference'])+1e-4)
            self.assertLessEqual(float(r['known_target_best']),float(r['reference'])+1e-4)
        c=json.loads((ROOT/'results/interpretation_coverage.json').read_text())
        self.assertEqual(c['checks'],c['checks_passed']);self.assertEqual(c['supplied_native_files_preserved'],8212)


if __name__=='__main__':unittest.main(verbosity=2)
