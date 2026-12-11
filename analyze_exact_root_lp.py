"""Audit fresh root relaxation vectors and build full-precision result tables."""
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path

import numpy as np
from run_part3 import ROOT, BASE, VARIANTS, family, data_hash
from analysis_part3 import root_measures, average
from collect_results import write_csv

DEST=ROOT/'root_lp_measurements/runs'


def analyze(require_complete=True, *, variants=('all_cuts','implied_cuts'),
            destination=DEST, prefix='exact_root_lp',
            preservation_manifest=ROOT/'root_lp_measurements/original_native_sha256.json'):
    references={(r['family'],int(r['seed']),int(r['ratio']),r['track']):r
                for r in csv.DictReader((ROOT/'results/gaps.csv').open())}
    historical={(r['family'],int(r['seed']),int(r['ratio']),r['track'],r['strong']=='True',r['variant']):r
                for r in csv.DictReader((ROOT/'results/completed_roots.csv').open())}
    rows=[];checks=[];instances={}
    expected=list(itertools.product(['S','L'],[701,702,703],[2,4,8],['base','modular'],[False,True],variants))
    for fam,seed,ratio,track,strong,tag in expected:
        path=destination/f'{fam}_s{seed}_r{ratio}'/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
        if not path.exists():continue
        raw=json.loads(path.read_text());ref=references[fam,seed,ratio,track]
        if (fam,seed,ratio) not in instances:instances[fam,seed,ratio]=family(fam,ratio,seed)
        inst=instances[fam,seed,ratio]
        z=raw.get('root_lp_objective');old=historical[fam,seed,ratio,track,strong,tag]
        lp=float(ref['strong_lp' if strong else 'original_lp']);lower=float(ref['ip_lower']);upper=float(ref['ip_upper'])
        q=dict(family=fam,seed=seed,ratio=ratio,track=track,strong=strong,variant=tag,
               lp=lp,ip_lower=lower,ip_upper=upper,root_lp_objective=z,
               fresh_global_proxy=raw.get('root_bound'),
               root_lp_minus_fresh_proxy=z-raw['root_bound'] if z is not None and raw.get('root_bound') is not None else None,
               historical_proxy=float(old['root_bound']) if old['root_bound'] else None,
               historical_proxy_source=old['source_file'],
               strong_lp=float(ref['strong_lp']),
               root_lp_minus_linked_lp=z-float(ref['strong_lp']) if z is not None else None,
               root_complete=raw['root_complete'],status=raw['status'],root_lp_samples=len(raw['root_samples']),
               diagnostic_seconds=raw['seconds'],diagnostic_limit=raw['settings']['TimeLimit'],
               diagnostic_nodes=raw['nodes'],file=str(path.relative_to(ROOT)),
               vector_file=str((path.parent/raw['root_lp_vector_file']).relative_to(ROOT)) if z is not None else None)
        q.update(root_measures(lp,z,lower,upper));rows.append(q)
        def check(name,passed):checks.append(dict(check=name,file=str(path.relative_to(ROOT)),passed=bool(passed)))
        check('Same immutable instance as archived experiment',raw['data_sha256']==data_hash(inst))
        check('Single-factor settings and common root-only budget',raw['settings']==BASE|VARIANTS[tag]|dict(TimeLimit=300.0))
        check('Completed root with direct relaxation objective',raw['root_complete'] and z is not None)
        if z is None:continue
        last=raw['root_samples'][-1]
        check('Last optimal root callback, not incumbent or global bound',last['node_status']==2 and last['explored_nodes']==0
              and z==last['root_lp_objective'])
        witness=raw.get('root_end_witness')
        check('Root passage or optimal termination follows the last sample',
              (witness is not None and witness['nodes']>=1 and witness['seconds']>=last['seconds']) or raw['optimal'])
        vector_path=ROOT/q['vector_file']
        check('Saved relaxation-vector hash',hashlib.sha256(vector_path.read_bytes()).hexdigest()==raw['root_lp_vector_sha256'])
        with np.load(vector_path,allow_pickle=False) as vector:
            c=vector['objective_coefficients'];x=vector['values'];constant=float(vector['objective_constant'])
            shipping=vector['shipments'];small=vector['small'];large=vector['large']
            obj=math.fsum(float(a)*float(b) for a,b in zip(c,x))+constant
            cost=np.array([[inst['c'][i,j] for j in inst['J']] for i in inst['I']])
            independent=float(np.sum(cost*shipping)+np.dot(inst['f'],small)+np.dot(inst['f2'],large))
            check('Full objective reconstruction from saved node vector',len(c)==len(x) and abs(obj-z)<=1e-7 and abs(independent-z)<=1e-5)
            check('Node vector respects demand and capacity constraints',np.max(np.abs(shipping.sum(axis=0)-inst['d']))<=1e-5
                  and np.max(shipping.sum(axis=1)-np.asarray(inst['q'])*small-np.asarray(inst['q2'])*large)<=1e-5)
            check('Relaxed variable domains and mode exclusivity',min(shipping.min(),small.min(),large.min())>=-1e-5
                  and np.max(small+large)<=1+1e-5)
            check('Link constraints when included',not strong or np.max(shipping-np.asarray(inst['d'])[None,:]*(small+large)[:,None])<=1e-5)
        check('Post-cut LP lies between initial LP and certified IP reference',lp-1e-4<=z<=upper+1e-4)
    groups=[]
    for fam,track,strong,tag in itertools.product(['S','L'],['base','modular'],[False,True],variants):
        r=[x for x in rows if (x['family'],x['track'],x['strong'],x['variant'])==(fam,track,strong,tag)]
        groups.append(dict(family=fam,track=track,strong=strong,variant=tag,n=len(r),
            n_measured=sum(x['root_lp_objective'] is not None for x in r),
            mean_root_lp=average(r,'root_lp_objective'),mean_fresh_proxy=average(r,'fresh_global_proxy'),
            mean_root_gap_lower=average(r,'root_gap_lower'),mean_root_gap_upper=average(r,'root_gap_upper'),
            mean_closure_lower=average(r,'closure_lower'),mean_closure_upper=average(r,'closure_upper'),
            closure_valid=sum(x['closure_lower'] is not None and x['closure_upper'] is not None for x in r),
            mean_diagnostic_seconds=average(r,'diagnostic_seconds')))
    frozen=json.loads(preservation_manifest.read_text())
    for rel,h in frozen.items():checks.append(dict(check='Uploaded native evidence unchanged byte for byte',file=rel,
        passed=(ROOT/rel).is_file() and hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h))
    write_csv(ROOT/f'results/{prefix}.csv',rows);write_csv(ROOT/f'results/{prefix}_grouped.csv',groups)
    write_csv(ROOT/f'results/{prefix}_checks.csv',checks)
    summary=dict(planned=len(expected),completed=len(rows),measured=sum(r['root_lp_objective'] is not None for r in rows),
        checks=len(checks),checks_passed=sum(c['passed'] for c in checks),native_files_preserved=len(frozen),
        differs_from_same_callback_global_proxy=sum(abs(r['root_lp_minus_fresh_proxy'])>1e-5 for r in rows if r['root_lp_minus_fresh_proxy'] is not None),
        differs_from_historical_proxy=sum(abs(r['root_lp_objective']-r['historical_proxy'])>1e-5 for r in rows
            if r['root_lp_objective'] is not None and r['historical_proxy'] is not None),
        maximum_independent_objective_error=max([0.]+[json.loads((ROOT/r['file']).read_text()).get('root_lp_audit',{}).get('objective_reconstruction_error',0.) for r in rows]))
    (ROOT/f'results/{prefix}_coverage.json').write_text(json.dumps(summary,indent=2)+'\n')
    if require_complete:
        assert summary['completed']==summary['measured']==len(expected),summary
        assert summary['checks']==summary['checks_passed'],[c for c in checks if not c['passed']][:5]
    return dict(rows=rows,groups=groups,checks=checks,coverage=summary)


if __name__=='__main__':print(json.dumps(analyze()['coverage'],indent=2))
