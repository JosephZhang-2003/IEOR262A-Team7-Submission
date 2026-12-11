"""Build tables from saved evidence; retain missing and historical provenance."""
import csv
import itertools
import json
import math
from pathlib import Path

from run_part3 import ROOT, VARIANTS


def read(path): return json.loads(path.read_text())


def write_csv(path, rows):
    if not rows:return
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def gap_interval(lp, lower, upper):
    if lower is None or upper is None:return None,None
    return max(0.,1-lp/lower),max(0.,1-lp/upper)


def collect():
    archive=read(ROOT/'reference/archived_benchmarks.json')
    index={(r['family'],r['seed'],r['ratio']):r for r in archive}
    gaps=[]; experiments=[]; scaling=[]
    for fam,seed,ratio,track in itertools.product(['S','L'],[701,702,703],[2,4,8],['base','modular']):
        old=index[fam,seed,ratio]['tracks'][track]
        ip=old['ip']; lower=ip['objective'] if ip['optimal'] else ip['bound'];upper=ip['objective']
        root=ROOT/'results'/f'{fam}_s{seed}_r{ratio}'
        # New, proven runs supersede an unproved archive reference if available.
        known=[];new_bounds=[];new_incumbents=[]
        known_sources=[];bound_sources=[];incumbent_sources=[]
        archive_source=f'reference/part2/{root.name}/{track}_ip.log'
        def add_candidate(path):
            r=read(path)
            if any(x in path.parts for x in ['supplement','supplement_L120_extension','supplement_L120_final']) and r.get('experiment')!='long120':return
            source=str(path.relative_to(ROOT))
            if r.get('optimal'):
                known.append(r['objective']);known_sources.append(source)
            if r.get('bound') is not None:
                new_bounds.append(r['bound']);bound_sources.append(source)
            if r.get('objective') is not None:
                new_incumbents.append(r['objective']);incumbent_sources.append(source)
        for strong in [False,True]:
            for tag in VARIANTS:
                p=root/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
                if p.exists():
                    add_candidate(p)
                aux=ROOT/'root_diagnostics'/root.name/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
                if aux.exists():
                    add_candidate(aux)
                long_path=ROOT/'supplement/long120/results'/root.name/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
                if long_path.exists():add_candidate(long_path)
                extra_path=ROOT/'supplement_L120_extension/long120/results'/root.name/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
                if extra_path.exists():add_candidate(extra_path)
                final_path=ROOT/'supplement_L120_final/long120/results'/root.name/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
                if final_path.exists():add_candidate(final_path)
        lower_source=upper_source=archive_source
        certificate_source=archive_source if ip['optimal'] else None
        if known:
            lower=upper=known[0]
            lower_source=upper_source=certificate_source=known_sources[0]
        elif not ip['optimal']:
            bounds=[lower,*new_bounds];incumbents=[upper,*new_incumbents]
            bi=max(range(len(bounds)),key=lambda k:bounds[k]);ui=min(range(len(incumbents)),key=lambda k:incumbents[k])
            lower=bounds[bi];upper=incumbents[ui]
            lower_source=([archive_source]+bound_sources)[bi]
            upper_source=([archive_source]+incumbent_sources)[ui]
        z0,z1=old['lp']['objective'],old['strong']['objective']
        lp_sources={}
        for strong in [False,True]:
            p=root/f"{track}_{'strong' if strong else 'original'}"/'lp.json'
            if p.exists() and read(p).get('optimal'):
                if strong:z1=read(p)['objective']
                else:z0=read(p)['objective']
                lp_sources[strong]=str(p.relative_to(ROOT))
            else:lp_sources[strong]=f'reference/part2/{root.name}/{track}_'+('strong' if strong else 'lp')+'.log'
        a,b=gap_interval(z0,lower,upper);c,d=gap_interval(z1,lower,upper)
        gaps.append(dict(family=fam,seed=seed,ratio=ratio,track=track,
                         original_lp=z0,strong_lp=z1,ip_lower=lower,ip_upper=upper,
                         ip_proven=abs(upper-lower)<=1e-4,original_gap_lower=a,
                         original_gap_upper=b,strong_gap_lower=c,strong_gap_upper=d,
                         ip_lower_source=lower_source,ip_upper_source=upper_source,
                         ip_certificate_source=certificate_source,
                         original_lp_source=lp_sources[False],strong_lp_source=lp_sources[True],
                         source='proven current LPs and current/supplied certified IP references'))
        for strong,tag in itertools.product([False,True],VARIANTS):
            folder=root/f"{track}_{'strong' if strong else 'original'}"
            p=folder/f'{tag}.json'
            common=dict(family=fam,seed=seed,ratio=ratio,track=track,strong=strong,
                        variant=tag,lp=z1 if strong else z0,ip_lower=lower,ip_upper=upper)
            if p.exists():
                r=read(p)
                provenance=r.get('execution_environment')
                if provenance is None and fam=='S' and (ROOT/'reference/new_S_environment.json').exists():
                    provenance=read(ROOT/'reference/new_S_environment.json')
                provenance=provenance or {}
                root_complete=bool(r.get('optimal') or r.get('nodes',0)>1 or any(e['nodes']>=1 for e in r.get('trace',[]) if e['event']=='mip'))
                row={**common,**{k:r.get(k) for k in ['status','optimal','objective','bound','seconds','nodes',
                      'iterations','first_incumbent_seconds','root_bound','mip_start_cost']},
                     'source':'new Pyomo/Gurobi run', 'cut_classes':json.dumps(r['cut_classes'],sort_keys=True),
                     'python_version':provenance.get('python'),'pyomo_version':provenance.get('pyomo'),
                     'gurobi_version':str(provenance.get('gurobi')),'platform':provenance.get('platform'),
                     'time_limit':r['settings']['TimeLimit'],'root_complete':root_complete,
                     'primal_gap_to_reference':(r['objective']-upper)/upper if r.get('objective') is not None and abs(upper-lower)<1e-4 else None,
                     'solver_gap':(r['objective']-r['bound'])/max(abs(r['objective']),1e-12) if r.get('objective') is not None and r.get('bound') is not None else None}
                rb=r.get('root_bound');lp=common['lp']
                row['root_gap']=max(0.,1-rb/upper) if rb is not None and abs(upper-lower)<1e-4 else None
                row['root_gap_closed']=(rb-lp)/(upper-lp) if rb is not None and abs(upper-lower)<1e-4 and upper-lp>1e-8 else None
                row['root_gap_lower'],row['root_gap_upper']=gap_interval(rb,lower,upper) if rb is not None else (None,None)
                row['root_closed_lower']=(rb-lp)/(upper-lp) if rb is not None and upper-lp>1e-8 else None
                row['root_closed_upper']=(rb-lp)/(lower-lp) if rb is not None and lower-lp>1e-8 else None
            elif strong and tag=='baseline':
                # Part 2's IP benchmark is exactly the compact strengthened IP,
                # with the same fixed settings. It has no native callback trace.
                row={**common,**{k:ip.get(k) for k in ['optimal','objective','bound','seconds','nodes']},
                     'status':'archived_optimal' if ip['optimal'] else 'archived_time_limit',
                     'source':'supplied Part 2 strong-IP benchmark',
                     'root_bound':None,'first_incumbent_seconds':None,'cut_classes':None}
            else:
                row={**common,'status':'not_run_license','source':'not executed',
                     'optimal':False,'objective':None,'bound':None,'seconds':None,'nodes':None}
            experiments.append(row)
    for m,track,strong in itertools.product([20,40,60,80,100],['base','modular'],[False,True]):
        p=ROOT/'results'/f'scale_m{m}_n{5*m}_s701_r4'/f"{track}_{'strong' if strong else 'original'}"/'baseline.json'
        common=dict(sites=m,customers=5*m,seed=701,ratio=4,track=track,strong=strong,
                    enumeration_patterns=str((2 if track=='base' else 3)**m),
                    base_enumeration_patterns=str(2**m))
        if p.exists():
            r=read(p);row={**common,**{k:r.get(k) for k in ['status','optimal','objective','bound','seconds','nodes',
                    'num_vars','num_constraints','first_incumbent_seconds']},
                    'time_limit':r['settings']['TimeLimit'],'source':'new run'}
        elif m==100 and strong:
            r=index['L',701,4]['tracks'][track]['ip']
            row={**common,**{k:r.get(k) for k in ['optimal','objective','bound','seconds','nodes']},
                 'status':'archived_optimal' if r['optimal'] else 'archived_time_limit',
                 'source':'supplied Part 2; identical generator, m,n,seed,ratio and solver settings'}
        else:row={**common,'status':'not_run_license','optimal':False,'source':'not executed',
                  'objective':None,'bound':None,'seconds':None,'nodes':None}
        scaling.append(row)
    write_csv(ROOT/'results/gaps.csv',gaps)
    write_csv(ROOT/'results/reference_evidence.csv',[
        {k:r[k] for k in ['family','seed','ratio','track','ip_lower','ip_upper','ip_proven',
                         'ip_lower_source','ip_upper_source','ip_certificate_source','original_lp_source','strong_lp_source']}
        for r in gaps])
    write_csv(ROOT/'results/experiments.csv',experiments)
    write_csv(ROOT/'results/scaling.csv',scaling)
    checks=[]
    for r in gaps:
        checks.append(dict(check='LP bound ordering',case=f"{r['family']}/{r['seed']}/{r['ratio']}/{r['track']}",
                           passed=r['original_lp']<=r['strong_lp']+1e-4<=r['ip_lower']+2e-4))
        if r['ip_proven']:
            old=index[r['family'],r['seed'],r['ratio']]['tracks'][r['track']]['ip']
            old_lower=old['objective'] if old['optimal'] else old['bound']
            checks.append(dict(check='Certified IP reference consistent with supplied interval',
                case=f"{r['family']}/{r['seed']}/{r['ratio']}/{r['track']}",
                passed=old_lower-1e-4<=r['ip_upper']<=old['objective']+1e-4))
        if r['family']=='S':
            old=index['S',r['seed'],r['ratio']]['tracks'][r['track']]
            checks.append(dict(check='Reproduces supplied Part 2 benchmarks',
                case=f"S/{r['seed']}/{r['ratio']}/{r['track']}",
                passed=abs(r['original_lp']-old['lp']['objective'])<=1e-4
                and abs(r['strong_lp']-old['strong']['objective'])<=1e-4
                and abs(r['ip_upper']-old['ip']['objective'])<=1e-4))
        for strong in [False,True]:
            lp_path=ROOT/'results'/f"{r['family']}_s{r['seed']}_r{r['ratio']}"/f"{r['track']}_{'strong' if strong else 'original'}"/'lp.json'
            if lp_path.exists():
                raw=read(lp_path)
                checks.append(dict(check='LP solution feasible and objective recomputed',
                    case=f"{r['family']}/{r['seed']}/{r['ratio']}/{r['track']}/{strong}",
                    passed=raw.get('checks',{}).get('passed',False)))
                checks.append(dict(check='LP optimum certified',
                    case=f"{r['family']}/{r['seed']}/{r['ratio']}/{r['track']}/{strong}",
                    passed=raw.get('optimal',False)))
    for r in experiments:
        if r['source']!='new Pyomo/Gurobi run':continue
        folder=ROOT/'results'/f"{r['family']}_s{r['seed']}_r{r['ratio']}"/f"{r['track']}_{'strong' if r['strong'] else 'original'}"
        raw=read(folder/f"{r['variant']}.json")
        case=f"{r['family']}/{r['seed']}/{r['ratio']}/{r['track']}/{r['strong']}/{r['variant']}"
        checks.append(dict(check='Returned solution feasible' if raw['objective'] is not None else 'No optimality claim without a solution',
                           case=case,passed=raw.get('checks',{}).get('passed',False) if raw['objective'] is not None else not raw['optimal']))
        if raw['optimal']:
            checks.append(dict(check='Same integer optimum across settings/formulations',case=case,
                               passed=abs(raw['objective']-r['ip_upper'])<=1e-4))
        if raw.get('root_bound') is not None:
            checks.append(dict(check='Root bound between LP and IP',case=case,
                               passed=r['lp']-1e-4<=raw['root_bound']<=r['ip_upper']+1e-4))
        checks.append(dict(check='Current global bound below reference upper bound',case=case,
                           passed=raw['bound'] is None or raw['bound']<=r['ip_upper']+1e-4))
        if raw.get('objective') is not None:
            checks.append(dict(check='Feasible objective above reference lower bound',case=case,
                               passed=raw['objective']>=r['ip_lower']-1e-4))
        settings=raw['settings'];expected={**__import__('run_part3').BASE,**VARIANTS[r['variant']]}
        checks.append(dict(check='One-factor solver settings',case=case,
                           passed=all(settings[k]==v for k,v in expected.items())))
        checks.append(dict(check='Common ten-second MIP budget',case=case,
                           passed=abs(settings['TimeLimit']-10)<1e-8))
    for r in scaling:
        if r['source']!='new run':continue
        p=ROOT/'results'/f"scale_m{r['sites']}_n{r['customers']}_s701_r4"/f"{r['track']}_{'strong' if r['strong'] else 'original'}"/'baseline.json'
        raw=read(p);case=f"scale/{r['sites']}/{r['track']}/{r['strong']}"
        checks.append(dict(check='Scaling feasible incumbent or honest missing incumbent',case=case,
                           passed=raw.get('checks',{}).get('passed',False) if raw['objective'] is not None else not raw['optimal']))
        checks.append(dict(check='Scaling baseline and common budget',case=case,
                           passed=all(raw['settings'][k]==v for k,v in __import__('run_part3').BASE.items())
                                  and abs(raw['settings']['TimeLimit']-10)<1e-8))
        checks.append(dict(check='Scaling lower bound below incumbent',case=case,
                           passed=raw['objective'] is None or raw['bound'] is None or raw['bound']<=raw['objective']+1e-4))
        if raw['optimal']:
            checks.append(dict(check='Scaling optimum closes bound',case=case,
                               passed=raw['bound'] is not None and abs(raw['objective']-raw['bound'])<=1e-4))
    diagnostics=[]
    ref_index={(r['family'],r['seed'],r['ratio'],r['track'],r['strong'],r['variant']):r for r in experiments}
    for p in sorted((ROOT/'root_diagnostics').glob('*/*/*.json')):
        if p.name.endswith('_solution.json'):continue
        raw=read(p)
        if not raw.get('root_only_diagnostic'):continue
        fam,ss,rr=p.parent.parent.name.split('_')
        seed=int(ss[1:]);ratio=int(rr[1:])
        ref=ref_index[fam,seed,ratio,raw['track'],raw['strong'],raw['variant']]
        row=dict(family=fam,seed=seed,ratio=ratio,track=raw['track'],strong=raw['strong'],
                 variant=raw['variant'],status=raw['status'],root_bound=raw['root_bound'],
                 root_complete=raw['root_complete'],seconds=raw['seconds'],nodes=raw['nodes'],
                 time_limit=raw['settings']['TimeLimit'])
        diagnostics.append(row)
        checks.append(dict(check='Supplemental root completed with valid bound',case=str(p.relative_to(ROOT)),
                           passed=raw['root_complete'] and raw['root_bound'] is not None
                           and ref['lp']-1e-4<=raw['root_bound']<=ref['ip_upper']+1e-4))
        source=read(ROOT/'results'/p.parent.parent.name/p.parent.name/p.name)
        checks.append(dict(check='Supplemental root matches primary model and variant',case=str(p.relative_to(ROOT)),
                           passed=raw['data_sha256']==source['data_sha256']
                           and all(raw['settings'][k]==v for k,v in {**__import__('run_part3').BASE,**VARIANTS[raw['variant']]}.items())))
        if raw['objective'] is not None:
            checks.append(dict(check='Supplemental root incumbent is feasible',case=str(p.relative_to(ROOT)),
                               passed=raw.get('checks',{}).get('passed',False)))
    write_csv(ROOT/'results/root_diagnostics.csv',diagnostics)
    from audit_saved_solutions import audit
    for r in audit():checks.append(dict(check='Independent saved-vector feasibility and cost audit',case=r['file'],passed=r['passed']))
    write_csv(ROOT/'results/consistency_checks.csv',checks)
    counts=dict(new_mip_runs=sum(r['source']=='new Pyomo/Gurobi run' for r in experiments),
                proven_mip_runs=sum(r.get('optimal',False) for r in experiments if r['source']=='new Pyomo/Gurobi run'),
                limited_mip_runs=sum(r['status']=='time_limit' for r in experiments),
                mip_runs_without_incumbent=sum(r.get('objective') is None for r in experiments if r['source']=='new Pyomo/Gurobi run'),
                archived_baselines=sum(r['source'].startswith('supplied') for r in experiments),
                pending_mip_runs=sum(r['status']=='not_run_license' for r in experiments),
                lp_runs=sum(1 for p in (ROOT/'results').glob('[SL]_*/*/lp.json')),
                proven_lp_runs=sum(read(p)['optimal'] for p in (ROOT/'results').glob('[SL]_*/*/lp.json')),
                scaling_measured=sum(r['source']!='not executed' for r in scaling),
                scaling_optimal=sum(r.get('optimal',False) for r in scaling),
                scaling_pending=sum(r['status']=='not_run_license' for r in scaling),
                supplemental_root_runs=len(diagnostics),
                supplemental_roots_completed=sum(r['root_complete'] for r in diagnostics),
                checks=len(checks),checks_passed=sum(r['passed'] for r in checks))
    (ROOT/'results/coverage.json').write_text(json.dumps(counts,indent=2))
    print(json.dumps(counts,indent=2))
    return gaps,experiments,scaling,checks


if __name__=='__main__':collect()
