"""Collect a separate, fixed Part 3(b) root-LP grid without replacing trials."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
VARIANTS=('baseline','heuristics')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'root_lp_baseline_heuristics/runs')
    parser.add_argument('--time-limit',type=float,default=300.)
    parser.add_argument('--workers',type=int,choices=[1,2],default=2)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--single',action='store_true')
    parser.add_argument('--family',choices=['S','L'])
    parser.add_argument('--seed',type=int)
    parser.add_argument('--ratio',type=int)
    parser.add_argument('--track',choices=['base','modular'])
    parser.add_argument('--strong',action='store_true')
    parser.add_argument('--variant',choices=VARIANTS)
    args=parser.parse_args();target=args.output_dir.resolve()
    from run_part3 import family, solve, save, BASE
    if target!=ROOT/'root_lp_baseline_heuristics/runs':
        protected=[ROOT/x for x in ['results','root_diagnostics','supplement','supplement_scaling120',
          'supplement_L120_extension','supplement_L120_final','earlier_parts','reference','root_lp_measurements']]
        if any(target==p or p in target.parents for p in protected):raise SystemExit('Choose a separate diagnostic directory.')
    if args.time_limit<=0:raise SystemExit('The diagnostic cap must be positive.')
    if args.single:
        if any(x is None for x in [args.family,args.seed,args.ratio,args.track,args.variant]):parser.error('Incomplete single case.')
        case=f'{args.family}_s{args.seed}_r{args.ratio}';form=f"{args.track}_{'strong' if args.strong else 'original'}"
        out=target/case/form
        if (out/f'{args.variant}.json').exists():raise SystemExit('Refusing to overwrite an existing diagnostic.')
        row=solve(family(args.family,args.ratio,args.seed),args.track,args.strong,out,
                  variant=args.variant,limit=args.time_limit,stop_after_root=True,capture_root_lp=True)
        print(case,form,args.variant,row['status'],row.get('root_lp_objective'),flush=True)
        return 0 if row.get('root_lp_objective') is not None else 2
    jobs=list(itertools.product(['S','L'],[701,702,703],[2,4,8],['base','modular'],[False,True],VARIANTS))
    plan=dict(cases=len(jobs),families=['S','L'],seeds=[701,702,703],ratios=[2,4,8],
      tracks=['base','modular'],linked=[False,True],variants=list(VARIANTS),
      common_settings=BASE,time_limit_per_case_seconds=args.time_limit,
      maximum_solver_processes=args.workers,solver_threads=1,
      measurement='last optimal root relaxation vector after root completion',
      termination='first root-passage witness or optimal termination; no strategy runtime is replaced')
    if target.exists() and any(target.iterdir()) and not args.resume:raise SystemExit('Use a fresh directory or --resume.')
    target.mkdir(parents=True,exist_ok=True)
    if args.resume:
        if json.loads((target/'grid_plan.json').read_text())!=plan:raise SystemExit('Resume plan differs.')
    else:
        save(target/'grid_plan.json',plan)
        from run_supplement import hardware
        save(target/'environment.json',hardware())
        save(target/'source_sha256.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in
             ['collect_b_root_lp.py','run_part3.py','root_lp_measure.py','vendor/cfl_data.py','vendor/cfl_part1.py']})
    logs=target/'controller_logs';logs.mkdir(exist_ok=True)
    def execute(job):
        fam,seed,ratio,track,strong,tag=job;case=f'{fam}_s{seed}_r{ratio}';form=f"{track}_{'strong' if strong else 'original'}"
        result=target/case/form/f'{tag}.json'
        if not result.exists():
            command=[sys.executable,str(ROOT/'collect_b_root_lp.py'),'--single','--output-dir',str(target),
                     '--time-limit',str(args.time_limit),'--family',fam,'--seed',str(seed),'--ratio',str(ratio),
                     '--track',track,'--variant',tag]
            if strong:command.append('--strong')
            log=logs/f'{case}_{form}_{tag}.log'
            if log.exists():
                archive=logs/'previous_runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
                archive.mkdir(parents=True);log.rename(archive/log.name)
            with log.open('w') as handle:outcome=subprocess.run(command,cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT)
            if not result.exists():raise RuntimeError(f'{case}/{form}/{tag}: no result, exit {outcome.returncode}')
        row=json.loads(result.read_text())
        assert row['settings']['TimeLimit']==args.time_limit and row['variant']==tag
        return dict(case=case,form=form,variant=tag,status=row['status'],root_complete=row['root_complete'],
                    root_lp_objective=row.get('root_lp_objective'),source=str(result.relative_to(target)))
    results=[];save(target/'status.json',dict(stage='running',planned=len(jobs)))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for future in as_completed([pool.submit(execute,j) for j in jobs]):
            results.append(future.result())
            summary=dict(planned=len(jobs),finished=len(results),
              measured=sum(r['root_lp_objective'] is not None for r in results),results=sorted(results,key=lambda r:r['source']))
            save(target/'grid_summary.json',summary)
            print(f"Finished {summary['finished']}/{len(jobs)}; measured {summary['measured']}",flush=True)
    n=sum(r['root_lp_objective'] is not None for r in results)
    save(target/'status.json',dict(stage='complete' if n==len(jobs) else 'measurements_missing',finished=len(results),measured=n))
    return 0 if n==len(jobs) else 2


if __name__=='__main__':raise SystemExit(main())
