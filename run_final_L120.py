"""Complete the last three assigned L cases: 108 separate 120-second runs."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import subprocess
import sys

import run_supplement
from run_part3 import ROOT, BASE, VARIANTS, data_hash, family, license_probe, save

DEST = ROOT/'supplement_L120_final'
CASES = [(701,8),(702,2),(703,4)]
RETAINED_CASES = [(701,2),(702,4),(703,8),(701,4),(702,8),(703,2)]
TRACKS = ['base','modular']


@lru_cache(maxsize=None)
def instance_hash(seed,ratio):
    return data_hash(family('L',ratio,seed))


def paths():
    return [(DEST/'long120/results'/f'L_s{s}_r{r}'/
             f"{t}_{'strong' if h else 'original'}"/f'{v}.json',s,r,t,h,v)
            for (s,r),t,h,v in itertools.product(CASES,TRACKS,[False,True],VARIANTS)]


def retained(cell):
    p,seed,ratio,track,strong,variant=cell
    if not p.exists():return False
    try:
        r=json.loads(p.read_text())
        return (r.get('experiment')=='long120' and r.get('status') in ['optimal','time_limit']
                and r.get('variant')==variant and r.get('track')==track and r.get('strong')==strong
                and r.get('data_sha256')==instance_hash(seed,ratio)
                and r['settings']['TimeLimit']==120
                and all(r['settings'][k]==v for k,v in (BASE|VARIANTS[variant]).items()))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return False  # archive a truncated/unfinalized attempt before resuming it


def plan():
    DEST.mkdir(exist_ok=True)
    p=DEST/'plan.json'
    if not p.exists():
        evidence={}
        for folder in ['results','root_diagnostics','supplement','supplement_scaling120','supplement_L120_extension']:
            for f in sorted((ROOT/folder).rglob('*')):
                if (f.is_file() and f.suffix in {'.json','.log','.lp'}
                        and (folder!='results' or len(f.relative_to(ROOT/folder).parts)>1)):
                    evidence[str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
        evidence['predictions.json']=hashlib.sha256((ROOT/'predictions.json').read_bytes()).hexdigest()
        save(p,dict(recorded_utc=datetime.now(timezone.utc).isoformat(),family='L',
            cases=[dict(seed=s,ratio=r) for s,r in CASES],
            retained_cases=[dict(seed=s,ratio=r) for s,r in RETAINED_CASES],
            tracks=TRACKS,strengths=[False,True],variants=VARIANTS,settings=BASE,
            time_limit=120,expected_new_mips=108,expected_retained_mips=216,
            expected_complete_mips=324,max_solver_processes=2,solver_threads=1,
            reason='After the previous six-case report, the user requested the remaining three assigned L cases. All cases, models and nine settings are fixed before this batch; the completed nine-case grid removes selection among the assigned L cases, without implying population-wide representativeness.',
            prediction='The same longer budget may improve feasibility, primal/dual quality and proof counts on matched cases. No setting is guaranteed to win, and limits remain valid observations.',
            representative_curve_case=dict(seed=701,ratio=8),
            start_accounting='One independent start per new case/track, shared across the two formulations. Standalone MIP-start costs charge its full original measured construction; explicitly amortized costs charge one half. Matching completed runs are retained.',
            existing_evidence_sha256=evidence))
    old=json.loads(p.read_text())
    assert old['cases']==[dict(seed=s,ratio=r) for s,r in CASES]
    assert old['expected_new_mips']==108 and old['time_limit']==120
    if not (DEST/'environment.json').exists():save(DEST/'environment.json',run_supplement.hardware())


def worker(seed,ratio,track):
    assert (seed,ratio) in CASES and track in TRACKS
    run_supplement.DEST=DEST
    return run_supplement.worker('L',seed,ratio,track)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',action='store_true')
    parser.add_argument('--seed',type=int,choices=[701,702,703])
    parser.add_argument('--ratio',type=int,choices=[2,4,8])
    parser.add_argument('--track',choices=TRACKS)
    args=parser.parse_args()
    if args.worker:return worker(args.seed,args.ratio,args.track)
    plan();cells=paths()
    if all(retained(c) for c in cells):
        print('All 108 final-batch records retained without a new solver session or metadata rewrite.',flush=True)
        return 0
    current=json.loads(json.dumps(run_supplement.hardware()))
    original=json.loads((DEST/'environment.json').read_text())
    fields=['cpu_model','logical_cpus','affinity_cpus','memory_gib','platform','python','numpy','pyomo','gurobi','solver_threads','long_concurrency']
    if any(current[k]!=original[k] for k in fields):
        raise RuntimeError('Hardware/software/concurrency changed: keep replication in a separate labeled batch.')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
    history=DEST/'controller_history'/stamp;history.mkdir(parents=True,exist_ok=True)
    save(history/'environment.json',current)
    for name in ['status.json','outcomes.json','authorization.json']:
        p=DEST/name
        if p.exists():shutil.copyfile(p,history/name)
    # A killed optimizer may leave a log without a finalized JSON record.
    # Preserve such files before the unchanged native solver routine resumes.
    for cell in cells:
        if retained(cell):continue
        p,*_=cell
        old=[f for f in [p,p.with_suffix('.log'),p.with_suffix('.lp'),p.with_name(p.stem+'_solution.json')] if f.exists()]
        if not old:continue
        archive=p.parent/'interrupted_runs'/stamp;archive.mkdir(parents=True,exist_ok=True)
        moved=[]
        for f in old:
            target=archive/f.name;shutil.move(str(f),str(target));moved.append(str(target.relative_to(ROOT)))
        save(archive/'interruption_record.json',dict(recorded_utc=current['recorded_utc'],variant=p.stem,
             archived_files=moved,reason='Unfinalized or nonmatching attempt retained before resume; no termination status is inferred.'))
    probe=license_probe()
    save(DEST/'authorization.json',dict(large_models_authorized=probe['large_models_authorized'],error_code=probe.get('error_code')))
    if not probe['large_models_authorized']:
        save(DEST/'status.json',dict(stage='blocked_license',executed=False));return 2
    save(DEST/'status.json',dict(stage='running',expected_mips=108))
    logs=DEST/'controller_logs';logs.mkdir(exist_ok=True)

    def run(job):
        (seed,ratio),track=job
        selected=[c for c in cells if c[1:4]==(seed,ratio,track)]
        if all(retained(c) for c in selected):return dict(seed=seed,ratio=ratio,track=track,exit_code=0,retained=True)
        log=logs/f'L_s{seed}_r{ratio}_{track}.log'
        if log.exists():
            archive=logs/'previous_runs'/stamp;archive.mkdir(parents=True,exist_ok=True)
            shutil.move(str(log),str(archive/log.name))
        cmd=[sys.executable,str(Path(__file__).resolve()),'--worker','--seed',str(seed),'--ratio',str(ratio),'--track',track]
        with log.open('w') as f:rc=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT).returncode
        print('finished',seed,ratio,track,rc,flush=True)
        return dict(seed=seed,ratio=ratio,track=track,exit_code=rc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(run,itertools.product(CASES,TRACKS)))
    save(DEST/'outcomes.json',outcomes)
    complete=all(r['exit_code']==0 for r in outcomes) and all(retained(c) for c in cells)
    save(DEST/'status.json',dict(stage='complete' if complete else 'failed',expected_mips=108,completed_mips=sum(retained(c) for c in cells)))
    return 0 if complete else 1


if __name__=='__main__':raise SystemExit(main())
