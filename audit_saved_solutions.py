"""Recompute feasibility/objectives from saved vectors, without Pyomo/Gurobi."""
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'vendor'))
from cfl_data import family, generate


def audit():
    rows=[];instances={}
    paths=list((ROOT/'results').glob('*/*/*_solution.json'))
    paths+=list((ROOT/'root_diagnostics').glob('*/*/*_solution.json'))
    paths+=list((ROOT/'supplement/long120/results').glob('*/*/*_solution.json'))
    paths+=list((ROOT/'supplement_L120_extension/long120/results').glob('*/*/*_solution.json'))
    paths+=list((ROOT/'supplement_L120_final/long120/results').glob('*/*/*_solution.json'))
    paths+=list((ROOT/'supplement/repeats').glob('rep*/results/*/*/*_solution.json'))
    paths+=list((ROOT/'supplement_scaling120/results').glob('*/*/*_solution.json'))
    for path in sorted(paths):
        rawpath=path.with_name(path.name.replace('_solution.json','.json'))
        if any(p in {'supplement','supplement_scaling120','supplement_L120_extension','supplement_L120_final'} for p in path.parts):
            if not rawpath.exists():continue
            if not json.loads(rawpath.read_text()).get('experiment'):continue
        case=path.parent.parent.name
        if case.startswith('scale_'):
            _,mm,nn,ss,rr=case.split('_');seed=int(ss[1:]);ratio=int(rr[1:])
            if case not in instances:instances[case]=generate(int(mm[1:]),int(nn[1:]),ratio,seed)
        else:
            fam,ss,rr=case.split('_');seed=int(ss[1:]);ratio=int(rr[1:])
            if case not in instances:instances[case]=family(fam,ratio,seed)
        inst=instances[case];m,n=len(inst['I']),len(inst['J'])
        v=json.loads(path.read_text());raw=json.loads(rawpath.read_text())
        X=np.zeros((m,n))
        for i,j,value in v['nonzero_shipments']:X[i,j]=value
        s=np.array(v['small']);l=np.array(v['large']);d=np.array(inst['d'])
        demand=np.max(np.abs(X.sum(axis=0)-d))
        capacity=max(0.,float(np.max(X.sum(axis=1)-np.array(inst['q'])*s-np.array(inst['q2'])*l)))
        domains=max(0.,float(-min(s.min(),l.min(),X.min())),float(np.max(s+l-1)))
        if raw['track']=='base':domains=max(domains,float(np.max(np.abs(l))))
        integrality=max(float(np.max(np.abs(s-np.round(s)))),float(np.max(np.abs(l-np.round(l))))) if raw['variant']!='lp' else 0.
        links=max(0.,float(np.max(X-np.outer(s+l,d)))) if raw['strong'] or raw['variant']!='lp' else 0.
        cost=sum(inst['f'][i]*s[i]+inst['f2'][i]*l[i]+sum(inst['c'][i,j]*X[i,j] for j in range(n)) for i in range(m))
        error=abs(cost-raw['objective'])
        passed=bool(max(demand,capacity,domains,integrality,links)<=1e-5 and error<=1e-4)
        rows.append(dict(file=str(path.relative_to(ROOT)),demand_error=float(demand),capacity_violation=capacity,
                         domain_violation=domains,integrality_error=integrality,link_violation=links,
                         recomputed_cost=float(cost),objective_error=float(error),passed=passed))
    if rows:
        with (ROOT/'results/primal_audit.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return rows


if __name__=='__main__':
    rows=audit();print(f'{sum(r["passed"] for r in rows)}/{len(rows)} saved primal vectors passed independent audit.')
    raise SystemExit(0 if all(r['passed'] for r in rows) else 1)
