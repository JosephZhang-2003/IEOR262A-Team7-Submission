"""Separate fixed-budget Part 2 ascent, with and without an exact target."""
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import platform
import sys
import time

import numpy as np

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'earlier_parts/Part2'))
sys.path.insert(0,str(ROOT/'earlier_parts/Part1'))
from lagrangian import Lagrangian
from cfl_data import family


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')


def _iterate(oracle,boxed,updates,step,stop_target=None):
    start=time.perf_counter();lam=np.zeros(len(oracle.demand));best=-np.inf;trace=[];best_lam=None
    reason='fixed update budget'
    for k in range(updates+1):
        q=oracle.evaluate(lam,boxed=boxed);norm=float(np.linalg.norm(q.gradient))
        if q.value>best:best=q.value;best_lam=lam.copy();best_at=k
        trace.append(dict(iteration=k,value=q.value,best=best,gradient_norm=norm))
        if norm==0:reason='zero supergradient';break
        if stop_target is not None and stop_target-best<=1e-6:reason='known target attained';break
        if k==updates:break
        alpha=step(k,q.value,norm)
        lam+=alpha*q.gradient
    return dict(initial=trace[0]['value'],best=best,best_at=best_at,
        evaluations=len(trace),updates=len(trace)-1,best_multipliers=best_lam.tolist(),
        stopping=reason,seconds=time.perf_counter()-start,trace=trace)


def target_free(oracle,boxed,updates):
    """Neither a reference objective nor a reference-based stopping test is accepted."""
    n=len(oracle.demand)
    return _iterate(oracle,boxed,updates,
        lambda k,value,norm:0.8*np.sqrt(n)/((1+k/20)**0.8*norm))


def known_target_control(oracle,boxed,updates,target):
    return _iterate(oracle,boxed,updates,
        lambda k,value,norm:1.6*(target-value)/(norm*norm),stop_target=target)


def main():
    out=ROOT/'supplement_interpretation/target_free'
    if out.exists():raise SystemExit('Refusing to overwrite target-free experiment records.')
    out.mkdir(parents=True)
    cases=[('S',701,4),('S',703,8)];budget=2000
    plan=dict(cases=cases,tracks=['base','modular'],boxed=[False,True],updates_cap=budget,
      start='all multipliers zero; multipliers unrestricted',
      target_free_step='0.8*sqrt(n)/((1+k/20)**0.8*norm(g))',
      control_step='1.6*(T-w)/norm(g)**2',
      stopping_target_free='budget or zero supergradient only',
      stopping_control='budget, zero supergradient or target attained within 1e-6',
      reference_use='No-target runs are completed before reading reference values. References are used for the separately labelled control and post-run assessment.',
      concurrency=1,recorded_utc=datetime.now(timezone.utc).isoformat(),
      python=platform.python_version(),numpy=np.__version__,
      source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in
        ['run_target_free.py','earlier_parts/Part2/lagrangian.py','earlier_parts/Part1/cfl_data.py']})
    save(out/'plan.json',plan)
    # The target-free optimizer receives only problem data, the oracle and the budget.
    for fam,seed,ratio in cases:
        inst=family(fam,ratio,seed)
        for track,boxed in itertools.product(['base','modular'],[False,True]):
            result=target_free(Lagrangian(inst,track),boxed,budget)
            result.update(family=fam,seed=seed,ratio=ratio,track=track,boxed=boxed,target_used=False)
            tag=f'{fam}_s{seed}_r{ratio}_{track}_{"boxed" if boxed else "unboxed"}'
            save(out/f'{tag}_target_free.json',result)
            print(tag,'target-free',result['best'],flush=True)
    # Exact references are loaded only after all target-free traces have been saved.
    for fam,seed,ratio in cases:
        evidence=ROOT/f'earlier_parts/Part2/results/{fam}_s{seed}_r{ratio}/evidence.json'
        refs=json.loads(evidence.read_text());inst=family(fam,ratio,seed)
        for track,boxed in itertools.product(['base','modular'],[False,True]):
            reference=refs['tracks'][track]['benchmarks']['hull' if boxed else 'lp']
            assert reference['optimal']
            result=known_target_control(Lagrangian(inst,track),boxed,budget,reference['objective'])
            result.update(family=fam,seed=seed,ratio=ratio,track=track,boxed=boxed,target_used=True,
                target=reference['objective'],reference_source=str(evidence.relative_to(ROOT)))
            tag=f'{fam}_s{seed}_r{ratio}_{track}_{"boxed" if boxed else "unboxed"}'
            save(out/f'{tag}_known_target.json',result)
            print(tag,'known-target control',result['best'],flush=True)
    save(out/'status.json',dict(stage='complete',target_free_runs=8,known_target_controls=8))


if __name__=='__main__':main()
