"""Check saved experiment files and render data-dependent report text.

No optimization is rerun here. Original prediction records are preserved.
"""
from __future__ import annotations
import csv
import hashlib
import json
import math
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parent
TOL=1e-5
RUN_KEYS={(t,s,lp) for t in ("base","modular") for s in (False,True) for lp in (False,True)}


def tag(row):
    return f"{row['track']}_{'strong' if row['strong'] else 'original'}_{'lp' if row['relaxation'] else 'ip'}"


def get_run(data,t,s,lp):
    return next(r for r in data["runs"] if (r["track"],r["strong"],r["relaxation"])==(t,s,lp))


def validate_summary(data):
    keys=[(r["track"],r["strong"],r["relaxation"]) for r in data["runs"]]
    if len(keys)!=8 or set(keys)!=RUN_KEYS:
        raise RuntimeError("Exactly eight distinct model/relaxation runs are required.")
    for r in data["runs"]:
        if not r["optimal"] or r["gurobi_status"]!=2 or r["termination"]!="optimal":
            raise RuntimeError(f"{tag(r)} did not prove optimality.")
        if not r["checks"] or not r["checks"]["passed"]:
            raise RuntimeError(f"{tag(r)} has failed feasibility checks.")
        if r["objective"] is None or not math.isfinite(r["objective"]):
            raise RuntimeError(f"{tag(r)} has no finite objective.")
        if abs(r["objective"]-r["best_bound"])>1e-4:
            raise RuntimeError(f"{tag(r)} has an unresolved objective-bound gap.")
    if not data["consistency_checks"] or not all(v is True for v in data["consistency_checks"].values()):
        raise RuntimeError("Every recorded consistency check must pass.")
    for p in ("Presolve","Cuts","Heuristics"):
        if data["metadata"]["solver_settings"].get(p)!=0:
            raise RuntimeError(f"The handout requires {p}=0.")
    for t in ("base","modular"):
        a,b,c,d=[get_run(data,t,s,lp)["objective"] for s,lp in
                 ((False,True),(True,True),(False,False),(True,False))]
        if not (a<=b+TOL and b<=c+TOL and abs(c-d)<=TOL):
            raise RuntimeError(f"{t}: independently recomputed bound relations failed.")


def read_solution(root,row,inst):
    name=tag(row)
    with (root/"results"/f"{name}_openings.csv").open(newline="") as f:
        records=list(csv.DictReader(f))
    op={int(z["site_zero_based"]):z for z in records}
    if len(op)!=len(records) or set(op)!=set(inst["I"]):
        raise RuntimeError(f"{name}: missing or duplicate opening records.")
    small={i:float(op[i]["small_or_base"]) for i in inst["I"]}
    large={i:float(op[i]["large"]) for i in inst["I"]}
    x={(i,j):0.0 for i in inst["I"] for j in inst["J"]}
    seen=set()
    with (root/"results"/f"{name}_shipments.csv").open(newline="") as f:
        for z in csv.DictReader(f):
            key=int(z["site_zero_based"]),int(z["customer_zero_based"])
            if key not in x or key in seen:
                raise RuntimeError(f"{name}: invalid or duplicate shipment record.")
            seen.add(key);x[key]=float(z["quantity"])
    if not all(math.isfinite(v) for v in list(x.values())+list(small.values())+list(large.values())):
        raise RuntimeError(f"{name}: nonfinite solution value.")
    if row["track"]=="base" and any(abs(v)>TOL for v in large.values()):
        raise RuntimeError(f"{name}: the base model cannot use large modules.")
    demand=max(abs(sum(x[i,j] for i in inst["I"])-inst["d"][j]) for j in inst["J"])
    capacity=max(0.0,max(sum(x[i,j] for j in inst["J"])-inst["q"][i]*small[i]
                        -inst["q2"][i]*large[i] for i in inst["I"]))
    opening=max(0.0,max(max(-small[i],-large[i],small[i]+large[i]-1) for i in inst["I"]))
    nonnegative=max(0.0,-min(x.values()))
    integrality=max(abs(v-round(v)) for v in list(small.values())+list(large.values()))
    candidates=[dict(site=i,customer=j,shipment=v,demand=inst["d"][j],small=small[i],large=large[i],
                     rhs=inst["d"][j]*(small[i]+large[i]),
                     violation=v-inst["d"][j]*(small[i]+large[i])) for (i,j),v in x.items()]
    witness=max(candidates,key=lambda z:z["violation"])
    residuals=[demand,capacity,opening,nonnegative]
    if not row["relaxation"]:residuals.append(integrality)
    if row["strong"] or not row["relaxation"]:residuals.append(max(0.0,witness["violation"]))
    fixed=sum(inst["f"][i]*small[i]+inst["f2"][i]*large[i] for i in inst["I"])
    shipping=sum(inst["shipping_cost_matrix"][i][j]*v for (i,j),v in x.items())
    objective_error=abs(fixed+shipping-row["objective"])
    if max(residuals)>TOL or objective_error>TOL:
        raise RuntimeError(f"{name}: reconstructed solution is inconsistent.")
    fractional=sum(1e-6<v<1-1e-6 for v in list(small.values())+list(large.values()))
    if fractional!=row["fractional_opening_variables"]:
        raise RuntimeError(f"{name}: fractional-variable count disagrees with CSVs.")
    return dict(max_feasibility_residual=max(residuals),objective_error=objective_error,
                fractional_opening_variables=fractional,worst_link_witness=witness,
                fixed_cost=fixed,shipping_cost=shipping)


