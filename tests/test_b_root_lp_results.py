"""Audit the new Part 3(b) measurements independently of report rounding."""
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import unittest

import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def rows(name):
    with (ROOT/'results'/name).open(newline='') as handle:return list(csv.DictReader(handle))


class BaselineHeuristicRootTests(unittest.TestCase):
    def test_complete_paired_single_factor_grid(self):
        data=rows('baseline_heuristic_root_lp.csv')
        expected=set(itertools.product(['S','L'],[701,702,703],[2,4,8],['base','modular'],['False','True'],['baseline','heuristics']))
        observed={(r['family'],int(r['seed']),int(r['ratio']),r['track'],r['strong'],r['variant']) for r in data}
        self.assertEqual((len(data),observed),(144,expected))
        for r in data:
            raw=json.loads((ROOT/r['file']).read_text())
            settings=raw['settings']
            self.assertEqual(settings['Heuristics'],0 if r['variant']=='baseline' else .05)
            for k,value in [('Presolve',0),('Cuts',0),('Threads',1),('Seed',0),('TimeLimit',300),('MIPGap',0),('MIPGapAbs',0)]:
                self.assertEqual(settings[k],value)
            self.assertTrue(raw['root_complete'])
            self.assertEqual(raw['root_samples'][-1]['node_status'],2)
            self.assertEqual(raw['root_samples'][-1]['explored_nodes'],0)

    def test_vectors_and_reference_gaps(self):
        data=rows('baseline_heuristic_root_lp.csv')
        for r in data:
            p=ROOT/r['vector_file'];raw=json.loads((ROOT/r['file']).read_text())
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),raw['root_lp_vector_sha256'])
            with np.load(p,allow_pickle=False) as v:
                z=math.fsum(float(a)*float(b) for a,b in zip(v['objective_coefficients'],v['values']))+float(v['objective_constant'])
            self.assertAlmostEqual(z,float(r['root_lp_objective']),places=7)
            ip=float(r['ip_upper']);self.assertAlmostEqual(ip,float(r['ip_lower']),places=5)
            self.assertAlmostEqual(float(r['root_gap_upper']),max(0.,1-z/ip),places=9)
        groups=rows('baseline_heuristic_root_lp_grouped.csv');self.assertEqual(len(groups),16)
        for g in groups:
            selected=[r for r in data if all(r[k]==g[k] for k in ['family','track','strong','variant'])]
            self.assertEqual(len(selected),9)
            self.assertAlmostEqual(float(g['mean_root_gap_upper']),sum(float(r['root_gap_upper']) for r in selected)/9,places=10)

    def test_existing_native_results_and_predictions_remain_unchanged(self):
        coverage=json.loads((ROOT/'results/baseline_heuristic_root_lp_coverage.json').read_text())
        self.assertEqual(coverage['checks'],coverage['checks_passed'])
        self.assertEqual(coverage['native_files_preserved'],7486)
        self.assertTrue(all(r['passed']=='True' for r in rows('baseline_heuristic_root_lp_checks.csv')))
        frozen=json.loads((ROOT/'root_lp_baseline_heuristics/original_native_sha256.json').read_text())
        self.assertEqual(sum('/root_lp_measurements/runs/' in '/'+r and r.endswith('_root_lp_vector.npz') for r in frozen),144)
        self.assertEqual((ROOT/'predictions.json').read_bytes(),(ROOT/'reference/original10s_tables/predictions.json').read_bytes())


if __name__=='__main__':unittest.main(verbosity=2)
