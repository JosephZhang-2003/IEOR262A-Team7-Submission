"""Run separate post-cut root-LP diagnostics for a fixed, selectable grid.

This never replaces archived experiment records. An interrupted grid can be
resumed; previously written diagnostics are retained, including time limits.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def jobs(families):
    return list(itertools.product(families, (701, 702, 703), (2, 4, 8),
                                  ("base", "modular"), (False, True),
                                  ("all_cuts", "implied_cuts")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--families", choices=["S", "L"], nargs="+", default=["S", "L"])
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--workers", type=int, choices=[1,2], default=2)
    args = parser.parse_args()
    if args.time_limit <= 0:
        parser.error("--time-limit must be positive")
    chosen = jobs(list(dict.fromkeys(args.families)))
    plan = {"cases": len(chosen), "families": list(dict.fromkeys(args.families)),
            "time_limit_per_case_seconds": args.time_limit,
            "nominal_solver_hours_if_all_hit_limit": len(chosen) * args.time_limit / 3600,
            "maximum_solver_processes":args.workers,"solver_threads":1,
            "variants":["all_cuts","implied_cuts"],"presolve":0,"heuristics":0,
            "termination":"first witness of completed root; no archived runtime is replaced"}
    print(json.dumps(plan, indent=2), flush=True)
    if args.dry_run:
        return 0
    for dependency in ("gurobipy", "pyomo"):
        if importlib.util.find_spec(dependency) is None:
            raise SystemExit(f"Missing {dependency}; install the pinned requirements first.")
    target = args.output_dir.resolve()
    protected = [ROOT / name for name in ("results", "root_diagnostics", "supplement",
                 "supplement_scaling120", "supplement_L120_extension", "supplement_L120_final",
                 "earlier_parts", "reference")]
    if any(target == p.resolve() or p.resolve() in target.parents for p in protected):
        raise SystemExit("Choose an output directory separate from archived evidence.")
    if target.exists() and any(target.iterdir()) and not args.resume:
        raise SystemExit("Output directory is not empty; choose a fresh one or pass --resume.")
    plan_file = target / "grid_plan.json"
    if args.resume:
        if not plan_file.is_file() or json.loads(plan_file.read_text()) != plan:
            raise SystemExit("Resume requires the same saved family and time-limit plan.")
    target.mkdir(parents=True, exist_ok=True)
    if not args.resume:
        plan_file.write_text(json.dumps(plan, indent=2) + "\n")
        from run_supplement import hardware
        (target/'environment.json').write_text(json.dumps(hardware(),indent=2)+'\n')
        (target/'source_sha256.json').write_text(json.dumps({n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()
            for n in ['run_part3.py','root_lp_measure.py','collect_root_lp.py','collect_root_lp_grid.py',
                      'vendor/cfl_data.py','vendor/cfl_part1.py']},indent=2)+'\n')
    results = []
    logs=target/'controller_logs';logs.mkdir(exist_ok=True)
    def execute(job):
        family, seed, ratio, track, strong, variant=job
        case = f"{family}_s{seed}_r{ratio}"
        form = f"{track}_{'strong' if strong else 'original'}"
        result_file = target / case / form / f"{variant}.json"
        if result_file.exists() and not args.resume:
            raise SystemExit(f"Refusing to overwrite {result_file}")
        if not result_file.exists():
            command = [sys.executable, str(ROOT / "collect_root_lp.py"),
                       "--family", family, "--seed", str(seed), "--ratio", str(ratio),
                       "--track", track, "--variant", variant, "--time-limit", str(args.time_limit),
                       "--output-dir", str(target)]
            if strong:
                command.append("--strong")
            log=logs/f'{case}_{form}_{variant}.log'
            if log.exists():
                history=logs/'previous_runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
                history.mkdir(parents=True,exist_ok=True);log.rename(history/log.name)
            with log.open('w') as output:
                outcome = subprocess.run(command, cwd=ROOT, check=False,stdout=output,stderr=subprocess.STDOUT)
            if not result_file.exists():
                raise SystemExit(f"Diagnostic failed before saving {case}/{form}/{variant}; exit {outcome.returncode}.")
        saved = json.loads(result_file.read_text())
        if (saved.get("settings", {}).get("TimeLimit") != args.time_limit
                or saved.get("track") != track or saved.get("strong") != strong):
            raise SystemExit(f"Saved diagnostic does not match the current plan: {result_file}")
        return {"case": case, "form": form, "variant": variant,
                        "status": saved["status"], "root_lp_objective": saved.get("root_lp_objective"),
                        "proxy_bound": saved.get("root_bound"),
                        "root_lp_audit":saved.get('root_lp_audit'),
                        "source": str(result_file.relative_to(target))}
    from run_part3 import save
    save(target/'status.json',dict(stage='running',planned=len(chosen)))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(execute,job) for job in chosen]
        from concurrent.futures import as_completed
        for future in as_completed(futures):
            results.append(future.result())
            summary = {"plan": plan, "finished": len(results),
                       "root_lp_values": sum(x["root_lp_objective"] is not None for x in results),
                       "results": sorted(results,key=lambda r:r['source'])}
            save(target/'grid_summary.json',summary)
            print(f"Finished {len(results)}/{len(chosen)}; measured {summary['root_lp_values']}", flush=True)
    save(target/'status.json',dict(stage='complete' if all(r['root_lp_objective'] is not None for r in results)
         else 'measurements_missing',finished=len(results),measured=sum(r['root_lp_objective'] is not None for r in results)))
    return 0 if all(r["root_lp_objective"] is not None for r in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
