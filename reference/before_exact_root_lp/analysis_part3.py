"""Stratified, paired and explicitly censored analysis of retained evidence."""
import collections
import csv
import itertools
import json
from pathlib import Path

import numpy as np
from collect_results import collect, gap_interval, read, write_csv
from run_part3 import ROOT, BASE, VARIANTS

MODELS=[('base',False),('base',True),('modular',False),('modular',True)]


def average(rows,key):
    a=[r[key] for r in rows if r.get(key) is not None]
    return float(np.mean(a)) if a else None


def root_measures(lp,root,lower,upper):
    if root is None:return dict(root_gap_lower=None,root_gap_upper=None,closure_lower=None,closure_upper=None)
    gl,gu=gap_interval(root,lower,upper)
    numerator=max(0.,root-lp)
    return dict(root_gap_lower=gl,root_gap_upper=gu,
                closure_lower=numerator/(upper-lp) if upper-lp>1e-8 else None,
                closure_upper=numerator/(lower-lp) if lower-lp>1e-8 else None)


def key(r):return (r['seed'],r['ratio'],r['track'],r['strong'])


def paired_metrics(setting,baseline):
    """Every conditional comparison uses the same instance IDs on both sides."""
    b={key(r):r for r in baseline}
    paired=[(b[key(r)],r) for r in setting if key(r) in b]
    feasible=[(a,c) for a,c in paired if a.get('objective') is not None and c.get('objective') is not None]
    defined_gaps=[(a,c) for a,c in feasible if a.get('solver_gap') is not None and c.get('solver_gap') is not None]
    solved=[(a,c) for a,c in paired if a['optimal'] and c['optimal']]
    first=[(a,c) for a,c in paired if a.get('first_incumbent_seconds') is not None and c.get('first_incumbent_seconds') is not None]
    return dict(n_pairs=len(paired),n_common_feasible=len(feasible),n_common_gap=len(defined_gaps),n_common_optimal=len(solved),
        baseline_gap_on_common=average([a for a,c in defined_gaps],'solver_gap'),
        setting_gap_on_common=average([c for a,c in defined_gaps],'solver_gap'),
        baseline_primal_gap_lower_on_common=average([a for a,c in feasible],'primal_gap_lower'),
        baseline_primal_gap_upper_on_common=average([a for a,c in feasible],'primal_gap_upper'),
        setting_primal_gap_lower_on_common=average([c for a,c in feasible],'primal_gap_lower'),
        setting_primal_gap_upper_on_common=average([c for a,c in feasible],'primal_gap_upper'),
        node_wins_on_common_optimal=sum(c['nodes']<a['nodes']-1e-8 for a,c in solved),
        time_wins_on_common_optimal=sum(c['seconds']<a['seconds']-1e-8 for a,c in solved),
        n_common_first=len(first),
        earlier_first=sum(c['first_incumbent_seconds']<a['first_incumbent_seconds']-1e-8 for a,c in first),
        gained_incumbents=sum(a.get('objective') is None and c.get('objective') is not None for a,c in paired),
        lost_incumbents=sum(a.get('objective') is not None and c.get('objective') is None for a,c in paired))


def formulation_comparisons(rows):
    """Compare original/linked models on identical cases and solver settings."""
    groups=collections.defaultdict(list)
    for r in rows:groups[r['protocol'],r['family'],r['track'],r['variant']].append(r)
    result=[]
    for (protocol,fam,track,tag),a in sorted(groups.items()):
        original={(r['seed'],r['ratio'],r.get('repetition')):r for r in a if not r['strong']}
        paired=[(original[r['seed'],r['ratio'],r.get('repetition')],r) for r in a
                if r['strong'] and (r['seed'],r['ratio'],r.get('repetition')) in original]
        solved=[(b,s) for b,s in paired if b['optimal'] and s['optimal']]
        result.append(dict(protocol=protocol,family=fam,track=track,variant=tag,n_pairs=len(paired),
            original_feasible=sum(b['objective'] is not None for b,s in paired),
            linked_feasible=sum(s['objective'] is not None for b,s in paired),
            original_optimal=sum(b['optimal'] for b,s in paired),linked_optimal=sum(s['optimal'] for b,s in paired),
            n_common_optimal=len(solved),
            linked_node_wins=sum(s['nodes']<b['nodes']-1e-8 for b,s in solved),
            linked_time_wins=sum(s['seconds']<b['seconds']-1e-8 for b,s in solved),
            original_nodes_on_common_optimal=average([b for b,s in solved],'nodes'),
            linked_nodes_on_common_optimal=average([s for b,s in solved],'nodes'),
            original_seconds_on_common_optimal=average([b for b,s in solved],'seconds'),
            linked_seconds_on_common_optimal=average([s for b,s in solved],'seconds'),
            original_iterations_on_common_optimal=average([b for b,s in solved],'iterations'),
            linked_iterations_on_common_optimal=average([s for b,s in solved],'iterations')))
    return result


