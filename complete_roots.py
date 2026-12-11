"""Supplement censored roots without changing any primary ten-second trial.

An auxiliary solve terminates as soon as callbacks show that root processing
has ended. It is used only for end-of-root bounds, never for the primary
time/node comparison. Auxiliary incumbents are saved and audited as usual.
"""
import argparse
import concurrent.futures
import itertools
import json
from pathlib import Path
import subprocess
import sys

from run_part3 import ROOT, family, solve, save

TAGS=['baseline','heuristics','all_cuts','implied_cuts']


def complete(raw):
    return bool(raw.get('optimal') or raw.get('root_complete') or raw.get('nodes',0)>1
                or any(e['nodes']>=1 for e in raw.get('trace',[]) if e['event']=='mip'))


def worker(args):
    case=f'{args.family}_s{args.seed}_r{args.ratio}'
    inst=family(args.family,args.ratio,args.seed)
    out=ROOT/'root_diagnostics'/case/f"{args.track}_{'strong' if args.strong else 'original'}"
    row=solve(inst,args.track,args.strong,out,variant=args.variant,
              limit=args.time_limit,stop_after_root=True)
    print(case,args.track,args.strong,args.variant,row['status'],round(row['seconds'],3),flush=True)
    return 0 if complete(row) and row['root_bound'] is not None else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--worker',action='store_true')
    p.add_argument('--family',choices=['S','L'],default='L')
    p.add_argument('--seed',type=int)
    p.add_argument('--ratio',type=int)
    p.add_argument('--track',choices=['base','modular'])
    p.add_argument('--strong',action='store_true')
    p.add_argument('--variant',choices=TAGS)
    p.add_argument('--time-limit',type=float,default=120)
    p.add_argument('--workers',type=int,choices=[1,2],default=2)
    args=p.parse_args()
    if args.worker:return worker(args)
    jobs=[]
    for seed,ratio,track,strong,tag in itertools.product([701,702,703],[2,4,8],['base','modular'],[False,True],TAGS):
        case=f'{args.family}_s{seed}_r{ratio}'
        form=f"{track}_{'strong' if strong else 'original'}"
        src=ROOT/'results'/case/form/f'{tag}.json'
        if not src.exists():raise FileNotFoundError(src)
        raw=json.loads(src.read_text())
        if complete(raw) and raw.get('root_bound') is not None:continue
        aux=ROOT/'root_diagnostics'/case/form/f'{tag}.json'
        if aux.exists():
            old=json.loads(aux.read_text())
            if complete(old) and old.get('root_bound') is not None:continue
        jobs.append((case,form,seed,ratio,track,strong,tag))
    if not jobs:
        print('Matching completed root measurements retained without rewriting outcomes.')
        return 0
    logs=ROOT/'root_diagnostics/controller_logs';logs.mkdir(parents=True,exist_ok=True)
    def run(job):
        case,form,seed,ratio,track,strong,tag=job
        code=2
        for budget in [args.time_limit,max(300,args.time_limit)]:
            cmd=[sys.executable,str(Path(__file__).resolve()),'--worker','--family',args.family,
                 '--seed',str(seed),'--ratio',str(ratio),'--track',track,'--variant',tag,
                 '--time-limit',str(budget)]
            if strong:cmd+=['--strong']
            with (logs/f'{case}_{form}_{tag}_{budget:g}.log').open('w') as log:
                code=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
            if code==0:break
        print(case,form,tag,'exit',code,flush=True)
        return dict(case=case,form=form,variant=tag,exit_code=code)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:outcomes=list(pool.map(run,jobs))
    save(ROOT/'root_diagnostics/outcomes.json',outcomes)
    return 0 if all(r['exit_code']==0 for r in outcomes) else 1


if __name__=='__main__':raise SystemExit(main())
