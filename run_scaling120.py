"""A separate, predeclared 20-trial scaling confirmation at 120 seconds."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import time

from run_part3 import ROOT,BASE,data_hash,generate,license_probe,save,solve
from run_supplement import hardware

DEST=ROOT/'supplement_scaling120'
SIZES=[20,40,60,80,100]
MODELS=[('base',False),('base',True),('modular',False),('modular',True)]


def plan():
    DEST.mkdir(exist_ok=True)
    if not (DEST/'plan.json').exists():
        evidence={}
        for folder in ['results','root_diagnostics','supplement']:
            for p in sorted((ROOT/folder).rglob('*')):
                if (p.is_file() and p.suffix in {'.json','.log','.lp'}
                        and (folder!='results' or len(p.relative_to(ROOT/folder).parts)>1)):
                    evidence[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
        evidence['predictions.json']=hashlib.sha256((ROOT/'predictions.json').read_bytes()).hexdigest()
        save(DEST/'plan.json',dict(recorded_utc=datetime.now(timezone.utc).isoformat(),
            sites=SIZES,customers_per_site=5,seed=701,ratio=4,models=MODELS,
            variant='baseline',settings=BASE,time_limit=120,expected_trials=20,
            max_solver_processes=2,solver_threads=1,
            user_scope='Only the 20 scaling confirmations; the existing 108 long L trials are retained without extending the L cohort.',
            prediction='A longer uniform budget may reveal more proof/search work; nodes and time need not grow monotonically with size. No complexity rate is fitted.',
            existing_evidence_sha256=evidence))
    if not (DEST/'environment.json').exists():save(DEST/'environment.json',hardware())


def worker(m,track,strong):
    inst=generate(m,5*m,4,701);case=f'scale_m{m}_n{5*m}_s701_r4'
    out=DEST/'results'/case/f"{track}_{'strong' if strong else 'original'}"
    p=out/'baseline.json'
    if p.exists():
        old=json.loads(p.read_text())
        if (old.get('experiment')=='scaling120' and old['status'] in ['optimal','time_limit']
                and old['data_sha256']==data_hash(inst) and old['settings']['TimeLimit']==120
                and all(old['settings'][k]==v for k,v in BASE.items())):return 0
    begin=time.perf_counter()
    row=solve(inst,track,strong,out,variant='baseline',limit=120)
    row.update(experiment='scaling120',case=case,sites=m,customers=5*m,
               full_call_wall_seconds=time.perf_counter()-begin)
    save(p,row)
    print(case,track,strong,row['status'],round(row['seconds'],3),flush=True)
    return 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',action='store_true');parser.add_argument('--sites',type=int,choices=SIZES)
    parser.add_argument('--track',choices=['base','modular']);parser.add_argument('--strong',action='store_true')
    args=parser.parse_args()
    if args.worker:return worker(args.sites,args.track,args.strong)
    plan()
    paths=[DEST/'results'/f'scale_m{m}_n{5*m}_s701_r4'/f"{t}_{'strong' if h else 'original'}"/'baseline.json'
           for m,(t,h) in itertools.product(SIZES,MODELS)]
    def retained(p):
        if not p.exists():return False
        r=json.loads(p.read_text())
        return (r.get('experiment')=='scaling120' and r['status'] in ['optimal','time_limit']
                and r['settings']['TimeLimit']==120 and all(r['settings'][k]==v for k,v in BASE.items()))
    if all(retained(p) for p in paths):
        print('Matching completed scaling confirmation retained without rewriting logs or metadata.')
        return 0
    probe=license_probe()
    save(DEST/'authorization.json',dict(large_models_authorized=probe['large_models_authorized'],error_code=probe.get('error_code')))
    if not probe['large_models_authorized']:
        save(DEST/'status.json',dict(stage='blocked_license',executed=False));return 2
    save(DEST/'status.json',dict(stage='running'))
    logs=DEST/'controller_logs';logs.mkdir(exist_ok=True)
    def run(job):
        m,(track,strong)=job
        cmd=[sys.executable,str(Path(__file__).resolve()),'--worker','--sites',str(m),'--track',track]
        if strong:cmd.append('--strong')
        with (logs/f'm{m}_{track}_{strong}.log').open('w') as handle:
            rc=subprocess.run(cmd,cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT).returncode
        return dict(sites=m,track=track,strong=strong,exit_code=rc)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(run,itertools.product(SIZES,MODELS)))
    save(DEST/'outcomes.json',outcomes)
    passed=all(r['exit_code']==0 for r in outcomes)
    save(DEST/'status.json',dict(stage='complete' if passed else 'failed'))
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