def root_complete(r):
    return bool(r.get('optimal') or r.get('root_complete') or r.get('nodes',0)>1
                or any(e['nodes']>=1 for e in r.get('trace',[]) if e['event']=='mip'))


def discovery_curve(rows,budget):
    """Executed failures stay in the denominator; unexecuted trials are absent."""
    if not rows:return [],[]
    times=sorted(r['first_incumbent_seconds'] for r in rows if r.get('first_incumbent_seconds') is not None)
    horizon=max([budget,*times])
    return [0.,*times,horizon],[0.,*[(i+1)/len(rows) for i in range(len(times))],len(times)/len(rows)]


def summarize(rows):
    result=[]
    groups=collections.defaultdict(list)
    for r in rows:groups[r['protocol'],r['family'],r['track'],r['strong'],r['variant']].append(r)
    for (protocol,fam,track,strong,tag),a in groups.items():
        result.append(dict(protocol=protocol,family=fam,track=track,strong=strong,variant=tag,
             n=len(a),n_planned=9,
             n_feasible=sum(r['objective'] is not None for r in a),
             n_optimal=sum(r['optimal'] for r in a),
             n_first=sum(r['first_incumbent_seconds'] is not None for r in a),
             n_gap=sum(r['solver_gap'] is not None for r in a),
             mean_nodes=average(a,'nodes'),mean_seconds=average(a,'seconds'),
             mean_first_seconds=average(a,'first_incumbent_seconds'),
             mean_objective=average(a,'objective'),n_objective=sum(r['objective'] is not None for r in a),
             mean_bound=average(a,'bound'),n_bound=sum(r['bound'] is not None for r in a),
             mean_solver_gap=average(a,'solver_gap'),
             mean_primal_gap_lower=average(a,'primal_gap_lower'),mean_primal_gap_upper=average(a,'primal_gap_upper'),
             mean_dual_gap_lower=average(a,'dual_gap_lower'),mean_dual_gap_upper=average(a,'dual_gap_upper')))
    return result


