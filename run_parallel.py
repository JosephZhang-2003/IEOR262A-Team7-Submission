"""Run the remaining grid with at most two concurrent licensed processes.

The time limit is common to all L trials and to all scaling trials.
Credentials are inherited through Gurobi's normal local license mechanism.
"""
import argparse
import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--time-limit',type=float,default=10)
    parser.add_argument('--workers',type=int,choices=[1,2],default=2)
    parser.add_argument('--log-dir',type=Path,default=ROOT/'batch_logs')
    args=parser.parse_args();args.log_dir.mkdir(parents=True,exist_ok=True)
    jobs=[]
    for scaling in [False,True]:
        for track in ['base','modular']:
            tag=('scaling_' if scaling else 'L_')+track
            command=[sys.executable,str(ROOT/'run_part3.py'),'--families','L','--tracks',track,
                     '--time-limit',str(args.time_limit),'--resume','--resume-completed']
            if scaling:command+=['--scaling','--scaling-only']
            jobs.append((tag,command))
    def run(job):
        tag,command=job
        with (args.log_dir/f'{tag}.log').open('w') as f:
            result=subprocess.run(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
        print(tag,'finished',result.returncode,flush=True)
        return tag,result.returncode
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        outcomes=list(pool.map(run,jobs))
    (args.log_dir/'outcomes.json').write_text(json.dumps(dict(outcomes),indent=2))
    return 0 if all(status==0 for _,status in outcomes) else 1


if __name__=='__main__':raise SystemExit(main())
