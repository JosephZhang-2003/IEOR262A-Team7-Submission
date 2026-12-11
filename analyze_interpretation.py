"""Check focused root discrepancies, target-free traces and native preservation."""
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'earlier_parts/Part2'))
sys.path.insert(0,str(ROOT/'earlier_parts/Part1'))
from lagrangian import Lagrangian
from cfl_data import family


def write(path,rows):
    with path.open('w',newline='') as handle:
        w=csv.DictWriter(handle,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def analyze():
    checks=[];focused=[];callbacks=[]
    def check(name,passed,source):checks.append(dict(check=name,passed=bool(passed),source=source))
    for seed,ratio,strong in [(703,4,False),(703,8,True)]:
        form='modular_'+('strong' if strong else 'original')
        folder=ROOT/f'root_lp_baseline_heuristics/runs/S_s{seed}_r{ratio}'/form
        pair=[json.loads((folder/f'{tag}.json').read_text()) for tag in ['baseline','heuristics']]
        a,b=pair
        check('Same declared input and model dimensions',a['data_sha256']==b['data_sha256'] and
              a['num_vars']==b['num_vars'] and a['num_constraints']==b['num_constraints'],str(folder.relative_to(ROOT)))
        keys=set(a['settings'])|set(b['settings'])
        check('Heuristics is the only changed control',{k for k in keys if a['settings'].get(k)!=b['settings'].get(k)}=={'Heuristics'},str(folder.relative_to(ROOT)))
        check('Initial root objective agrees',abs(a['root_samples'][0]['root_lp_objective']-b['root_samples'][0]['root_lp_objective'])<=1e-5,str(folder.relative_to(ROOT)))
        focused.append(dict(case=f'S/{seed}/{ratio}',model='C+' if strong else 'C',
            first_root_lp=a['root_samples'][0]['root_lp_objective'],baseline_last=a['root_lp_objective'],
            heuristic_last=b['root_lp_objective'],difference=b['root_lp_objective']-a['root_lp_objective'],
            baseline_samples=len(a['root_samples']),heuristic_samples=len(b['root_samples']),
            internal_bound_history_available=False,cause='not identified by retained evidence',
            baseline_source=str((folder/'baseline.json').relative_to(ROOT)),
            heuristic_source=str((folder/'heuristics.json').relative_to(ROOT))))
        for tag,raw in zip(['baseline','heuristics'],pair):
            check('Completed root and saved vector reconstruction',raw['root_complete'] and raw['root_lp_audit']['objective_reconstruction_error']<=1e-7,str((folder/f'{tag}.json').relative_to(ROOT)))
            for k,sample in enumerate(raw['root_samples']):
                callbacks.append(dict(case=f'S/{seed}/{ratio}',model='C+' if strong else 'C',setting=tag,
                    sample=k+1,seconds=sample['seconds'],root_lp=sample['root_lp_objective'],
                    global_bound=sample['bound'],node_status=sample['node_status'],explored_nodes=sample['explored_nodes']))
    write(ROOT/'results/root_lp_exceptions.csv',focused);write(ROOT/'results/root_lp_exception_callbacks.csv',callbacks)
    folder=ROOT/'supplement_interpretation/target_free';plan=json.loads((folder/'plan.json').read_text())
    summary=[]
    for fam,seed,ratio in plan['cases']:
        inst=family(fam,ratio,seed)
        source=ROOT/f'earlier_parts/Part2/results/{fam}_s{seed}_r{ratio}/evidence.json'
        refs=json.loads(source.read_text())
        for track in plan['tracks']:
            oracle=Lagrangian(inst,track)
            for boxed in plan['boxed']:
                tag=f'{fam}_s{seed}_r{ratio}_{track}_{"boxed" if boxed else "unboxed"}'
                p=folder/f'{tag}_target_free.json';q=folder/f'{tag}_known_target.json'
                a=json.loads(p.read_text());b=json.loads(q.read_text())
                ref=refs['tracks'][track]['benchmarks']['hull' if boxed else 'lp'];target=ref['objective']
                check('Target-free interface and stopping record',a['target_used'] is False and 'target' not in a and a['stopping'] in ['fixed update budget','zero supergradient'],str(p.relative_to(ROOT)))
                check('Certified reference is used only for control and assessment',ref['optimal'] and b['target_used'] and b['target']==target,str(source.relative_to(ROOT)))
                for r,path in [(a,p),(b,q)]:
                    trace=r['trace'];best=max(x['value'] for x in trace)
                    check('Trace maximum and saved maximizing multiplier agree',abs(r['best']-best)<=1e-7 and abs(oracle.evaluate(np.array(r['best_multipliers']),boxed=boxed).value-best)<=1e-7,str(path.relative_to(ROOT)))
                    check('Fixed update cap and zero start',r['updates']<=plan['updates_cap'] and len(trace)==r['updates']+1 and abs(trace[0]['value']-oracle.evaluate(np.zeros(len(inst['J'])),boxed=boxed).value)<=1e-7,str(path.relative_to(ROOT)))
                    check('Valid finite lower bounds and nondecreasing best values',all(math.isfinite(x['value']) and x['value']<=target+1e-4 for x in trace) and all(trace[k]['best']<=trace[k+1]['best']+1e-8 for k in range(len(trace)-1)),str(path.relative_to(ROOT)))
                summary.append(dict(case=f'{fam}/{seed}/{ratio}',track=track,boxed=boxed,reference=target,
                    target_free_best=a['best'],known_target_best=b['best'],
                    target_free_shortfall_pct=100*(target-a['best'])/abs(target),
                    known_target_shortfall_pct=100*(target-b['best'])/abs(target),
                    target_free_updates=a['updates'],known_target_updates=b['updates'],
                    target_free_seconds=a['seconds'],known_target_seconds=b['seconds'],
                    target_free_source=str(p.relative_to(ROOT)),known_target_source=str(q.relative_to(ROOT)),reference_source=str(source.relative_to(ROOT))))
    for name,h in plan['source_sha256'].items():check('Experiment source matches predeclared plan',hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name)
    frozen=json.loads((ROOT/'supplement_interpretation/original_native_sha256.json').read_text())
    for name,h in frozen.items():check('All supplied native evidence unchanged',(ROOT/name).is_file() and hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name)
    history=json.loads((ROOT/'supplement_interpretation/history_scan.json').read_text())
    check('History limitation agrees with inspected original archives',history['original_team_history_recovered'] is False and all(x['git_metadata_entries']==0 and not x['git_bundles'] for x in history['original_archives']),'supplement_interpretation/history_scan.json')
    write(ROOT/'results/target_free_summary.csv',summary);write(ROOT/'results/interpretation_checks.csv',checks)
    coverage=dict(root_exception_pairs=len(focused),target_free_runs=len(summary),known_target_controls=len(summary),
        updates_cap=plan['updates_cap'],checks=len(checks),checks_passed=sum(x['passed'] for x in checks),
        supplied_native_files_preserved=len(frozen),original_team_history_recovered=history['original_team_history_recovered'])
    (ROOT/'results/interpretation_coverage.json').write_text(json.dumps(coverage,indent=2)+'\n')
    assert coverage['checks']==coverage['checks_passed'],[x for x in checks if not x['passed']][:5]
    return dict(exceptions=focused,callbacks=callbacks,target_free=summary,coverage=coverage)


if __name__=='__main__':print(json.dumps(analyze()['coverage'],indent=2))
