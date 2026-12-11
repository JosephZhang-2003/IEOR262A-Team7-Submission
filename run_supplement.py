"""Predeclared S timing repeats and an independent, matched 120-second L grid."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import gurobipy as gp
import numpy as np
import pyomo.version
from run_part3 import ROOT, BASE, VARIANTS, data_hash, family, license_probe, primal_heuristic, save, solve, validate_start

CASES=[(701,2),(702,4),(703,8)]
DEST=ROOT/'supplement'


def hardware():
    model=platform.processor()
    try:
        model=next(x.split(':',1)[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name'))
    except (OSError,StopIteration):pass
    try:
        memory=next(int(x.split()[1])/1024**2 for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemTotal:'))
    except (OSError,StopIteration):memory=None
    try:quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip()
    except OSError:quota=None
    return dict(recorded_utc=datetime.now(timezone.utc).isoformat(),cpu_model=model,
                logical_cpus=os.cpu_count(),affinity_cpus=len(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,
                memory_gib=memory,cgroup_cpu_max=quota,platform=platform.platform(),python=platform.python_version(),
                numpy=np.__version__,pyomo=pyomo.version.version,gurobi=gp.gurobi.version(),
                solver_threads=1,repeat_concurrency=1,long_concurrency=2)


def plan():
    DEST.mkdir(exist_ok=True)
    target=DEST/'plan.json'
    if not target.exists():
        original={}
        for folder in ['results','root_diagnostics']:
            for p in sorted((ROOT/folder).glob('*/*/*.json')):
                original[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
        save(target,dict(recorded_utc=datetime.now(timezone.utc).isoformat(),
             cases=[dict(seed=s,ratio=r) for s,r in CASES],
             tracks=['base','modular'],strengths=[False,True],variants=VARIANTS,
             long_family='L',long_time_limit=120,long_expected_mips=108,
             repeat_family='S',repeat_time_limit=10,repetitions=5,repeat_expected_mips=540,
             repeat_order_seed=262703,
             reason='One case per assigned seed and ratio, fixed before supplemental solves; both tracks and formulations retained.',
             expectations='Longer budgets should expose more search and feasibility progress; rankings need not persist. Serial repeats quantify timing dispersion.',
             start_accounting='One fresh start per case/track/repetition or long batch; reused across two formulations. Standalone end-to-end charges its full construction once per MIP-start trial; an explicitly labeled amortized alternative charges one half.',
             original_evidence_sha256=original))
    if not (DEST/'environment.json').exists():save(DEST/'environment.json',hardware())


def worker(fam,seed,ratio,track,rep=None):
    prefix=DEST/'long120' if fam=='L' else DEST/'repeats'/f'rep{rep:02d}'
    outroot=prefix/'results';case=f'{fam}_s{seed}_r{ratio}';inst=family(fam,ratio,seed)
    limit=120 if fam=='L' else 10
    startpath=outroot/case/f'heuristic_{track}'/'start.json'
    if startpath.exists():start=json.loads(startpath.read_text())
    else:start=primal_heuristic(inst,track,startpath.parent)
    validate_start(inst,start,track)
    order=list(VARIANTS)
    if fam=='S':order=list(np.random.default_rng(262703+rep).permutation(order))
    for strong in [False,True]:
        out=outroot/case/f"{track}_{'strong' if strong else 'original'}"
        for tag in order:
            p=out/f'{tag}.json'
            if p.exists():
                old=json.loads(p.read_text())
                if (old['status'] in ['optimal','time_limit'] and old['data_sha256']==data_hash(inst)
                    and old.get('experiment')==('long120' if fam=='L' else 'serial_repeats')
                    and old['settings']['TimeLimit']==limit
                    and all(old['settings'][k]==v for k,v in (BASE|VARIANTS[tag]).items())):continue
            begin=time.perf_counter()
            row=solve(inst,track,strong,out,variant=tag,start=start if tag=='mip_start' else None,limit=limit)
            call_wall=time.perf_counter()-begin
            cost=start['construction_seconds'] if tag=='mip_start' else 0.
            row.update(experiment='long120' if fam=='L' else 'serial_repeats',
                       repetition=rep,case=case,tag_order=order,
                       start_construction_seconds=cost,
                       start_reused_across_formulations=tag=='mip_start',
                       start_construction_amortized_seconds=cost/2,
                       total_native_plus_start_seconds=cost+row['seconds'],
                       total_wall_plus_start_seconds=cost+row['wall_seconds'],
                       full_call_wall_plus_start_seconds=cost+call_wall,
                       first_native_plus_start_seconds=cost+row['first_incumbent_seconds'] if row['first_incumbent_seconds'] is not None else None,
                       first_wall_plus_start_seconds=cost+row['first_incumbent_wall_seconds'] if row['first_incumbent_wall_seconds'] is not None else None)
            save(p,row)
            print(case,track,strong,tag,row['status'],round(row['seconds'],3),flush=True)
    return 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--worker',action='store_true');p.add_argument('--family',choices=['S','L'])
    p.add_argument('--seed',type=int);p.add_argument('--ratio',type=int);p.add_argument('--track',choices=['base','modular'])
    p.add_argument('--rep',type=int);p.add_argument('--long-only',action='store_true');p.add_argument('--repeats-only',action='store_true')
    args=p.parse_args()
    if args.worker:return worker(args.family,args.seed,args.ratio,args.track,args.rep)
    plan()
    if (DEST/'status.json').exists() and json.loads((DEST/'status.json').read_text()).get('stage')=='complete':
        expected=[]
        if not args.long_only:
            expected.extend((DEST/'repeats'/f'rep{rep:02d}'/'results'/f'S_s{s}_r{q}'/
                f"{t}_{'strong' if h else 'original'}"/f'{v}.json','serial_repeats',10,v)
                for rep,(s,q),t,h,v in itertools.product(range(1,6),CASES,['base','modular'],[False,True],VARIANTS))
        if not args.repeats_only:
            expected.extend((DEST/'long120/results'/f'L_s{s}_r{q}'/
                f"{t}_{'strong' if h else 'original'}"/f'{v}.json','long120',120,v)
                for (s,q),t,h,v in itertools.product(CASES,['base','modular'],[False,True],VARIANTS))
        def retained(x):
            p,series,limit,tag=x
            if not p.exists():return False
            r=json.loads(p.read_text())
            return (r.get('experiment')==series and r['status'] in ['optimal','time_limit']
                    and r['settings']['TimeLimit']==limit and r['variant']==tag
                    and all(r['settings'][k]==v for k,v in (BASE|VARIANTS[tag]).items()))
        if expected and all(retained(x) for x in expected):
            print('Matching completed supplemental grid retained without rewriting logs or metadata.')
            return 0
    probe=license_probe()
    save(DEST/'authorization.json',dict(large_models_authorized=probe['large_models_authorized'],
         error_code=probe.get('error_code')))
    if not probe['large_models_authorized']:
        save(DEST/'status.json',dict(stage='blocked_license',executed=False));return 2
    if not args.long_only:
        save(DEST/'status.json',dict(stage='serial_repeats_running'))
        for rep,(seed,ratio),track in itertools.product(range(1,6),CASES,['base','modular']):
            worker('S',seed,ratio,track,rep)
    if not args.repeats_only:
        save(DEST/'status.json',dict(stage='long120_running'))
        logs=DEST/'controller_logs';logs.mkdir(exist_ok=True)
        def run(job):
            (seed,ratio),track=job
            cmd=[sys.executable,str(Path(__file__).resolve()),'--worker','--family','L',
                 '--seed',str(seed),'--ratio',str(ratio),'--track',track]
            with (logs/f'L_s{seed}_r{ratio}_{track}.log').open('w') as f:
                status=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT).returncode
            print('finished',seed,ratio,track,status,flush=True)
            return dict(seed=seed,ratio=ratio,track=track,exit_code=status)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(run,itertools.product(CASES,['base','modular'])))
        save(DEST/'outcomes.json',outcomes)
        if any(r['exit_code'] for r in outcomes):
            save(DEST/'status.json',dict(stage='failed',outcomes=outcomes));return 1
    save(DEST/'status.json',dict(stage='complete'));return 0


if __name__=='__main__':raise SystemExit(main())