def read_mip_log(path,row):
    final=path.read_text().rsplit("Gurobi Optimizer version",1)[-1]
    stats=re.findall(r"Explored\s+([\d,]+)\s+nodes\s+\(([\d,]+)\s+simplex iterations\)",final)
    values=re.findall(r"Best objective\s+([+\-\d.eE]+),\s+best bound\s+([+\-\d.eE]+)",final)
    if not stats or not values or "Optimal solution found" not in final:
        raise RuntimeError(f"{path.name}: optimal IP certificate missing.")
    nodes,iterations=(int(s.replace(",","")) for s in stats[-1])
    obj,bound=map(float,values[-1])
    if nodes!=int(row["nodes"]) or abs(obj-row["objective"])>1e-4 or abs(bound-row["best_bound"])>1e-4:
        raise RuntimeError(f"{path.name}: log and JSON describe different results.")
    if "simplex_iterations" in row and abs(row["simplex_iterations"]-iterations)>TOL:
        raise RuntimeError(f"{path.name}: simplex iteration counts disagree.")
    return dict(nodes=nodes,simplex_iterations=iterations)


def collect_evidence(data,root):
    validate_summary(data)
    inst=json.loads((root/"results"/"instance.json").read_text());m=data["metadata"]
    if (len(inst["I"]),len(inst["J"]),inst["seed"],inst["ratio"])!=(
        m["sites"],m["customers"],m["seed"],m["ratio_parameter"]):
        raise RuntimeError("Instance data and metadata do not match.")
    if sum(inst["d"])!=m["total_demand"] or sum(inst["q"])!=m["total_small_capacity"]:
        raise RuntimeError("Instance totals and metadata do not match.")
    original=json.loads((root/"results"/"predictions.json").read_text())
    if original!=data["predictions"]:raise RuntimeError("Original prediction records disagree.")
    e=dict(runs={},preserved_predictions=original)
    for r in data["runs"]:
        e["runs"][tag(r)]=read_solution(root,r,inst)
        if not r["relaxation"]:
            e["runs"][tag(r)].update(read_mip_log(root/"logs"/f"{tag(r)}.log",r))
    e["max_feasibility_residual"]=max(z["max_feasibility_residual"] for z in e["runs"].values())
    e["max_integer_feasibility_residual"]=max(z["max_feasibility_residual"] for k,z in e["runs"].items() if k.endswith("_ip"))
    e["max_objective_recomputation_error"]=max(z["objective_error"] for z in e["runs"].values())
    e["run_count"]=len(data["runs"]);e["optimal_count"]=sum(r["optimal"] for r in data["runs"])
    e["test_count"]=None
    transcript=root/"results"/"test_results.txt"
    if transcript.exists():
        text=transcript.read_text();counts=re.findall(r"Ran (\d+) tests?",text)
        if counts and text.strip().endswith("OK"):e["test_count"]=int(counts[-1])
    paths=[p for folder in ("logs","instances","results") for p in (root/folder).rglob("*")
           if p.is_file() and p.name not in {"test_results.txt","report_evidence.json"}]
    e["experiment_input_sha256"]={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    return e


def tex_escape(value):
    return "".join({"\\":r"\textbackslash{}","&":r"\&","%":r"\%","$":r"\$",
                    "#":r"\#","_":r"\_","{":r"\{","}":r"\}"}.get(c,c) for c in str(value))


def scientific(value):
    if value==0:return "0"
    a,b=f"{value:.1e}".split("e")
    return rf"{a}\times10^{{{int(b)}}}"


def render_source(data,e,info,template):
    m=data["metadata"];get=lambda t,s,lp:get_run(data,t,s,lp)
    rows=[]
    for track,label in (("base",r"\mathrm{CFL}"),("modular","C")):
        for strong in (False,True):
            lp,ip=get(track,strong,True),get(track,strong,False)
            model=label+("^{+}" if strong else "")
            gap=100*(ip["objective"]-lp["objective"])/ip["objective"]
            count=e["runs"][tag(ip)]["simplex_iterations"]
            rows.append("$"+f"{model}$ & {lp['objective']:,.2f} & {ip['objective']:,.2f} & "
                        f"{gap:.2f}\\% & {int(ip['nodes'])} & {count:,} & {ip['solver_seconds']:.3f} "+chr(92)*2)
    witnesses=[]
    for track,label in (("base",r"\mathrm{CFL}"),("modular","C")):
        w=e["runs"][f"{track}_original_lp"]["worst_link_witness"]
        witnesses.append("$"+f"{label}$ & $({w['site']},{w['customer']})$ & {w['shipment']:g} & "
                         f"{w['small']+w['large']:.6f} & {w['rhs']:.6f} & {w['violation']:.6f} "+chr(92)*2)
    w=e["runs"]["modular_original_lp"]["worst_link_witness"]
    detail=rf"The modular witness has $s_{{{w['site']}}}={w['small']:g}$ and $\ell_{{{w['site']}}}={w['large']:.6f}$."
    strong_lp=get("base",True,True)["objective"];base_ip=get("base",True,False)["objective"]
    comparison=(rf"In this instance, $z_{{\rm LP}}^{{\mathrm{{CFL}}^+}}={strong_lp:,.2f}"
                rf"<{base_ip:,.2f}=z^*_{{\rm IP}}$ certifies a remaining global integrality gap."
                if strong_lp<base_ip-1e-4 else
                "The LP and IP values coincide for this objective; that equality alone does not establish equality of the full feasible regions.")
    n=e["test_count"]
    test_statement=(f"The archived {n}-test run passed, covering saved solutions, counterexamples, log consistency and report data flow."
                    if n is not None else "No passing test transcript was supplied for this experiment.")
    statuses=tex_escape(", ".join(sorted({r["termination"] for r in data["runs"]})))
    inputs=dict(TEAM=m["team"],SEED=m["seed"],FAMILY=tex_escape(m["family"]),SITES=m["sites"],CUSTOMERS=m["customers"],
        RATIO=f"{m['ratio_parameter']:g}",DEMAND=m["total_demand"],CAPACITY=m["total_small_capacity"],
        ACTUALRATIO=f"{m['actual_small_capacity_ratio']:.6f}",AUTHORS=tex_escape(", ".join(info["known_authors"])),
        REPORTDATE=tex_escape(info["report_date"]),ROWS="\n".join(rows),WITNESSROWS="\n".join(witnesses),
        MODWITNESSDETAIL=detail,HULLCOMPARISON=comparison,
        FRACTIONALBASE=e["runs"]["base_strong_lp"]["fractional_opening_variables"],
        FRACTIONALMODULAR=e["runs"]["modular_strong_lp"]["fractional_opening_variables"],
        MAXRESIDUAL=scientific(e["max_feasibility_residual"]),MAXIPRESIDUAL=scientific(e["max_integer_feasibility_residual"]),
        OPTIMALSTATEMENT=f"{e['optimal_count']} of {e['run_count']} solves proved optimal (status: {statuses}).",
        TESTSTATEMENT=test_statement,PYTHON=tex_escape(m["python"]),PYOMO=tex_escape(m["pyomo"]),GUROBI=tex_escape(m["gurobi"]),
        THREADS=m["solver_settings"]["Threads"],SOLVERSEED=m["solver_settings"]["Seed"],
        TIMELIMIT=f"{m['solver_settings']['TimeLimit']:g}",RELATIVEGAP=f"{m['solver_settings']['MIPGap']:g}",
        ABSOLUTEGAP=f"{m['solver_settings']['MIPGapAbs']:g}",AI_PLATFORM=tex_escape(info["ai_platform"]),
        AI_MODEL=tex_escape(info["ai_model"]))
    for track,prefix in (("base","BASE"),("modular","MOD")):
        a,b=get(track,False,False),get(track,True,False)
        inputs[prefix+"NODES"]=f"{int(a['nodes'])}\\to {int(b['nodes'])}"
        inputs[prefix+"ITERS"]=f"{e['runs'][tag(a)]['simplex_iterations']:,}\\to {e['runs'][tag(b)]['simplex_iterations']:,}"
    inputs["BASEOPEN"]=", ".join(map(str,get("base",True,False)["small_open_sites"]))
    inputs["SMALLOPEN"]=", ".join(map(str,get("modular",True,False)["small_open_sites"]))
    inputs["LARGEOPEN"]=", ".join(map(str,get("modular",True,False)["large_open_sites"]))
    pairs=[(get(t,False,False),get(t,True,False)) for t in ("base","modular")]
    smaller_trees=all(b["nodes"]<a["nodes"] for a,b in pairs)
    more_iterations=all(e["runs"][tag(b)]["simplex_iterations"]>
                        e["runs"][tag(a)]["simplex_iterations"] for a,b in pairs)
    analysis=("Both strengthenings explore fewer nodes but require more simplex iterations, "
              "consistent with extra LP work outweighing a smaller tree. "
              if smaller_trees and more_iterations else
              "Node counts and total simplex iterations measure different aspects of search work. ")
    analysis+=("These subsecond timings establish no general speed ordering."
               if max(r["solver_seconds"] for r in data["runs"] if not r["relaxation"])<1
               else "These single-run timings establish no general speed ordering.")
    inputs["SEARCHANALYSIS"]=analysis
    inputs["CONTRIBUTIONS"]="\n\n".join(
        r"\textbf{"+tex_escape(person["name"])+":} "+tex_escape(person["statement"])
        for person in info.get("contributions",[])
    )
    for k,v in inputs.items():template=template.replace("@@"+k+"@@",str(v))
    if "@@" in template:raise RuntimeError("An unreplaced report token remains.")
    return template
