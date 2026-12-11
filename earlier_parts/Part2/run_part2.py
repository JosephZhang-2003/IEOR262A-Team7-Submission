"""Run the Team 7 grid. Run in place with Python 3.12 and requirements.txt."""
import argparse
from itertools import product
import json
from pathlib import Path
import platform
import sys

import gurobipy as gp
import numpy as np
import pyomo.environ as pyo
import pyomo.version

from lagrangian import Lagrangian, ascend

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "Part1_Team7"))
from cfl_data import family
from cfl_part1 import BASE_SETTINGS, build_cfl, solution_checks

TOL = 1e-4
TRACKS = ("base", "modular")


def solve(model, out, tag, *, time_limit=None, **parameters):
    solver = pyo.SolverFactory("gurobi_direct")
    log = out / f"{tag}.log"
    log.unlink(missing_ok=True)
    options = {**BASE_SETTINGS, "OutputFlag": 1, "LogFile": str(log), **parameters}
    if time_limit is not None:
        options["TimeLimit"] = time_limit
    result = solver.solve(model, tee=False, options=options, load_solutions=False)
    gm = solver._solver_model
    optimal = gm.Status == gp.GRB.OPTIMAL
    has_solution = gm.SolCount > 0
    if has_solution:
        model.solutions.load_from(result)
    row = dict(optimal=optimal, status=str(result.solver.termination_condition),
               objective=float(gm.ObjVal) if has_solution else None,
               bound=float(gm.ObjBound) if gm.IsMIP and np.isfinite(gm.ObjBound)
               else (float(gm.ObjVal) if optimal else None),
               seconds=float(gm.Runtime), nodes=int(gm.NodeCount))
    if not gm.IsMIP:
        if not optimal:
            raise RuntimeError(f"{tag}: LP termination {row['status']}")
        row["duals"] = [float(model.dual[model.demand[j]]) for j in model.J]
    return row


def hull_lp(inst, out):
    """Solve the local modular hull with separate small and large shipments."""
    model = pyo.ConcreteModel(name="modular_hull")
    model.I = pyo.Set(initialize=inst["I"])
    model.J = pyo.Set(initialize=inst["J"])
    modules = ("small", "large")
    model.K = pyo.Set(initialize=modules, ordered=True)
    capacity = {"small": inst["q"], "large": inst["q2"]}
    fixed = {"small": inst["f"], "large": inst["f2"]}
    model.y = pyo.Var(model.I, model.K, domain=pyo.UnitInterval)
    model.x = pyo.Var(model.I, model.J, model.K, domain=pyo.NonNegativeReals)
    model.exclusive = pyo.Constraint(
        model.I, rule=lambda m, i: sum(m.y[i, k] for k in m.K) <= 1)
    model.capacity = pyo.Constraint(
        model.I, model.K, rule=lambda m, i, k:
        sum(m.x[i, j, k] for j in m.J) <= capacity[k][i] * m.y[i, k])
    model.link = pyo.Constraint(
        model.I, model.J, model.K, rule=lambda m, i, j, k:
        m.x[i, j, k] <= inst["d"][j] * m.y[i, k])
    model.demand = pyo.Constraint(
        model.J, rule=lambda m, j: sum(m.x[i, j, k] for i in m.I for k in m.K)
        == inst["d"][j])
    model.obj = pyo.Objective(
        expr=sum(fixed[k][i] * model.y[i, k] for i in model.I for k in model.K)
        + sum(inst["c"][i, j] * model.x[i, j, k]
              for i in model.I for j in model.J for k in model.K))
    model.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)
    model.write(str(out / "modular_hull.lp"), io_options={"symbolic_solver_labels": True})
    return solve(model, out, "modular_hull", Method=2, Crossover=0, BarConvTol=1e-11)


def benchmark(inst, track, out, time_limit):
    rows = {}
    for tag, strong, relax in (("lp", False, True), ("strong", True, True),
                               ("ip", True, False)):
        model = build_cfl(inst, track=track, strong=strong, relax=relax)
        export = out / f"{track}_{tag}.lp"
        model.write(str(export), io_options={"symbolic_solver_labels": True})
        row = solve(model, out, f"{track}_{tag}", time_limit=None if relax else time_limit)
        if row["objective"] is not None:
            row["feasibility"], *_ = solution_checks(
                model, inst, track=track, integer=not relax, strong=strong, tol=TOL)
        rows[tag] = row
    rows["hull"] = rows["strong"] if track == "base" else hull_lp(inst, out)
    return rows