def accounting(r,raw):
    if r['variant']!='mip_start':
        return dict(construction_seconds=0.,construction_source='not a MIP-start trial',
                    first_native_seconds=r.get('first_incumbent_seconds'),
                    first_native_plus_construction=r.get('first_incumbent_seconds'),
                    first_wall_plus_construction=raw.get('first_incumbent_wall_seconds'),
                    native_plus_construction=r['seconds'],
                    wall_plus_construction=raw.get('full_call_wall_plus_start_seconds',raw['wall_seconds']),
                    setup_seconds=raw.get('setup_seconds'),start_shared_across_two_formulations=False)
    p=Path(r['file']);startpath=p.parent.parent/f"heuristic_{r['track']}"/'start.json'
    start=read(ROOT/startpath)
    actual_cost=raw.get('mip_start_cost')
    if actual_cost is None:actual_cost=start['cost']
    # The first original-S construction was overwritten by a second construction.
    # Its time cannot be reconstructed. New serial repeats replace that timing evidence.
    if (r['protocol']=='primary10' and r['family']=='S' and not r['strong']
            and raw.get('start_construction_seconds') is None):
        construction=None;origin='not retained for original S formulation'
    elif raw.get('start_construction_seconds') is not None:
        construction=raw['start_construction_seconds'];origin='construction measurement retained with this run; shared where indicated'
    else:
        construction=start['construction_seconds'];origin='retained start cache; final S construction or shared L construction'
    first=r.get('first_incumbent_seconds')
    wallfirst=raw.get('first_incumbent_wall_seconds')
    shared=r['protocol']!='primary10' or r['family']=='L' or raw.get('start_construction_seconds') is not None
    amortized=construction/(2 if shared else 1) if construction is not None else None
    return dict(construction_seconds=construction,construction_source=origin,
        start_cost=actual_cost,
        start_gap_lower=max(0.,actual_cost/r['ip_upper']-1),
        start_gap_upper=max(0.,actual_cost/r['ip_lower']-1),
        first_native_seconds=first,
        first_native_plus_construction=construction+first if construction is not None and first is not None else None,
        first_wall_plus_construction=construction+wallfirst if construction is not None and wallfirst is not None else None,
        native_plus_construction=construction+r['seconds'] if construction is not None else None,
        wall_plus_construction=raw.get('full_call_wall_plus_start_seconds',construction+raw['wall_seconds']) if construction is not None else None,
        construction_amortized_seconds=amortized,
        native_plus_amortized_construction=amortized+r['seconds'] if amortized is not None else None,
        setup_seconds=raw.get('setup_seconds'),
        start_shared_across_two_formulations=shared)


def enrich(raw,path,protocol,family,seed,ratio,refs):
    track=raw['track'];strong=raw['strong'];ref=refs[family,seed,ratio,track]
    lower=ref['ip_lower'];upper=ref['ip_upper'];obj=raw['objective'];bound=raw['bound']
    row={k:raw.get(k) for k in ['variant','optimal','status','objective','bound','nodes','iterations','seconds','first_incumbent_seconds',
                               'mip_start_cost','root_bound','wall_seconds','setup_seconds','first_incumbent_wall_seconds']}
    batch=('L120_final' if 'supplement_L120_final' in path.parts else
           'L120_extension' if 'supplement_L120_extension' in path.parts else
           'L120_initial' if protocol=='long120' else protocol)
    row.update(protocol=protocol,execution_batch=batch,family=family,seed=seed,ratio=ratio,track=track,strong=strong,
         file=str(path.relative_to(ROOT)),time_limit=raw['settings']['TimeLimit'],
         ip_lower=lower,ip_upper=upper,ip_proven=ref['ip_proven'],
         lp=ref['strong_lp' if strong else 'original_lp'],root_complete=root_complete(raw),
         cut_classes=json.dumps(raw['cut_classes'],sort_keys=True),
         solver_gap=(obj-bound)/abs(obj) if obj is not None and bound is not None else None,
         primal_gap_lower=max(0.,obj/upper-1) if obj is not None else None,
         primal_gap_upper=max(0.,obj/lower-1) if obj is not None else None)
    first_obj=raw.get('first_incumbent_objective')
    if first_obj is None:
        first_obj=next((e['incumbent'] for e in raw.get('trace',[]) if e['event']=='solution' and e.get('incumbent') is not None),None)
    row.update(first_incumbent_objective=first_obj,
        first_primal_gap_lower=max(0.,first_obj/upper-1) if first_obj is not None else None,
        first_primal_gap_upper=max(0.,first_obj/lower-1) if first_obj is not None else None)
    good_times=[e['seconds'] for e in raw.get('trace',[]) if e.get('incumbent') is not None
                and e['incumbent']<=1.01*upper+1e-8] if ref['ip_proven'] else []
    row['first_one_percent_seconds']=min(good_times) if good_times else None
    row['quality_threshold_uses_certified_optimum']=ref['ip_proven']
    row['dual_gap_lower'],row['dual_gap_upper']=gap_interval(bound,lower,upper) if bound is not None else (None,None)
    row.update(accounting(row,raw))
    row['repetition']=raw.get('repetition')
    return row


