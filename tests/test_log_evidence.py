"""Regression checks for the review's mechanism, timing and provenance issues."""
import csv
import contextlib
import hashlib
import io
import itertools
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from audit_solver_logs import progress_rows,root_log_comparison,display_tolerance,log_markers
from build_report import milliseconds
from run_part3 import BASE


class LogEvidenceTests(unittest.TestCase):
    def test_open_child_row_is_not_the_same_cut_snapshot(self):
        text='''     0     0 100.0000 0 3 - 100.0000 - - 0s
     0     2 105.0000 0 3 - 105.0000 - - 0s
     2     2 106.0000 1 2 - 106.0000 - - 1s'''
        r=root_log_comparison({'root_bound':100.,'root_samples':[{'bound':100.}]},text)
        self.assertEqual((r['log_bound'],r['departure_bound']),(100,105))
        self.assertEqual(r['comparison'],'matches_cut_stage')
        self.assertFalse(r['matches_departure_display'])
        r=root_log_comparison({'root_bound':105.,'root_samples':[{'bound':105.}]},text)
        self.assertEqual(r['comparison'],'matches_departure')

    def test_printed_precision_and_marker_semantics(self):
        self.assertAlmostEqual(display_tolerance('1.00000e+03'),.0050001)
        self.assertAlmostEqual(display_tolerance('1000.0000'),.000050001)
        text='''Found heuristic solution: objective 200.0
H    0     1                    150.000 100.000 33.3% - 0s
*    2     1               1    140.000 110.000 21.4% 4.0 0s'''
        m=log_markers(text)
        self.assertEqual((m['h_marker_count'],m['branching_marker_count'],m['found_heuristic_messages']),(1,1,1))
        self.assertEqual(m['norel_named_messages'],0)

    def test_milliseconds_preserve_small_nonzero_times(self):
        self.assertEqual(milliseconds(.00036),'0.36')
        self.assertNotEqual(milliseconds(.0000005),'0.00')
        self.assertEqual(milliseconds(None),'--')
        self.assertEqual(milliseconds(0),'0.00')

    def test_representative_callbacks_have_identified_log_support(self):
        rows=list(csv.DictReader(io.StringIO((ROOT/'results/root_log_audit.csv').read_text())))
        self.assertEqual(len(rows),24)
        self.assertTrue(all(r['matches_cut_stage_display']=='True' or r['matches_departure_display']=='True' for r in rows))
        self.assertTrue(any(r['matches_cut_stage_display']!=r['matches_departure_display'] for r in rows))
        self.assertTrue(all((ROOT/r['source_file']).exists() and (ROOT/r['log_file']).exists() for r in rows))

    def test_scaling_confirmation_uses_full_matched_twenty_cell_grid(self):
        paths=list((ROOT/'supplement_scaling120/results').glob('*/*/baseline.json'))
        data=[json.loads(p.read_text()) for p in paths]
        self.assertEqual(len(data),20)
        actual={(r['sites'],r['track'],r['strong']) for r in data}
        self.assertEqual(actual,set(itertools.product([20,40,60,80,100],['base','modular'],[False,True])))
        self.assertEqual(json.loads((ROOT/'supplement_scaling120/status.json').read_text())['stage'],'complete')
        for p,r in zip(paths,data):
            self.assertEqual(r['experiment'],'scaling120')
            self.assertEqual(r['settings']['TimeLimit'],120)
            self.assertTrue(all(r['settings'][k]==v for k,v in BASE.items()))
            old=json.loads((ROOT/'results'/p.parent.parent.name/p.parent.name/'baseline.json').read_text())
            self.assertEqual(r['data_sha256'],old['data_sha256'])
            self.assertEqual(r['optimal'],r['status']=='optimal')
        # Rebuilding a completed protocol must preserve its historical metadata.
        import run_scaling120,run_supplement,complete_roots
        watched=[ROOT/'supplement/status.json',ROOT/'supplement/outcomes.json',
                 ROOT/'supplement_scaling120/status.json',ROOT/'supplement_scaling120/outcomes.json',
                 ROOT/'root_diagnostics/outcomes.json']
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
        for module in [run_scaling120,run_supplement]:
            with patch.object(sys,'argv',['runner']),patch.object(module,'license_probe',
                    side_effect=AssertionError('A retained grid must not start a new license/solver session')),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(),0)
        with patch.object(sys,'argv',['roots']),patch.object(complete_roots.subprocess,'run',
                side_effect=AssertionError('A retained root grid must not run another solve')),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(complete_roots.main(),0)
        self.assertEqual(before,{p:hashlib.sha256(p.read_bytes()).hexdigest() for p in watched})

    def test_faster_first_solution_does_not_imply_better_quality_or_proof(self):
        prefix=ROOT/'results/S_s701_r4/base_original'
        b=json.loads((prefix/'baseline.json').read_text());f=json.loads((prefix/'focus_feasible.json').read_text())
        def first(r):return next(e['incumbent'] for e in r['trace'] if e['event']=='solution')
        self.assertLess(f['first_incumbent_seconds'],b['first_incumbent_seconds'])
        self.assertGreater(first(f),first(b))
        self.assertGreater(f['seconds'],b['seconds'])
        self.assertEqual((b['settings']['Heuristics'],f['settings']['Heuristics']),(0,0))
        def quality_time(r):
            return min(e['seconds'] for e in r['trace'] if e.get('incumbent') is not None
                       and e['incumbent']<=1.01*b['objective']+1e-8)
        self.assertGreater(quality_time(f),quality_time(b))
        self.assertGreaterEqual(quality_time(f),f['first_incumbent_seconds'])


if __name__=='__main__':unittest.main(verbosity=2)