def oracle_runs(inst, track, benchmarks, iterations, cover_iterations):
    oracle = Lagrangian(inst, track)
    zero = np.zeros(len(inst["J"]))
    rows = {}
    for tag, boxed, reference in (("boxed", True, "hull"), ("unboxed", False, "lp")):
        target = benchmarks[reference]["objective"] if benchmarks else None
        rows[f"{tag}_cold"] = ascend(oracle, zero, boxed=boxed, target=target,
                                     iterations=iterations)
        if benchmarks:
            rows[f"{tag}_warm"] = ascend(oracle, benchmarks["strong"]["duals"],
                                         boxed=boxed, target=target, iterations=iterations)
            price = np.array(benchmarks[reference]["duals"])
            rows[f"{tag}_certificate"] = oracle.evaluate(price, boxed=boxed).value
    cover_start = (benchmarks["hull"]["duals"] if benchmarks
                   else rows["boxed_cold"]["multipliers"])
    rows["cover"] = ascend(oracle, cover_start, boxed=True, cover=True,
                           iterations=cover_iterations)
    return rows


def checks(benchmarks, runs):
    checks = {"cover_at_boxed_start": runs["cover"]["initial"] + TOL >= (
        runs["boxed_certificate"] if benchmarks else runs["boxed_cold"]["best"])}
    if not benchmarks:
        return checks
    lp, strong, hull, ip = (benchmarks[k] for k in ("lp", "strong", "hull", "ip"))
    checks.update({
        "lp_order": lp["objective"] <= strong["objective"] + TOL <= hull["objective"] + 2*TOL,
        "full_hull_certificate": abs(runs["boxed_certificate"] - hull["objective"]) <= TOL,
        "original_lp_certificate": abs(runs["unboxed_certificate"] - lp["objective"]) <= TOL,
        "boxed_bounds": max(runs[k]["best"] for k in ("boxed_warm", "boxed_cold"))
        <= hull["objective"] + TOL,
        "unboxed_bounds": max(runs[k]["best"] for k in ("unboxed_warm", "unboxed_cold"))
        <= lp["objective"] + TOL,
        "lp_feasibility": all(r["feasibility"]["passed"] for r in (lp, strong)),
    })
    if ip["objective"] is not None:
        checks.update(ip_feasibility=ip["feasibility"]["passed"],
                      cover_below_incumbent=runs["cover"]["best"] <= ip["objective"] + TOL,
                      hull_below_incumbent=hull["objective"] <= ip["objective"] + TOL)
    return {name: bool(result) for name, result in checks.items()}


def run_case(fam, seed, ratio, args):
    case = f"{fam}_s{seed}_r{ratio}"
    out = args.out / case
    out.mkdir(parents=True, exist_ok=True)
    inst = family(fam, ratio=ratio, seed=seed)
    data = dict(family=fam, seed=seed, ratio=ratio, iterations=args.iterations,
                cover_iterations=args.cover_iterations, time_limit=args.time_limit,
                python=platform.python_version(), numpy=np.__version__,
                pyomo=pyomo.version.version, gurobi=gp.gurobi.version(), tracks={})
    for track in TRACKS:
        refs = None if args.oracle_only else benchmark(inst, track, out, args.time_limit)
        runs = oracle_runs(inst, track, refs, args.iterations, args.cover_iterations)
        verified = checks(refs, runs)
        data["tracks"][track] = dict(benchmarks=refs, runs=runs, checks=verified)
        print(case, track, "IP", refs["ip"]["status"] if refs else "not run",
              "boxed", round(runs["boxed_cold"]["best"], 2),
              "cover", round(runs["cover"]["best"], 2), "checks", all(verified.values()),
              flush=True)
    path = out / "evidence.json"
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")
    if not all(all(track["checks"].values()) for track in data["tracks"].values()):
        raise AssertionError(f"Consistency checks failed: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--families", nargs="+", choices=["S", "L"], default=["S", "L"])
    parser.add_argument("--seeds", nargs="+", type=int, default=[701, 702, 703])
    parser.add_argument("--ratios", nargs="+", type=int, default=[2, 4, 8])
    parser.add_argument("--time-limit", type=float, default=120)
    parser.add_argument("--iterations", type=int, default=2000)
    parser.add_argument("--cover-iterations", type=int, default=300)
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    parser.add_argument("--oracle-only", action="store_true",
                        help="Run zero-start/cover oracles without Gurobi benchmarks")
    args = parser.parse_args()
    args.out = args.out.resolve()
    for fam, seed, ratio in product(args.families, args.seeds, args.ratios):
        run_case(fam, seed, ratio, args)


if __name__ == "__main__":
    main()