def load_rows(refs):
    result=[];repeats=[]
    specs=[('primary10',ROOT/'results','[SL]_*/*/*.json'),
           ('long120',ROOT/'supplement/long120/results','L_*/*/*.json'),
           ('long120',ROOT/'supplement_L120_extension/long120/results','L_*/*/*.json'),
           ('long120',ROOT/'supplement_L120_final/long120/results','L_*/*/*.json')]
    for protocol,folder,pattern in specs:
        for path in sorted(folder.glob(pattern)):
            if path.name.endswith('_solution.json') or path.stem not in VARIANTS:continue
            raw=read(path)
            if protocol=='long120' and raw.get('experiment')!='long120':continue
            fam,ss,rr=path.parent.parent.name.split('_')
            result.append(enrich(raw,path,protocol,fam,int(ss[1:]),int(rr[1:]),refs))
    for path in sorted((ROOT/'supplement/repeats').glob('rep*/results/S_*/*/*.json')):
        if path.name.endswith('_solution.json') or path.stem not in VARIANTS:continue
        raw=read(path)
        if raw.get('experiment')!='serial_repeats':continue
        fam,ss,rr=path.parent.parent.name.split('_')
        repeats.append(enrich(raw,path,'serial_repeats',fam,int(ss[1:]),int(rr[1:]),refs))
    return result,repeats


def completed_roots(rows):
    result=[]
    for r in rows:
        if r['protocol']!='primary10' or r['variant'] not in ['baseline','heuristics','all_cuts','implied_cuts']:continue
        raw=read(ROOT/r['file'])
        source='P' if r['root_complete'] and r['root_bound'] is not None else None
        primary_state='complete' if source else 'partial' if r['root_bound'] is not None else 'unobserved'
        aux=ROOT/'root_diagnostics'/Path(r['file']).parent.parent.name/Path(r['file']).parent.name/Path(r['file']).name
        if source is None and aux.exists():
            extra=read(aux)
            if extra.get('root_complete') and extra.get('root_bound') is not None:raw=extra;source='A'
        bound=raw['root_bound'] if source else None
        result.append({k:r[k] for k in ['family','seed','ratio','track','strong','variant','lp','ip_lower','ip_upper']}|
             dict(root_bound=bound,root_source=source,primary_root_state=primary_state,
                  primary_partial_bound=r['root_bound'],measurement_budget=raw['settings']['TimeLimit'] if source else None,
                  measurement_seconds=raw['seconds'] if source else None,
                  bound_measurement=raw.get('root_bound_source') if source else None,
                  source_file=r['file'] if source=='P' else str(aux.relative_to(ROOT)) if source=='A' else None)|
             root_measures(r['lp'],bound,r['ip_lower'],r['ip_upper']))
    return result


def repeated_statistics(rows):
    groups=collections.defaultdict(list)
    base={(r['seed'],r['ratio'],r['track'],r['strong'],r['repetition']):r for r in rows if r['variant']=='baseline'}
    for r in rows:groups[r['seed'],r['ratio'],r['track'],r['strong'],r['variant']].append(r)
    result=[]
    for (seed,ratio,track,strong,tag),a in sorted(groups.items()):
        times=[r['seconds'] for r in a]
        costs=[r['native_plus_construction'] for r in a if r.get('native_plus_construction') is not None]
        ratios=[r['seconds']/base[seed,ratio,track,strong,r['repetition']]['seconds'] for r in a
                if (seed,ratio,track,strong,r['repetition']) in base]
        result.append(dict(seed=seed,ratio=ratio,track=track,strong=strong,variant=tag,n=len(a),
             median_seconds=float(np.median(times)),q25_seconds=float(np.quantile(times,.25)),q75_seconds=float(np.quantile(times,.75)),
             median_pair_ratio=float(np.median(ratios)) if ratios else None,
             median_nodes=float(np.median([r['nodes'] for r in a])),
             median_cost_seconds=float(np.median(costs)) if costs else None,
             cost_q25_seconds=float(np.quantile(costs,.25)) if costs else None,
             cost_q75_seconds=float(np.quantile(costs,.75)) if costs else None,
             median_first_native= float(np.median([r['first_incumbent_seconds'] for r in a if r['first_incumbent_seconds'] is not None])) if any(r['first_incumbent_seconds'] is not None for r in a) else None,
             mean_construction=average(a,'construction_seconds'),
             mean_first_wall_plus_construction=average(a,'first_wall_plus_construction'),
             mean_wall_plus_construction=average(a,'wall_plus_construction')))
    return result


