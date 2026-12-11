"""Checks that catch cohort selection, censoring, cost and provenance errors."""
import csv
import io
import itertools
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from analysis_part3 import paired_metrics,root_measures,repeated_statistics,discovery_curve,formulation_comparisons


def row(seed,obj,bound,optimal=False,first=None,seconds=1,nodes=10):
    return dict(seed=seed,ratio=2,track='base',strong=False,objective=obj,bound=bound,
        optimal=optimal,first_incumbent_seconds=first,seconds=seconds,nodes=nodes,
        solver_gap=(obj-bound)/obj if obj is not None else None)


class AnalysisTests(unittest.TestCase):
    def test_pairing_excludes_different_missing_subsets(self):
        b=[row(1,10,8,first=1),row(2,None,5),row(3,40,40,True,2,2,100)]
        v=[row(1,10,9,first=.8),row(2,20,10,first=.2),row(3,40,40,True,1.5,3,50)]
        q=paired_metrics(v,b)
        self.assertEqual((q['n_pairs'],q['n_common_feasible'],q['n_common_optimal']),(3,2,1))
        self.assertAlmostEqual(q['baseline_gap_on_common'],.1)
        self.assertAlmostEqual(q['setting_gap_on_common'],.05)
        self.assertEqual((q['node_wins_on_common_optimal'],q['time_wins_on_common_optimal']),(1,0))
        self.assertEqual((q['gained_incumbents'],q['lost_incumbents'],q['earlier_first']),(1,0,2))
        b[0]['solver_gap']=None
        q=paired_metrics(v,b)
        self.assertEqual(q['n_common_gap'],1)
        self.assertEqual((q['baseline_gap_on_common'],q['setting_gap_on_common']),(0,0))

    def test_zero_gap_and_uncertain_root_closure(self):
        q=root_measures(100,100,100,100)
        self.assertIsNone(q['closure_lower']);self.assertIsNone(q['closure_upper'])
        q=root_measures(100,110,120,150)
        self.assertAlmostEqual(q['closure_lower'],.2);self.assertAlmostEqual(q['closure_upper'],.5)
        self.assertLessEqual(q['root_gap_lower'],1-110/130)
        self.assertGreaterEqual(q['root_gap_upper'],1-110/130)

    def test_formulation_pairs_retain_repetition_and_proof_denominators(self):
        a=[]
        for rep in [1,2]:
            for strong in [False,True]:
                a.append(row(701,100,100 if rep==1 or not strong else 90,
                    optimal=rep==1 or not strong,seconds=2 if strong else 1,nodes=5 if strong else 10)|
                    dict(protocol='serial_repeats',family='S',variant='baseline',strong=strong,
                         repetition=rep,iterations=200 if strong else 100))
        q=formulation_comparisons(a)[0]
        self.assertEqual((q['n_pairs'],q['n_common_optimal']),(2,1))
        self.assertEqual((q['linked_node_wins'],q['linked_time_wins']),(1,0))
        self.assertEqual(q['linked_iterations_on_common_optimal'],200)

    def test_repeat_median_and_cost_include_construction(self):
        rows=[]
        for rep,t in enumerate([1,2,3,4,100],1):
            for tag,seconds,cost in [('baseline',1,0),('mip_start',t,2)]:
                rows.append(row(701,100,100,True,1,seconds,10)|
                    dict(variant=tag,repetition=rep,construction_seconds=cost,
                         native_plus_construction=seconds+cost,first_wall_plus_construction=seconds+cost,
                         wall_plus_construction=seconds+cost))
        q=next(r for r in repeated_statistics(rows) if r['variant']=='mip_start')
        self.assertEqual((q['median_seconds'],q['q25_seconds'],q['q75_seconds']),(3,2,4))
        self.assertEqual((q['median_cost_seconds'],q['cost_q25_seconds'],q['cost_q75_seconds']),(5,4,6))
        self.assertEqual(q['median_pair_ratio'],3)

    def test_discovery_keeps_failures_and_handles_soft_limit(self):
        x,y=discovery_curve([dict(first_incumbent_seconds=t) for t in [1,None,3]],5)
        self.assertEqual(x,[0.,1,3,5]);self.assertEqual(y[-1],2/3)
        x,y=discovery_curve([dict(first_incumbent_seconds=t) for t in [1,None,6]],5)
        self.assertEqual(x,sorted(x));self.assertEqual(x[-1],6)
        self.assertEqual(discovery_curve([],5),([],[]))

    def test_completed_supplement_has_matched_full_grids(self):
        status=json.loads((ROOT/'supplement/status.json').read_text())
        if status['stage']!='complete':self.skipTest('Supplemental solves still executing; rerun before final delivery.')
        a=list(csv.DictReader(io.StringIO((ROOT/'results/all_trials.csv').read_text())))
        a=[r for r in a if r['protocol']=='long120']
        self.assertEqual(len(a),216)
        cases=[(701,2),(702,4),(703,8),(701,4),(702,8),(703,2)]
        self.assertEqual({(int(r['seed']),int(r['ratio'])) for r in a},set(cases))
        from run_part3 import VARIANTS
        expected={(s,q,t,h,v) for (s,q),t,h,v in itertools.product(cases,['base','modular'],['False','True'],VARIANTS)}
        self.assertEqual({(int(r['seed']),int(r['ratio']),r['track'],r['strong'],r['variant']) for r in a},expected)
        self.assertTrue(all(float(r['time_limit'])==120 and r['status'] in ['optimal','time_limit'] for r in a))
        b=list(csv.DictReader(io.StringIO((ROOT/'results/repeated_trials.csv').read_text())))
        self.assertEqual(len(b),540)
        self.assertTrue(all(r['optimal']=='True' and float(r['time_limit'])==10 for r in b))
        self.assertEqual({int(r['repetition']) for r in b},{1,2,3,4,5})
        repeat_expected={(s,q,t,h,v) for (s,q),t,h,v in itertools.product([(701,2),(702,4),(703,8)],['base','modular'],['False','True'],VARIANTS)}
        self.assertEqual({(int(r['seed']),int(r['ratio']),r['track'],r['strong'],r['variant'],int(r['repetition'])) for r in b},
                         {(*k,rep) for k,rep in itertools.product(repeat_expected,range(1,6))})
        for r in b:
            raw=json.loads((ROOT/r['file']).read_text())
            self.assertAlmostEqual(float(r['wall_plus_construction']),raw['full_call_wall_plus_start_seconds'])

    def test_reference_sources_are_traceable(self):
        rows=list(csv.DictReader(io.StringIO((ROOT/'results/reference_evidence.csv').read_text())))
        self.assertEqual(len(rows),36)
        for r in rows:
            for field in ['ip_lower_source','ip_upper_source','original_lp_source','strong_lp_source']:
                self.assertTrue((ROOT/r[field]).is_file(),(field,r[field]))
            if r['ip_certificate_source']:
                p=ROOT/r['ip_certificate_source'];self.assertTrue(p.is_file())
                if p.suffix=='.json':
                    raw=json.loads(p.read_text());self.assertTrue(raw['optimal'])
                    self.assertAlmostEqual(raw['objective'],float(r['ip_upper']),places=4)


if __name__=='__main__':unittest.main(verbosity=2)
