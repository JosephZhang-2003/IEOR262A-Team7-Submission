"""IEOR 262A Part 1: CFL, modular capacity, and valid strengthenings.

Run the report instance with:
    python cfl_part1.py --team 7 --ratio 4
All solves use the handout's Presolve=0, Cuts=0, Heuristics=0.
The instructor's cfl_data.py is used unchanged.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import time
from pathlib import Path

import gurobipy as gp
import pyomo.environ as pyo
import pyomo.version

from cfl_data import family


BASE_SETTINGS = {"Presolve": 0, "Cuts": 0, "Heuristics": 0,
                 "Threads": 1, "Seed": 0, "MIPGap": 0, "MIPGapAbs": 0}


def build_cfl(inst, *, track="base", strong=False, relax=False):
    """Create an independent Pyomo model; only opening variables are integral.

    The compact modular strengthening uses x[i,j] <= d[j]*(ys[i]+yl[i]).
    It preserves integer solutions but is not claimed to be the complete
    local convex hull of the three-state modular disjunction.
    """
    if track not in {"base", "modular"}:
        raise ValueError("track must be 'base' or 'modular'")
    M = pyo.ConcreteModel(name=f"{track}_{'strong' if strong else 'original'}")
    M.I = pyo.Set(initialize=inst["I"], ordered=True)
    M.J = pyo.Set(initialize=inst["J"], ordered=True)
    domain = pyo.UnitInterval if relax else pyo.Binary
    M.x = pyo.Var(M.I, M.J, domain=pyo.NonNegativeReals)
    if track == "base":
        M.y = pyo.Var(M.I, domain=domain)
        opened = lambda i: M.y[i]
        capacity = lambda i: inst["q"][i] * M.y[i]
        fixed = sum(inst["f"][i] * M.y[i] for i in M.I)
    else:
        M.ys = pyo.Var(M.I, domain=domain)
        M.yl = pyo.Var(M.I, domain=domain)
        M.exclusive = pyo.Constraint(M.I, rule=lambda m, i: m.ys[i]+m.yl[i] <= 1)
        opened = lambda i: M.ys[i] + M.yl[i]
        capacity = lambda i: inst["q"][i]*M.ys[i] + inst["q2"][i]*M.yl[i]
        fixed = sum(inst["f"][i]*M.ys[i] + inst["f2"][i]*M.yl[i] for i in M.I)
    M.obj = pyo.Objective(expr=fixed + sum(inst["c"][i,j]*M.x[i,j]
                                         for i in M.I for j in M.J))
    M.demand = pyo.Constraint(M.J, rule=lambda m, j:
                             sum(m.x[i,j] for i in m.I) == inst["d"][j])
    M.capacity = pyo.Constraint(M.I, rule=lambda m, i:
                               sum(m.x[i,j] for j in m.J) <= capacity(i))
    if strong:
        M.link = pyo.Constraint(M.I, M.J, rule=lambda m, i, j:
                               m.x[i,j] <= inst["d"][j]*opened(i))
    if relax:
        M.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)
    return M


def solution_checks(M, inst, *, track, integer, strong, tol=1e-5):
    """Check solution values independently of the Pyomo constraint expressions."""
    x = {(i,j): float(pyo.value(M.x[i,j])) for i in inst["I"] for j in inst["J"]}
    if track == "base":
        ys = {i: float(pyo.value(M.y[i])) for i in inst["I"]}
        yl = {i: 0.0 for i in inst["I"]}
    else:
        ys = {i: float(pyo.value(M.ys[i])) for i in inst["I"]}
        yl = {i: float(pyo.value(M.yl[i])) for i in inst["I"]}
    demand_error = max(abs(sum(x[i,j] for i in inst["I"]) - inst["d"][j])
                       for j in inst["J"])
    capacity_violation = max(0.0, max(sum(x[i,j] for j in inst["J"])
                                    - inst["q"][i]*ys[i] - inst["q2"][i]*yl[i]
                                    for i in inst["I"]))
    opening_bound_violation = max(0.0, max(max(-ys[i], -yl[i], ys[i]+yl[i]-1)
                                          for i in inst["I"]))
    nonnegative_violation = max(0.0, -min(x.values()))
    link_violation = max(0.0, max(x[i,j] - inst["d"][j]*(ys[i]+yl[i])
                                  for i in inst["I"] for j in inst["J"]))
    integrality_error = max(abs(v-round(v)) for v in list(ys.values())+list(yl.values()))
    fixed = sum(inst["f"][i]*ys[i]+inst["f2"][i]*yl[i] for i in inst["I"])
    shipping = sum(inst["c"][i,j]*x[i,j] for i in inst["I"] for j in inst["J"])
    recomputed = fixed+shipping
    objective_error = abs(recomputed-float(pyo.value(M.obj)))
    checks = dict(max_demand_error=demand_error, max_capacity_violation=capacity_violation,
                  max_opening_bound_violation=opening_bound_violation,
                  max_nonnegative_violation=nonnegative_violation,
                  max_link_violation=link_violation, max_integrality_error=integrality_error,
                  objective_recomputation_error=objective_error)
    checks["passed"] = bool(demand_error <= tol and capacity_violation <= tol
                             and opening_bound_violation <= tol and nonnegative_violation <= tol
                             and objective_error <= tol
                             and (not integer or integrality_error <= tol)
                             and (not strong or link_violation <= tol))
    return checks, x, ys, yl, fixed, shipping


def solve_one(inst, *, track, strong, relax, outdir, time_limit):
    M = build_cfl(inst, track=track, strong=strong, relax=relax)
    tag = f"{track}_{'strong' if strong else 'original'}_{'lp' if relax else 'ip'}"
    for folder in ["instances", "logs", "results"]:
        (outdir/folder).mkdir(parents=True, exist_ok=True)
    M.write(str(outdir/"instances"/f"{tag}.lp"),
            io_options={"symbolic_solver_labels": True})
    solver = pyo.SolverFactory("gurobi_direct")
    options = {**BASE_SETTINGS, "TimeLimit": time_limit, "OutputFlag": 1,
               "LogFile": str((outdir/"logs"/f"{tag}.log").resolve())}
    t0 = time.perf_counter()
    result = solver.solve(M, tee=False, options=options, load_solutions=False)
    wall = time.perf_counter()-t0
    gm = solver._solver_model  # Pinned Pyomo version; used only for Gurobi statistics.
    has_solution = gm.SolCount > 0
    row = dict(track=track, strong=strong, relaxation=relax, termination=str(result.solver.termination_condition),
               gurobi_status=int(gm.Status), optimal=bool(gm.Status == gp.GRB.OPTIMAL),
               objective=None, best_bound=None, mip_gap=None, nodes=float(gm.NodeCount),
               solver_seconds=float(gm.Runtime), wall_seconds=wall,
               simplex_iterations=float(gm.IterCount),
               variables=int(gm.NumVars), constraints=int(gm.NumConstrs),
               fixed_cost=None, shipping_cost=None, checks=None)
    if has_solution:
        M.solutions.load_from(result)
        row["objective"] = float(pyo.value(M.obj))
        row["best_bound"] = float(gm.ObjVal if relax else gm.ObjBound)
        row["mip_gap"] = float(0.0 if relax else gm.MIPGap)
        checks, x, ys, yl, fixed, shipping = solution_checks(
            M, inst, track=track, integer=not relax, strong=strong)
        row.update(checks=checks, fixed_cost=fixed, shipping_cost=shipping,
                   fractional_opening_variables=sum(1e-6 < v < 1-1e-6
                                                    for v in list(ys.values())+list(yl.values())),
                   small_open_sites=[i for i in inst["I"] if ys[i] > 0.5],
                   large_open_sites=[i for i in inst["I"] if yl[i] > 0.5])
        with (outdir/"results"/f"{tag}_openings.csv").open("w",newline="") as f:
            w=csv.writer(f); w.writerow(["site_zero_based","small_or_base","large","total_shipment"])
            for i in inst["I"]: w.writerow([i,ys[i],yl[i],sum(x[i,j] for j in inst["J"])])
        with (outdir/"results"/f"{tag}_shipments.csv").open("w",newline="") as f:
            w=csv.writer(f); w.writerow(["site_zero_based","customer_zero_based","quantity"])
            for (i,j),v in x.items():
                if abs(v)>1e-9: w.writerow([i,j,v])
        if relax:
            row["demand_duals"] = [float(M.dual[M.demand[j]]) for j in inst["J"]]
    (outdir/"results"/f"{tag}.json").write_text(json.dumps(row,indent=2),encoding="utf-8")
    if row["checks"] is not None and not row["checks"]["passed"]:
        raise AssertionError(f"Feasibility checks failed for {tag}: {row['checks']}")
    print(f"{tag:25} {row['termination']:12} obj={row['objective']} "
          f"nodes={row['nodes']:.0f} seconds={row['solver_seconds']:.3f}",flush=True)
    return row


def cross_checks(rows, tol=1e-4):
    checks={}
    lookup={(r["track"],r["strong"],r["relaxation"]):r for r in rows}
    for track in ["base","modular"]:
        a,b,c,d=[lookup[(track,s,l)] for s,l in [(False,True),(True,True),(False,False),(True,False)]]
        checks[f"{track}_all_optimal"] = all(r["optimal"] for r in [a,b,c,d])
        if all(r["objective"] is not None for r in [a,b,c,d]):
            checks[f"{track}_lp_strengthening"] = a["objective"] <= b["objective"]+tol
            checks[f"{track}_same_ip"] = (abs(c["objective"]-d["objective"]) <= tol
                                          if c["optimal"] and d["optimal"] else None)
            checks[f"{track}_lp_below_ip"] = all(
                lp["objective"] <= ip["objective"]+tol for lp in [a,b] for ip in [c,d])
            checks[f"{track}_integer_solution_feasibility"] = c["checks"]["passed"] and d["checks"]["passed"]
    for strong in [False,True]:
        base=lookup[("base",strong,False)]; mod=lookup[("modular",strong,False)]
        checks[f"modular_contains_base_{strong}"] = (mod["objective"] <= base["objective"]+tol
            if base["optimal"] and mod["optimal"] else None)
    return checks


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--team",type=int,default=7)
    parser.add_argument("--seed",type=int,default=None,help="Default: 100*team+1")
    parser.add_argument("--family",choices=["S","L"],default="S")
    parser.add_argument("--ratio",type=float,choices=[2,4,8],default=4)
    parser.add_argument("--time-limit",type=float,default=120)
    parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    seed=100*args.team+1 if args.seed is None else args.seed
    inst=family(args.family,ratio=args.ratio,seed=seed)
    outdir=args.out.resolve(); (outdir/"results").mkdir(parents=True,exist_ok=True)
    # Predictions are written before starting any optimization run.
    predictions={"lp_strengthening":"Adding the links cannot decrease the LP bound and may improve it strictly.",
                 "integer_values":"Original and strengthened integer optimum values are identical within each track.",
                 "modular_capacity":"The modular IP optimum cannot exceed the base IP optimum, because small-only solutions remain feasible.",
                 "runtime":"A stronger LP may reduce nodes, but neither node counts nor times are guaranteed to improve."}
    (outdir/"results"/"predictions.json").write_text(json.dumps(predictions,indent=2),encoding="utf-8")
    metadata=dict(team=args.team,seed=seed,family=args.family,ratio_parameter=args.ratio,
                  total_demand=sum(inst["d"]),total_small_capacity=sum(inst["q"]),
                  actual_small_capacity_ratio=sum(inst["q"])/sum(inst["d"]),
                  sites=len(inst["I"]),customers=len(inst["J"]),
                  python=platform.python_version(),pyomo=pyomo.version.version,
                  gurobi=".".join(map(str,gp.gurobi.version())),platform=platform.platform(),
                  solver_settings={**BASE_SETTINGS,"TimeLimit":args.time_limit},
                  instructor_generator_sha256=__import__('hashlib').sha256(
                      Path(__file__).with_name('cfl_data.py').read_bytes()).hexdigest())
    (outdir/"results"/"metadata.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    instance={k:v for k,v in inst.items() if k!="c"}
    instance["shipping_cost_matrix"]=[[inst["c"][i,j] for j in inst["J"]] for i in inst["I"]]
    (outdir/"results"/"instance.json").write_text(json.dumps(instance,indent=2),encoding="utf-8")
    rows=[]
    for track in ["base","modular"]:
        for strong in [False,True]:
            for relax in [True,False]:
                rows.append(solve_one(inst,track=track,strong=strong,relax=relax,
                                      outdir=outdir,time_limit=args.time_limit))
    checks=cross_checks(rows)
    data=dict(metadata=metadata,predictions=predictions,runs=rows,consistency_checks=checks)
    (outdir/"results"/"part1_results.json").write_text(json.dumps(data,indent=2),encoding="utf-8")
    fields=["track","strong","relaxation","termination","optimal","objective","best_bound",
            "mip_gap","nodes","simplex_iterations","solver_seconds","wall_seconds","variables","constraints",
            "fixed_cost","shipping_cost","fractional_opening_variables"]
    with (outdir/"results"/"part1_summary.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");writer.writeheader();writer.writerows(rows)
    print("Consistency checks:",json.dumps(checks,sort_keys=True),flush=True)
    if any(v is False for v in checks.values()):
        raise AssertionError("A consistency check failed; inspect part1_results.json")
    if not all(r["optimal"] for r in rows):
        raise RuntimeError("At least one run did not prove optimality. Results are saved; do not label incumbents as optima.")


if __name__ == "__main__":
    main()
