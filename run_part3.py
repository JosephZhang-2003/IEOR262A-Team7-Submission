"""Team 7 / Track C: auditable Pyomo--Gurobi Part 3 experiments.

No result is simulated. Size-blocked runs remain explicitly unexecuted.
The Pyomo persistent interface builds the Gurobi model; optimize() is called
on that model to record native callbacks before loading values into Pyomo.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import platform
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import gurobipy as gp
import numpy as np
import pyomo.environ as pyo
import pyomo.version

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
from cfl_data import family, generate
from cfl_part1 import build_cfl, solution_checks
from root_lp_measure import node_relaxation_objective, completed_root_value, linear_objective

BASE = dict(Presolve=0, Cuts=0, Heuristics=0, Threads=1, Seed=0,
            MIPGap=0, MIPGapAbs=0)
VARIANTS = {
    "baseline": {}, "heuristics": {"Heuristics": .05},
    "most_fractional": {"VarBranch": 2}, "strong_branching": {"VarBranch": 3},
    "mip_start": {}, "focus_feasible": {"MIPFocus": 1},
    "focus_bound": {"MIPFocus": 3}, "all_cuts": {"Cuts": 2},
    "implied_cuts": {"ImpliedCuts": 2},
}
PREDICTIONS = {
    "a": "Opening links increase LP bounds and preserve integer optima. Original gaps should tend to grow with capacity ratio; no seedwise monotonicity is asserted.",
    "b": "Heuristics should find a first incumbent earlier and often reduce nodes by bound pruning; total time is not guaranteed to fall.",
    "c": "Most-fractional branching may explore more nodes than automatic branching. Strong branching should often reduce nodes but pays extra LP work. The independent primal start should give an immediate incumbent and often reduce nodes.",
    "d": "MIPFocus=1 should tend toward earlier feasible solutions, whereas MIPFocus=3 should tend toward faster bound progress; neither is literally a depth-first/best-first switch.",
    "e": "Aggressive cuts should improve root bounds and often reduce nodes, but separation and larger LPs may increase time. Implied bounds may recover opening links, without guaranteeing equality to the strengthened LP. Cover/flow-cover cuts may be relevant to capacity rows.",
    "f": "Work should usually grow with size but need not be monotone on these random instances. B&B should examine far fewer nodes than enumeration's 2^m patterns. Limits censor observations.",
}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp=path.with_name(path.name+f'.{os.getpid()}.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def finite(v):
    v = float(v)
    return v if math.isfinite(v) and abs(v) < 1e90 else None


def data_hash(inst):
    payload = [inst[k] for k in ("I", "J", "f", "q", "d", "q2", "f2")]
    payload.append([[inst["c"][i, j] for j in inst["J"]] for i in inst["I"]])
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def license_probe():
    """Test ordinary size authorization, without reading any license secret."""
    try:
        env = gp.Env(empty=True)
        env.setParam("OutputFlag", 0); env.start()
        model = gp.Model(env=env)
        model.addVars(2101, lb=0)
        model.optimize()
        model.dispose(); env.dispose()
        return {"large_models_authorized": True, "probe": "2101-variable zero-cost LP"}
    except gp.GurobiError as e:
        return {"large_models_authorized": False, "error_code": e.errno,
                "message": str(e), "probe": "2101-variable zero-cost LP"}


def cut_classes(log):
    text = log.read_text(errors="replace") if log.exists() else ""
    block = re.search(r"Cutting planes:\s*\n((?:[ \t]+[^\n]+\n)+)", text)
    if not block:
        return {}
    return {m.group(1).strip(): int(m.group(2)) for m in
            re.finditer(r"^\s+(.+?):\s+(\d+)\s*$", block.group(1), re.M)}


def redact_log(path):
    """Never retain WLS access IDs or secret values in distributable logs."""
    if path.exists():
        text=path.read_text(errors='replace')
        text=re.sub(r'(?im)^.*(?:WLSAccessID|WLSSecret).*$','[WLS credential parameter omitted]',text)
        path.write_text(text)


def solve(inst, track, strong, out, variant="baseline", relax=False,
          start=None, limit=120, save_solution=True, stop_after_root=False,
          capture_root_lp=False):
    out.mkdir(parents=True, exist_ok=True)
    label = "lp" if relax else variant
    logfile = out / f"{label}.log"
    if (out/f'{label}.json').exists():
        previous=out/'previous_runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
        previous.mkdir(parents=True,exist_ok=True)
        for name in [f'{label}.json',f'{label}.log',f'{label}.lp',f'{label}_solution.json']:
            old=out/name
            if old.exists():shutil.move(str(old),str(previous/name))
    logfile.unlink(missing_ok=True)
    t0 = time.perf_counter()
    model = build_cfl(inst, track=track, strong=strong, relax=relax)
    if start is not None:
        for i in inst["I"]:
            if track == "base": model.y[i].set_value(start["small"][i])
            else:
                model.ys[i].set_value(start["small"][i])
                model.yl[i].set_value(start["large"][i])
        for i in inst["I"]:
            for j in inst["J"]:
                model.x[i, j].set_value(start["shipments"][i][j])
    if relax or variant == "baseline":
        model.write(str(out / f"{label}.lp"), io_options={"symbolic_solver_labels": True})
    solver = pyo.SolverFactory("gurobi_persistent", manage_env=True, options={"OutputFlag":0})
    solver.set_instance(model)
    gm = solver._solver_model
    settings = {**BASE, **({} if relax else VARIANTS[variant]), "TimeLimit": limit}
    gm.setParam("OutputFlag", 1); gm.setParam("LogToConsole", 0)
    gm.setParam("LogFile", str(logfile.resolve()))
    for name, value in settings.items(): gm.setParam(name, value)
    if start is not None:
        for variable, gv in solver._pyomo_var_to_solver_var_map.items():
            if variable.value is not None: gv.Start = float(variable.value)
    trace, roots, first, first_wall, first_objective, first_phase = [], [], [], [], [], []
    previous = [None]
    root_finished = []
    root_witness = []
    root_lp_snapshot = []
    parameter_names=list(BASE)+['TimeLimit','MIPFocus','VarBranch','NoRelTreeHeur',
                                'NoRelHeurTime','NoRelHeurWork','Method','NodeMethod']
    effective_parameters={name:gm.getParamInfo(name)[2] for name in parameter_names}
    if capture_root_lp:
        effective_parameters['ImpliedCuts'] = gm.getParamInfo('ImpliedCuts')[2]
    # Root relaxation vectors are deliberately optional: collecting one at each
    # cut pass has overhead and must not silently change the original protocol.
    if capture_root_lp:
        if relax:
            raise ValueError("Root-LP collection requires a MIP model")
        gm.update()
        root_variables = gm.getVars()
        root_coefficients = gm.getAttr("Obj", root_variables)
        root_constant = float(gm.ObjCon)

    def callback(g, where):
        if where not in (gp.GRB.Callback.MIP, gp.GRB.Callback.MIPSOL,
                         gp.GRB.Callback.MIPNODE): return
        seconds = float(g.cbGet(gp.GRB.Callback.RUNTIME))
        if where == gp.GRB.Callback.MIPNODE:
            if g.cbGet(gp.GRB.Callback.MIPNODE_NODCNT) >= 1:
                if not root_witness:
                    root_witness.append(dict(event='MIPNODE',seconds=seconds,
                        nodes=float(g.cbGet(gp.GRB.Callback.MIPNODE_NODCNT))))
                if stop_after_root and roots:
                    root_finished.append(True);g.terminate()
                return
            if (g.cbGet(gp.GRB.Callback.MIPNODE_NODCNT) == 0
                    and g.cbGet(gp.GRB.Callback.MIPNODE_STATUS) == gp.GRB.OPTIMAL):
                bound = finite(g.cbGet(gp.GRB.Callback.MIPNODE_OBJBND))
                if bound is not None:
                    sample = {"seconds": seconds, "bound": bound,
                              "node_status":int(gp.GRB.OPTIMAL),"explored_nodes":0.}
                    if capture_root_lp:
                        try:
                            values = list(g.cbGetNodeRel(root_variables))
                            sample["root_lp_objective"] = linear_objective(
                                root_coefficients, values, root_constant)
                            root_lp_snapshot[:] = [values]
                        except (gp.GurobiError, ValueError, OverflowError):
                            sample["root_lp_objective"] = None
                            root_lp_snapshot.clear()
                    roots.append(sample)
            return
        if where == gp.GRB.Callback.MIPSOL:
            nodes = float(g.cbGet(gp.GRB.Callback.MIPSOL_NODCNT))
            incumbent = finite(g.cbGet(gp.GRB.Callback.MIPSOL_OBJ))
            bound = finite(g.cbGet(gp.GRB.Callback.MIPSOL_OBJBND))
            if not first:
                first.append(seconds)
                first_wall.append(time.perf_counter()-t0)
                first_objective.append(incumbent)
                first_phase.append(int(g.cbGet(gp.GRB.Callback.MIPSOL_PHASE)))
            event = "solution"
        else:
            nodes = float(g.cbGet(gp.GRB.Callback.MIP_NODCNT))
            incumbent = finite(g.cbGet(gp.GRB.Callback.MIP_OBJBST))
            bound = finite(g.cbGet(gp.GRB.Callback.MIP_OBJBND))
            event = "mip"
            if nodes>=1 and not root_witness:
                root_witness.append(dict(event='MIP',seconds=seconds,nodes=nodes))
        key = (nodes, incumbent, bound)
        if key != previous[0]:
            trace.append(dict(seconds=seconds, nodes=nodes, incumbent=incumbent,
                              bound=bound, event=event))
            previous[0] = key
        if stop_after_root and event == "mip" and nodes >= 1 and roots:
            root_finished.append(True);g.terminate()

    setup_seconds=time.perf_counter()-t0
    gm.optimize(None if relax else callback)
    has_solution = gm.SolCount > 0
    row = dict(status="optimal" if gm.Status == gp.GRB.OPTIMAL else
               "root_completed" if stop_after_root and root_finished else
               "time_limit" if gm.Status == gp.GRB.TIME_LIMIT else f"gurobi_{gm.Status}",
               optimal=gm.Status == gp.GRB.OPTIMAL, objective=finite(gm.ObjVal) if has_solution else None,
               bound=finite(gm.ObjBound) if not relax else (finite(gm.ObjVal) if has_solution else None),
               seconds=float(gm.Runtime), wall_seconds=time.perf_counter()-t0,
               nodes=float(gm.NodeCount), iterations=float(gm.IterCount),
               first_incumbent_seconds=first[0] if first else None,
               first_incumbent_wall_seconds=first_wall[0] if first_wall else None,
               first_incumbent_objective=first_objective[0] if first_objective else None,
               first_incumbent_phase=first_phase[0] if first_phase else None,
               setup_seconds=setup_seconds,
               root_bound=roots[-1]["bound"] if roots else None,
               root_bound_source="last optimal root MIPNODE callback" if roots else None,
               root_samples=roots, trace=trace, settings=settings,
               effective_parameters=effective_parameters,
               root_end_witness=root_witness[0] if root_witness else None,
               num_vars=gm.NumVars, num_constraints=gm.NumConstrs,
               variant=label, track=track, strong=strong, data_sha256=data_hash(inst),
               mip_start_cost=start["cost"] if start else None,
               start_construction_seconds=start.get("construction_seconds") if start else 0.,
               root_only_diagnostic=stop_after_root,
               root_complete=bool(root_finished or gm.Status == gp.GRB.OPTIMAL
                    or gm.NodeCount>1 or any(e['nodes']>=1 for e in trace if e['event']=='mip')),
               execution_environment=dict(python=platform.python_version(),
                    pyomo=pyomo.version.version,gurobi=gp.gurobi.version(),platform=platform.platform()))
    if capture_root_lp:
        row["root_lp_objective"] = completed_root_value(roots, row["root_complete"])
        row["root_lp_measurement"] = (
            "last optimal root MIPNODE relaxation objective" if row["root_lp_objective"] is not None
            else "unavailable: root incomplete or relaxation callback missing")
        row['root_lp_completion_source'] = ('root passage witness' if root_witness else
            'optimal solver termination' if row['optimal'] else 'not completed')
        row['root_lp_sample_count'] = len(roots)
        if row['root_lp_objective'] is not None and root_lp_snapshot:
            values=np.asarray(root_lp_snapshot[-1],dtype=float)
            index=lambda variable: solver._pyomo_var_to_solver_var_map[variable].index
            shipments=np.array([[values[index(model.x[i,j])] for j in inst['J']] for i in inst['I']])
            small=np.array([values[index(model.y[i] if track=='base' else model.ys[i])] for i in inst['I']])
            large=np.zeros(len(inst['I'])) if track=='base' else np.array([values[index(model.yl[i])] for i in inst['I']])
            demand=np.asarray(inst['d'],dtype=float)
            capacities=np.asarray(inst['q'])*small+np.asarray(inst['q2'])*large
            costs=np.array([[inst['c'][i,j] for j in inst['J']] for i in inst['I']])
            audited=float(np.dot(inst['f'],small)+np.dot(inst['f2'],large)+np.sum(costs*shipments))
            checks=dict(demand_error=float(np.max(np.abs(shipments.sum(axis=0)-demand))),
                capacity_violation=float(max(0.,np.max(shipments.sum(axis=1)-capacities))),
                domain_violation=float(max(0.,-shipments.min(),-small.min(),-large.min(),
                    small.max()-1,large.max()-1,(small+large).max()-1)),
                link_violation=float(max(0.,np.max(shipments-demand[None,:]*(small+large)[:,None]))) if strong else 0.,
                objective_reconstruction_error=abs(audited-row['root_lp_objective']))
            row['root_lp_audit']=checks
            row['root_lp_numpy_objective']=audited
            vector_file=out/f'{label}_root_lp_vector.npz'
            np.savez_compressed(vector_file,values=values,objective_coefficients=np.asarray(root_coefficients),
                objective_constant=np.asarray(root_constant),small=small,large=large,shipments=shipments,
                variable_names=np.asarray([v.VarName for v in root_variables]))
            row['root_lp_vector_file']=vector_file.name
            row['root_lp_vector_sha256']=hashlib.sha256(vector_file.read_bytes()).hexdigest()
    if not relax and row["root_bound"] is None and gm.NodeCount <= 1 and row["optimal"]:
        row["root_bound"] = row["bound"]
        row["root_bound_source"] = "optimality established at root"
    if has_solution:
        solver.load_vars()
        checks, x, small, large, fixed, shipping = solution_checks(
            model, inst, track=track, integer=not relax, strong=strong, tol=1e-5)
        row.update(checks=checks, fixed_cost=fixed, shipping_cost=shipping)
        if save_solution:
            save(out / f"{label}_solution.json", {
                "small": [small[i] for i in inst["I"]],
                "large": [large[i] for i in inst["I"]],
                "nonzero_shipments": [[i,j,v] for (i,j),v in x.items() if abs(v)>1e-9]})
    redact_log(logfile)
    row["cut_classes"] = cut_classes(logfile)
    save(out / f"{label}.json", row)
    solver.close()
    return row


def primal_heuristic(inst, track, out):
    """Capacity-cost ranking + continuous transportation repair, no MIP solve.

    Test all-small and, for Track C, all-large mode rankings. Each candidate
    opens sites until aggregate capacity covers demand. Reoptimize shipments
    with fixed openings. Delete unused modules and downgrade feasible large
    modules. This never consumes a benchmark integer solution.
    """
    t0 = time.perf_counter(); candidates = []
    D = sum(inst["d"])
    for mode in (["small"] if track == "base" else ["small", "large"]):
        capacity = inst["q"] if mode == "small" else inst["q2"]
        costs = inst["f"] if mode == "small" else inst["f2"]
        avg_c = [sum(inst["d"][j]*inst["c"][i,j] for j in inst["J"])/D for i in inst["I"]]
        order = sorted(inst["I"], key=lambda i: (costs[i]/capacity[i]+avg_c[i],i))
        selected=[]; total=0
        for i in order:
            selected.append(i);total+=capacity[i]
            if total >= D:break
        model = build_cfl(inst, track=track, strong=False, relax=True)
        for i in inst["I"]:
            a = int(i in selected and mode == "small")
            b = int(i in selected and mode == "large")
            if track == "base": model.y[i].fix(a)
            else: model.ys[i].fix(a);model.yl[i].fix(b)
        folder=out/mode; folder.mkdir(parents=True,exist_ok=True)
        solver=pyo.SolverFactory("gurobi_direct",manage_env=True,options={"OutputFlag":0})
        result=solver.solve(model,options={**BASE,"OutputFlag":0,
                                          "LogFile":str((folder/'repair.log').resolve())})
        pyo.assert_optimal_termination(result)
        X=[[max(0.,float(pyo.value(model.x[i,j]))) for j in inst["J"]] for i in inst["I"]]
        small=[int(i in selected and mode=="small") for i in inst["I"]]
        large=[int(i in selected and mode=="large") for i in inst["I"]]
        for i in inst["I"]:
            load=sum(X[i])
            if load <= 1e-7: small[i]=large[i]=0
            elif large[i] and load <= inst["q"][i]+1e-7: small[i]=1;large[i]=0
        cost=sum(inst["f"][i]*small[i]+inst["f2"][i]*large[i]
                 +sum(inst["c"][i,j]*X[i][j] for j in inst["J"]) for i in inst["I"])
        candidate=dict(small=small,large=large,shipments=X,cost=cost,ranking=mode)
        validate_start(inst,candidate,track)
        candidates.append(candidate)
        solver.close()
        redact_log(folder/'repair.log')
    best=min(candidates,key=lambda c:c["cost"])
    best["construction_seconds"]=time.perf_counter()-t0
    best["candidate_costs"]=[c["cost"] for c in candidates]
    save(out/'start.json',best)
    return best


def validate_start(inst, start, track):
    X=np.array(start['shipments']);s=np.array(start['small']);l=np.array(start['large'])
    assert np.max(np.abs(X.sum(axis=0)-inst['d'])) < 1e-5
    assert np.max(X.sum(axis=1)-np.array(inst['q'])*s-np.array(inst['q2'])*l) < 1e-5
    assert np.min(X) >= -1e-7 and np.max(s+l) <= 1
    assert np.max(np.abs(s-np.round(s)))<1e-7 and np.max(np.abs(l-np.round(l)))<1e-7
    assert track != 'base' or np.max(l)==0
    assert np.max(X-np.outer(s+l,inst['d'])) < 1e-5


def run_case(inst, case, args, authorized, scaling=False):
    large=len(inst['I'])*len(inst['J'])+2*len(inst['I'])>2000
    start_cache={}
    for track,strong in itertools.product(args.tracks,(False,True)):
        out=args.out/case/f"{track}_{'strong' if strong else 'original'}"
        out.mkdir(parents=True,exist_ok=True)
        if large and not authorized:
            save(out/'execution_status.json',dict(status='not_run_license',case=case,
                track=track,strong=strong,data_sha256=data_hash(inst),
                requested_runs=['baseline'] if scaling else ['lp',*VARIANTS],reason='Unrestricted Gurobi license required.'))
            print(case,track,strong,'NOT RUN: size-limited Gurobi license',flush=True)
            continue
        save(out/'execution_status.json',dict(status='running',case=case,track=track,strong=strong))
        start=None
        if not scaling:
            start_path=args.out/case/f"heuristic_{track}"/'start.json'
            if track in start_cache:start=start_cache[track]
            elif args.resume and start_path.exists():start=json.loads(start_path.read_text())
            else:start=primal_heuristic(inst,track,start_path.parent)
            start_cache[track]=start
            validate_start(inst,start,track)
        for tag in (['baseline'] if scaling else ['lp',*VARIANTS]):
            target=out/f'{tag}.json'
            if args.resume and target.exists():
                old=json.loads(target.read_text())
                if old.get('optimal') and old.get('data_sha256')==data_hash(inst):continue
                if (getattr(args,'resume_completed',False) and old.get('status')=='time_limit'
                        and old.get('data_sha256')==data_hash(inst)
                        and old.get('settings',{}).get('TimeLimit',0)>=args.time_limit):continue
            row=solve(inst,track,strong,out,variant='baseline' if tag=='lp' else tag,
                      relax=tag=='lp',start=start if tag=='mip_start' else None,
                      limit=max(120,args.time_limit) if tag=='lp' else args.time_limit)
            print(case,track,'+' if strong else '-',tag,row['status'],
                  row['objective'],row['nodes'],round(row['seconds'],3),flush=True)
        tags=['baseline'] if scaling else ['lp',*VARIANTS]
        save(out/'execution_status.json',dict(status='executed',case=case,track=track,strong=strong,
            runs={tag:json.loads((out/f'{tag}.json').read_text())['status'] for tag in tags}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--families',nargs='+',choices=['S','L'],default=['S','L'])
    parser.add_argument('--seeds',nargs='+',type=int,default=[701,702,703])
    parser.add_argument('--ratios',nargs='+',type=int,default=[2,4,8])
    parser.add_argument('--tracks',nargs='+',choices=['base','modular'],default=['base','modular'])
    parser.add_argument('--time-limit',type=float,default=10)
    parser.add_argument('--scaling',action='store_true')
    parser.add_argument('--scaling-only',action='store_true')
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--resume-completed',action='store_true',help='Also preserve executed time-limit trials at equal or larger budgets.')
    parser.add_argument('--out',type=Path,default=ROOT/'results')
    args=parser.parse_args();args.out=args.out.resolve();args.out.mkdir(parents=True,exist_ok=True)
    prediction_path=ROOT/'predictions.json'
    if not prediction_path.exists():save(prediction_path,dict(recorded_utc=datetime.now(timezone.utc).isoformat(),predictions=PREDICTIONS))
    probe=license_probe()
    metadata=dict(recorded_utc=datetime.now(timezone.utc).isoformat(),python=platform.python_version(),
                  platform=platform.platform(),numpy=np.__version__,pyomo=pyomo.version.version,
                  gurobi=gp.gurobi.version(),base_settings=BASE,time_limit=args.time_limit,
                  license=probe,generator_sha256=hashlib.sha256((ROOT/'vendor/cfl_data.py').read_bytes()).hexdigest())
    if not (ROOT/'environment.json').exists():save(ROOT/'environment.json',metadata)
    save(args.out/'invocations'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f.json'),metadata)
    if not args.scaling_only:
        for fam,seed,ratio in itertools.product(args.families,args.seeds,args.ratios):
            run_case(family(fam,ratio,seed),f'{fam}_s{seed}_r{ratio}',args,probe['large_models_authorized'])
    if args.scaling:
        # One predeclared seed/ratio, four formulations; do not silently shrink sizes.
        for m in [20,40,60,80,100]:
            run_case(generate(m,5*m,4,701),f'scale_m{m}_n{5*m}_s701_r4',args,probe['large_models_authorized'],scaling=True)


if __name__=='__main__':main()
