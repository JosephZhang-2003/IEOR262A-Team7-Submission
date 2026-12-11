"""Verify measured node solutions, complete coverage and fair root closure summaries."""
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import unittest

import numpy as np

ROOT=Path(__file__).resolve().parents[1]


class ExactRootLPTests(unittest.TestCase):
    def rows(self,name):
        with (ROOT/'results'/name).open(newline='') as handle:return list(csv.DictReader(handle))

    def test_all_144_measured_cells_and_valid_source_files(self):
        rows=self.rows('exact_root_lp.csv')
        expected=set(itertools.product(['S','L'],[701,702,703],[2,4,8],['base','modular'],['False','True'],['all_cuts','implied_cuts']))
        actual={(r['family'],int(r['seed']),int(r['ratio']),r['track'],r['strong'],r['variant']) for r in rows}
        self.assertEqual((len(rows),actual),(144,expected))
        for r in rows:
            self.assertEqual(r['root_complete'],'True');self.assertTrue(r['root_lp_objective'])
            self.assertEqual(float(r['diagnostic_limit']),300)
            self.assertTrue((ROOT/r['file']).is_file() and (ROOT/r['vector_file']).is_file())

    def test_saved_relaxations_reconstruct_full_precision_objectives(self):
        for r in self.rows('exact_root_lp.csv'):
            raw=json.loads((ROOT/r['file']).read_text())
            p=ROOT/r['vector_file']
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),raw['root_lp_vector_sha256'])
            with np.load(p,allow_pickle=False) as v:
                objective=math.fsum(float(a)*float(b) for a,b in zip(v['objective_coefficients'],v['values']))+float(v['objective_constant'])
            self.assertAlmostEqual(objective,float(r['root_lp_objective']),places=7)
            self.assertEqual(raw['root_samples'][-1]['node_status'],2)
            self.assertEqual(raw['root_samples'][-1]['explored_nodes'],0)

    def test_per_instance_ratios_are_averaged_with_valid_counts(self):
        rows=self.rows('exact_root_lp.csv');groups=self.rows('exact_root_lp_grouped.csv')
        self.assertEqual(len(groups),16)
        for g in groups:
            r=[x for x in rows if all(x[k]==g[k] for k in ['family','track','strong','variant'])]
            self.assertEqual(len(r),9)
            valid=[]
            for x in r:
                lp,z,ip=map(float,[x['lp'],x['root_lp_objective'],x['ip_upper']])
                if abs(ip-lp)<=1e-8:self.assertEqual(x['closure_lower'],'')
                else:
                    expected=max(0.,z-lp)/(ip-lp)
                    self.assertAlmostEqual(float(x['closure_lower']),expected,places=8)
                    valid.append(expected)
            self.assertEqual(int(g['closure_valid']),len(valid))
            if valid:self.assertAlmostEqual(float(g['mean_closure_lower']),sum(valid)/len(valid),places=8)

    def test_archived_proxies_and_fresh_metric_remain_distinct(self):
        old=self.rows('root_measurement_audit.csv');new=self.rows('exact_root_lp.csv')
        self.assertEqual(len(old),144)
        self.assertEqual(sum(r['matches_displayed_precision']=='False' for r in old),18)
        self.assertTrue(all(r['final_root_lp_captured']=='False' for r in old))
        self.assertTrue(any(abs(float(r['root_lp_minus_fresh_proxy']))>1e-5 for r in new))
        checks=self.rows('exact_root_lp_checks.csv')
        self.assertTrue(checks and all(r['passed']=='True' for r in checks))
        self.assertEqual(sum(r['check']=='Uploaded native evidence unchanged byte for byte' for r in checks),6900)


if __name__=='__main__':unittest.main(verbosity=2)
