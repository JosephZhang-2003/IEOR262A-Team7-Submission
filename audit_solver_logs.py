"""Independent, display-precision-aware checks of native log evidence."""
from decimal import Decimal,InvalidOperation
import math
from pathlib import Path
import re


def number(token):
    try:v=float(token.replace(',',''))
    except (ValueError,AttributeError):return None
    return v if math.isfinite(v) and abs(v)<1e90 else None


def display_tolerance(token):
    """Half of the printed last place, including scientific notation."""
    try:return max(1e-7,.50001*10.**Decimal(token.replace(',','')).as_tuple().exponent)
    except (InvalidOperation,OverflowError):return 1e-7


def progress_rows(text):
    result=[]
    for lineno,line in enumerate(text.splitlines(),1):
        parts=line.split();marker=''
        if parts and parts[0] in ['H','*']:marker=parts.pop(0)
        if len(parts)<7 or not parts[0].isdigit() or not parts[1].isdigit():continue
        if not re.fullmatch(r'\d+(?:\.\d+)?[smh]',parts[-1]):continue
        bound=number(parts[-4])
        if bound is None:continue
        result.append(dict(line=lineno,marker=marker,nodes=int(parts[0]),unexplored=int(parts[1]),
            incumbent=number(parts[-5]),bound=bound,bound_token=parts[-4],
            displayed_time=parts[-1],node_objective=number(parts[2]) if len(parts)>7 else None))
    return result


def log_markers(text):
    progress=progress_rows(text)
    return dict(h_marker_count=sum(r['marker']=='H' for r in progress),
                branching_marker_count=sum(r['marker']=='*' for r in progress),
                found_heuristic_messages=len(re.findall(r'^Found heuristic solution:',text,re.M)),
                norel_named_messages=len(re.findall(r'(?i)NoRel',text)))


def root_log_comparison(raw,text):
    """A sparse progress log may omit the exact last callback observation."""
    bound=raw.get('root_bound');samples=raw.get('root_samples',[])
    result=dict(callback_root_bound=bound,callback_source=raw.get('root_bound_source'),
        callback_last_sample=samples[-1]['bound'] if samples else None,
        callback_sample_count=len(samples),log_bound=None,log_line=None,
        log_bound_token=None,display_tolerance=None,comparison='not_printed',difference=None,
        departure_bound=None,departure_bound_token=None,departure_log_line=None,departure_open_children=None,departure_minus_callback=None,
        matches_cut_stage_display=False,matches_departure_display=False)
    if bound is None:result['comparison']='no_callback_bound';return result
    atroot=[]
    for r in progress_rows(text):
        if r['nodes']>0:break
        atroot.append(r)
    if raw.get('root_bound_source')=='optimality established at root':
        lines=text.splitlines()
        matches=[(i+1,re.search(r'Best objective [^,]+, best bound ([^,]+),',s)) for i,s in enumerate(lines)]
        matches=[(i,m) for i,m in matches if m]
        if matches:
            lineno,m=matches[-1];token=m.group(1).strip()
            atroot=[dict(bound=number(token),bound_token=token,line=lineno)]
    children=[r for r in atroot if r.get('unexplored',0)>0]
    if children:
        departure=children[-1]
        result.update(departure_bound=departure['bound'],departure_log_line=departure['line'],
                      departure_bound_token=departure['bound_token'],
                      departure_open_children=departure['unexplored'],departure_minus_callback=departure['bound']-bound)
    cut_phase=[r for r in atroot if r.get('unexplored',0)==0]
    if cut_phase:
        last=cut_phase[-1];tol=display_tolerance(last['bound_token']);delta=bound-last['bound']
        result.update(log_bound=last['bound'],log_line=last['line'],log_bound_token=last['bound_token'],
             display_tolerance=tol,difference=delta,
             matches_cut_stage_display=abs(delta)<=tol)
    if children:
        result['matches_departure_display']=abs(bound-departure['bound'])<=display_tolerance(departure['bound_token'])
    if result['matches_cut_stage_display'] and result['matches_departure_display']:result['comparison']='matches_both_stages'
    elif result['matches_cut_stage_display']:result['comparison']='matches_cut_stage'
    elif result['matches_departure_display']:result['comparison']='matches_departure'
    elif cut_phase and children:
        low=min(last['bound'],departure['bound']);high=max(last['bound'],departure['bound'])
        tol=max(display_tolerance(last['bound_token']),display_tolerance(departure['bound_token']))
        result['comparison']='between_progress_snapshots' if low-tol<=bound<=high+tol else 'outside_logged_range'
    return result


def audit(root,rows,completed_roots):
    """All strategy markers; fixed representative root checks with source paths."""
    root=Path(root);markers=[];root_checks=[]
    for r in rows:
        p=root/r['file'];log=p.with_suffix('.log')
        text=log.read_text(errors='replace') if log.exists() else ''
        import json
        raw=json.loads(p.read_text())
        markers.append({k:r[k] for k in ['protocol','family','seed','ratio','track','strong','variant','file']}|
            dict(log_file=str(log.relative_to(root)),heuristics=raw['settings']['Heuristics'],
                 mip_focus=raw['settings'].get('MIPFocus',0))|
            log_markers(text))
    selected={('S',701,4),('L',701,4)}
    for r in completed_roots:
        if (r['family'],r['seed'],r['ratio']) not in selected or r['variant']=='heuristics':continue
        if not r.get('source_file'):continue
        import json
        p=root/r['source_file'];raw=json.loads(p.read_text());log=p.with_suffix('.log')
        root_checks.append({k:r[k] for k in ['family','seed','ratio','track','strong','variant','root_source','source_file']}|
                           dict(log_file=str(log.relative_to(root)),root_complete=True)|
                           root_log_comparison(raw,log.read_text(errors='replace')))
    return markers,root_checks