def scaling_confirmation():
    rows=[]
    for p in sorted((ROOT/'supplement_scaling120/results').glob('*/*/baseline.json')):
        raw=read(p)
        if raw.get('experiment')!='scaling120':continue
        _,mm,nn,ss,rr=p.parent.parent.name.split('_')
        obj=raw.get('objective');bound=raw.get('bound')
        rows.append({k:raw.get(k) for k in ['status','optimal','objective','bound','seconds','nodes',
             'num_vars','num_constraints','first_incumbent_seconds','iterations','root_bound']}|
             dict(sites=int(mm[1:]),customers=int(nn[1:]),seed=int(ss[1:]),ratio=int(rr[1:]),
                  protocol='scaling120',track=raw['track'],strong=raw['strong'],time_limit=raw['settings']['TimeLimit'],
                  file=str(p.relative_to(ROOT)),solver_gap=(obj-bound)/abs(obj) if obj is not None and bound is not None else None,
                  data_sha256=raw['data_sha256']))
    return rows


def analyze():
    gaps,primary,scaling,checks=collect()
    refs={(r['family'],r['seed'],r['ratio'],r['track']):r for r in gaps}
    rows,repeats=load_rows(refs)
    summary=summarize(rows);pairs=[]
    long_batches=[];long_batch_pairs=[]
    for batch in ['L120_initial','L120_extension','L120_final']:
        batch_rows=[x for x in rows if x['execution_batch']==batch]
        for r in summarize(batch_rows):
            long_batches.append(r | dict(execution_batch=batch,n_planned=3))
        for track,strong in MODELS:
            a=[r for r in batch_rows if (r['track'],r['strong'])==(track,strong)]
            baseline=[r for r in a if r['variant']=='baseline']
            for tag in VARIANTS:
                if tag!='baseline':
                    long_batch_pairs.append(dict(execution_batch=batch,protocol='long120',family='L',track=track,strong=strong,variant=tag)|
                        paired_metrics([r for r in a if r['variant']==tag],baseline))
    short_index={(r['seed'],r['ratio'],r['track'],r['strong'],r['variant']):r
                 for r in rows if r['protocol']=='primary10' and r['family']=='L'}
    budget_pairs=[]
    for r in rows:
        if r['protocol']!='long120':continue
        b=short_index[r['seed'],r['ratio'],r['track'],r['strong'],r['variant']]
        q={k:r[k] for k in ['seed','ratio','track','strong','variant','execution_batch']}
        for label,a in [('ten',b),('long',r)]:
            q.update({f'{label}_{k}':a.get(k) for k in ['file','time_limit','status','optimal','objective','bound',
                'nodes','seconds','first_incumbent_seconds','first_incumbent_objective','solver_gap']})
        budget_pairs.append(q)
    budget_summaries=[]
    for track,strong in MODELS:
        for variant in VARIANTS:
            long=[r for r in rows if r['protocol']=='long120' and
                  (r['track'],r['strong'],r['variant'])==(track,strong,variant)]
            paired=[(short_index[r['seed'],r['ratio'],track,strong,variant],r) for r in long]
            common=[(a,b) for a,b in paired if a['objective'] is not None and b['objective'] is not None]
            common_gaps=[(a,b) for a,b in common if a['solver_gap'] is not None and b['solver_gap'] is not None]
            q=dict(track=track,strong=strong,variant=variant,n_pairs=len(paired),
                   n_common_feasible=len(common),n_common_gap=len(common_gaps))
            for label,side in [('ten',0),('long',1)]:
                a=[p[side] for p in paired]
                q.update({label+'_feasible':sum(r['objective'] is not None for r in a),
                    label+'_optimal':sum(r['optimal'] for r in a),
                    label+'_mean_bound':average(a,'bound'),
                    label+'_n_bound':sum(r['bound'] is not None for r in a),
                    label+'_mean_objective_common':average([p[side] for p in common],'objective'),
                    label+'_mean_gap_common':average([p[side] for p in common_gaps],'solver_gap')})
            budget_summaries.append(q)
    for protocol,fam,track,strong in itertools.product(['primary10','long120'],['S','L'],['base','modular'],[False,True]):
        a=[r for r in rows if (r['protocol'],r['family'],r['track'],r['strong'])==(protocol,fam,track,strong)]
        if not a:continue
        b=[r for r in a if r['variant']=='baseline']
        for tag in VARIANTS:
            if tag!='baseline':
                pairs.append(dict(protocol=protocol,family=fam,track=track,strong=strong,variant=tag)|
                             paired_metrics([r for r in a if r['variant']==tag],b))
    roots=completed_roots(rows);repeat_stats=repeated_statistics(repeats)
    scaling120=scaling_confirmation()
    from audit_solver_logs import audit as log_audit
    markers,root_log_checks=log_audit(ROOT,rows,roots)
    model_pairs=formulation_comparisons(rows+repeats)
    start_rows=[r for r in rows+repeats if r['variant']=='mip_start']
    dest=ROOT/'results'
    for name,data in [('all_trials',rows),('grouped_results',summary),('paired_comparisons',pairs),('completed_roots',roots),
                      ('heuristic_accounting',start_rows),('repeated_trials',repeats),('repeat_statistics',repeat_stats),
                      ('formulation_comparisons',model_pairs),('long120_batch_summaries',long_batches),
                      ('long120_batch_comparisons',long_batch_pairs),('long120_budget_pairs',budget_pairs),
                      ('long120_budget_summaries',budget_summaries)]:
        write_csv(dest/f'{name}.csv',data)
    write_csv(dest/'scaling120.csv',scaling120)
    write_csv(dest/'log_marker_audit.csv',markers)
    write_csv(dest/'root_log_audit.csv',root_log_checks)
    extra_checks=[]
    for r in rows+repeats:
        if r['protocol']=='primary10':continue
        raw=read(ROOT/r['file']);case=r['file']
        extra_checks.append(dict(check='Supplement settings and prescribed budget',case=case,
             passed=all(raw['settings'][k]==v for k,v in (BASE|VARIANTS[r['variant']]).items())
                    and raw['settings']['TimeLimit']==(120 if r['protocol']=='long120' else 10)))
        if r['protocol']=='long120':
            previous=short_index[r['seed'],r['ratio'],r['track'],r['strong'],r['variant']]
            oldraw=read(ROOT/previous['file'])
            extra_checks.append(dict(check='Long-budget strategy run matches original input and one-factor controls',case=case,
                passed=raw['data_sha256']==oldraw['data_sha256']
                       and all(raw['settings'][k]==oldraw['settings'][k] for k in BASE|VARIANTS[r['variant']])))
            if r['root_complete'] and r.get('root_bound') is not None:
                extra_checks.append(dict(check='Completed long-budget root bound lies between its LP and certified IP upper bound',case=case,
                    passed=r['lp']-1e-4<=r['root_bound']<=r['ip_upper']+1e-4))
        extra_checks.append(dict(check='Supplement feasible incumbent or honest censoring',case=case,
             passed=raw.get('checks',{}).get('passed',False) if r['objective'] is not None else not r['optimal']))
        extra_checks.append(dict(check='Supplement bounds consistent with IP reference',case=case,
             passed=(r['bound'] is None or r['bound']<=r['ip_upper']+1e-4)
                    and (r['objective'] is None or r['objective']>=r['ip_lower']-1e-4)))
        if r['optimal']:
            extra_checks.append(dict(check='Supplement certified optimum agrees with reference',case=case,
                 passed=abs(r['objective']-r['ip_upper'])<=1e-4))
    plan=read(ROOT/'supplement/plan.json') if (ROOT/'supplement/plan.json').exists() else {}
    for rel,expected in plan.get('original_evidence_sha256',{}).items():
        import hashlib
        extra_checks.append(dict(check='Original evidence preserved byte for byte',case=rel,
             passed=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==expected))
    original_predictions=ROOT/'reference/original10s_tables/predictions.json'
    if original_predictions.exists():
        extra_checks.append(dict(check='Original pre-grid predictions unchanged',case='predictions.json',
             passed=(ROOT/'predictions.json').read_bytes()==original_predictions.read_bytes()))
    for r in scaling120:
        raw=read(ROOT/r['file']);case=r['file']
        old=next(x for x in scaling if (x['sites'],x['track'],x['strong'])==(r['sites'],r['track'],r['strong']))
        oldpath=ROOT/'results'/Path(r['file']).parent.parent.name/Path(r['file']).parent.name/'baseline.json'
        oldraw=read(oldpath)
        extra_checks.extend([
            dict(check='Scaling confirmation same input and prescribed controls',case=case,
                passed=r['data_sha256']==oldraw['data_sha256'] and r['time_limit']==120
                       and all(raw['settings'][k]==v for k,v in BASE.items())),
            dict(check='Scaling confirmation feasible incumbent or honest censoring',case=case,
                passed=raw.get('checks',{}).get('passed',False) if r['objective'] is not None else not r['optimal']),
            dict(check='Scaling confirmation cross-budget bounds compatible',case=case,
                passed=(r['objective'] is None or old['bound'] is None or old['bound']<=r['objective']+1e-4)
                       and (old['objective'] is None or r['bound'] is None or r['bound']<=old['objective']+1e-4))])
        if old['optimal'] and r['optimal']:
            extra_checks.append(dict(check='Scaling certified optima agree across budgets',case=case,
                passed=abs(old['objective']-r['objective'])<=1e-4))
    scaleplan=ROOT/'supplement_scaling120/plan.json'
    if scaleplan.exists():
        import hashlib
        for rel,h in read(scaleplan).get('existing_evidence_sha256',{}).items():
            extra_checks.append(dict(check='Version-3 numerical evidence preserved byte for byte',case=rel,
                passed=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h))
    extensionplan=ROOT/'supplement_L120_extension/plan.json'
    if extensionplan.exists():
        import hashlib
        for rel,h in read(extensionplan).get('existing_evidence_sha256',{}).items():
            extra_checks.append(dict(check='Version-4 numerical evidence preserved byte for byte',case=rel,
                passed=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h))
        oldenv=read(ROOT/'supplement/environment.json')
        newenv=read(ROOT/'supplement_L120_extension/environment.json')
        hardware_keys=['cpu_model','logical_cpus','affinity_cpus','memory_gib','platform',
                       'python','numpy','pyomo','gurobi','solver_threads','long_concurrency']
        extra_checks.append(dict(check='L120 extension uses matching recorded hardware/software and concurrency',
            case='supplement_L120_extension/environment.json',passed=all(oldenv[k]==newenv[k] for k in hardware_keys)))
        longrows=[r for r in rows if r['protocol']=='long120']
        longkeys=[(r['seed'],r['ratio'],r['track'],r['strong'],r['variant']) for r in longrows]
        extra_checks.append(dict(check='All L120 batches contain no duplicate model/setting/case cells',
            case='long120',passed=len(longkeys)==len(set(longkeys))))
    finalplan=ROOT/'supplement_L120_final/plan.json'
    if finalplan.exists():
        import hashlib
        for rel,h in read(finalplan).get('existing_evidence_sha256',{}).items():
            extra_checks.append(dict(check='Version-5 numerical evidence preserved byte for byte',case=rel,
                passed=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h))
        oldenv=read(ROOT/'supplement/environment.json')
        newenv=read(ROOT/'supplement_L120_final/environment.json')
        hardware_keys=['cpu_model','logical_cpus','affinity_cpus','memory_gib','platform',
                       'python','numpy','pyomo','gurobi','solver_threads','long_concurrency']
        extra_checks.append(dict(check='Final L120 batch matches initial hardware/software and concurrency',
            case='supplement_L120_final/environment.json',passed=all(oldenv[k]==newenv[k] for k in hardware_keys)))
    resume_path=ROOT/'supplement_L120_extension/resume_plan.json'
    if resume_path.exists():
        import hashlib
        resume=read(resume_path)
        for rel,h in resume['completed_native_sha256'].items():
            extra_checks.append(dict(check='Completed pre-restart L120 record preserved byte for byte',case=rel,
                passed=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h))
        original_environment=read(ROOT/'supplement_L120_extension/environment.json')
        resumed_environment=read(ROOT/'supplement_L120_extension/resume_environment.json')
        fields=['cpu_model','logical_cpus','affinity_cpus','memory_gib','platform',
                'python','numpy','pyomo','gurobi','solver_threads','long_concurrency']
        extra_checks.append(dict(check='Resumed L120 run matches recorded hardware/software/concurrency',
            case='supplement_L120_extension/resume_environment.json',
            passed=all(original_environment[k]==resumed_environment[k] for k in fields)))
    for r in root_log_checks:
        raw=read(ROOT/r['source_file']);samples=raw.get('root_samples',[])
        extra_checks.append(dict(check='Representative root measurement matches retained callback or root proof',case=r['source_file'],
            passed=(abs(raw['root_bound']-samples[-1]['bound'])<=1e-7 if samples else
                    raw['optimal'] and raw['nodes']<=1 and abs(raw['root_bound']-raw['bound'])<=1e-7)))
        extra_checks.append(dict(check='Representative root callback matches an identified adjacent log state',case=r['source_file'],
            passed=r['matches_cut_stage_display'] or r['matches_departure_display']))
    allchecks=checks+extra_checks
    write_csv(dest/'consistency_checks.csv',allchecks)
    coverage=read(dest/'coverage.json')
    coverage.update(long120_runs=sum(r['protocol']=='long120' for r in rows),
        long120_optimal=sum(r['protocol']=='long120' and r['optimal'] for r in rows),
        long120_feasible=sum(r['protocol']=='long120' and r['objective'] is not None for r in rows),
        long120_limited=sum(r['protocol']=='long120' and r['status']=='time_limit' for r in rows),
        long120_retained_runs=sum(r['execution_batch']=='L120_initial' for r in rows),
        long120_extension_runs=sum(r['execution_batch']=='L120_extension' for r in rows),
        long120_extension_optimal=sum(r['execution_batch']=='L120_extension' and r['optimal'] for r in rows),
        long120_extension_feasible=sum(r['execution_batch']=='L120_extension' and r['objective'] is not None for r in rows),
        long120_extension_limited=sum(r['execution_batch']=='L120_extension' and r['status']=='time_limit' for r in rows),
        long120_final_runs=sum(r['execution_batch']=='L120_final' for r in rows),
        long120_final_optimal=sum(r['execution_batch']=='L120_final' and r['optimal'] for r in rows),
        long120_final_feasible=sum(r['execution_batch']=='L120_final' and r['objective'] is not None for r in rows),
        long120_final_limited=sum(r['execution_batch']=='L120_final' and r['status']=='time_limit' for r in rows),
        repeated_runs=len(repeats),repeated_optimal=sum(r['optimal'] for r in repeats),
        scaling120_measured=len(scaling120),scaling120_optimal=sum(r['optimal'] for r in scaling120),
        scaling120_feasible=sum(r['objective'] is not None for r in scaling120),
        scaling120_limited=sum(r['status']=='time_limit' for r in scaling120),
        root_log_comparisons=len(root_log_checks),
        checks=len(allchecks),checks_passed=sum(r['passed'] for r in allchecks),
        audited_vectors=sum(r['check']=='Independent saved-vector feasibility and cost audit' for r in checks))
    (dest/'coverage.json').write_text(json.dumps(coverage,indent=2)+'\n')
    print(json.dumps(coverage,indent=2))
    return dict(gaps=gaps,rows=rows,repeats=repeats,summary=summary,pairs=pairs,roots=roots,model_pairs=model_pairs,
                repeat_stats=repeat_stats,scaling=scaling,scaling120=scaling120,markers=markers,
                root_log_checks=root_log_checks,long_batches=long_batches,long_batch_pairs=long_batch_pairs,budget_pairs=budget_pairs,
                budget_summaries=budget_summaries,
                checks=allchecks,coverage=coverage)


if __name__=='__main__':analyze()
