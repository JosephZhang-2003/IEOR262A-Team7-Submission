"""Build a six-page main report and evidence appendices from stratified data."""
import collections
import itertools
import json
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from analysis_part3 import analyze, average, MODELS, root_measures, discovery_curve
from run_part3 import ROOT, VARIANTS

NAMES={('base',False):'CFL',('base',True):r'CFL$^+$',
       ('modular',False):'C',('modular',True):r'C$^+$'}
LABELS=dict(zip(VARIANTS,['Baseline','Heuristics=.05','VarBranch=2','VarBranch=3',
                         'Own start','MIPFocus=1','MIPFocus=3','Cuts=2','ImpliedCuts=2']))
SHORT=dict(zip(VARIANTS,['Baseline','Heur .05','Most frac.','Strong','Own start','Focus 1','Focus 3','All cuts','Implied']))


def pick(rows,**criteria):return [r for r in rows if all(r.get(k)==v for k,v in criteria.items())]
def avg(rows,key):return average(rows,key)
def fmt(x,d=2):
    if x is None:return '--'
    if abs(x)<.5*10**(-d):x=0.
    return f'{x:,.{d}f}'


def milliseconds(seconds,d=2):
    if seconds is None:return '--'
    value=1000*seconds
    if 0<value<.5*10**(-d):return '$<'+fmt(10**(-d),d)+'$'
    return fmt(value,d)


def tex_text(s):
    escapes={'\\':r'\textbackslash{}','&':r'\&','%':r'\%','$':r'\$','#':r'\#',
             '_':r'\_','{':r'\{','}':r'\}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}
    return ''.join(escapes.get(ch,ch) for ch in s)


def interval(lo,hi,d=2,scale=1):
    if lo is None or hi is None:return '--'
    lo*=scale;hi*=scale
    if abs(hi-lo)<1e-6:return fmt(lo,d)
    unit=10**d
    return f'[{fmt(math.floor(lo*unit)/unit,d)}, {fmt(math.ceil(hi*unit)/unit,d)}]'


def table(cols,header,rows,size=r'\small'):
    return '{'+size+'\n'+r'\begin{center}\setlength{\tabcolsep}{4pt}\renewcommand{\arraystretch}{1.04}'+'\n'+r'\begin{tabular}{@{}'+cols+r'@{}}\toprule'+'\n'+header+r'\\\midrule'+'\n'+'\n'.join(' & '.join(map(str,r))+r'\\' for r in rows)+'\n'+r'\bottomrule\end{tabular}\end{center}'+'\n}'


def fo(a):
    return f"{sum(r['objective'] is not None for r in a)}/{sum(r['optimal'] for r in a)}"


def nt(r):return fmt(r.get('mean_nodes'),1)+' / '+fmt(r.get('mean_seconds'),3)


def longtable(cols,header,lines,size='7.7',leading='9.1'):
    return (r'\begingroup'+f'\n\\fontsize{{{size}}}{{{leading}}}\\selectfont\n'+
        r'\setlength{\tabcolsep}{3pt}\begin{longtable}{@{}'+cols+r'@{}}\toprule'+'\n'+
        header+r'\\\midrule\endfirsthead'+'\n'+r'\toprule '+header+r'\\\midrule\endhead\bottomrule\endfoot'+'\n'+
        '\n'.join(' & '.join(map(str,r))+r'\\' for r in lines)+'\n'+r'\end{longtable}\endgroup')


def step_data(raw):
    n=[];u=[];l=[];bu=math.inf;bl=-math.inf
    for e in raw['trace']:
        if e['incumbent'] is not None:bu=min(bu,e['incumbent'])
        if e['bound'] is not None:bl=max(bl,e['bound'])
        n.append(e['nodes']);u.append(bu/1000 if math.isfinite(bu) else np.nan);l.append(bl/1000 if math.isfinite(bl) else np.nan)
    n.append(raw['nodes'])
    u.append(min(bu,raw['objective'])/1000 if raw['objective'] is not None else np.nan)
    l.append(max(bl,raw['bound'])/1000 if raw['bound'] is not None else np.nan)
    return n,u,l


def search_figure(folder,case,target,zoom):
    if zoom:
        fig,axes=plt.subplots(1,2,figsize=(7.05,2.4))
        fig.subplots_adjust(left=.08,right=.99,top=.9,bottom=.29,wspace=.27)
    else:
        fig,axes=plt.subplots(2,2,figsize=(7.05,4.05))
        fig.subplots_adjust(left=.08,right=.99,top=.93,bottom=.24,hspace=.80,wspace=.27)
    handles={}
    for ax,(track,strong) in zip(axes.flat,MODELS):
        roots=[];ends=[]
        for tag,shade in [('baseline','0'),('focus_feasible','.4'),('focus_bound','.7')]:
            p=folder/case/f"{track}_{'strong' if strong else 'original'}"/f'{tag}.json'
            if not p.exists():continue
            r=json.loads(p.read_text());n,u,l=step_data(r)
            if any(np.isfinite(u)):
                line,=ax.step(n,u,where='post',color=shade,lw=1,label=SHORT[tag]+' UB')
                handles.setdefault(line.get_label(),line)
            if any(np.isfinite(l)):
                line,=ax.step(n,l,where='post',color=shade,lw=1,ls='--',label=SHORT[tag]+' LB')
                handles.setdefault(line.get_label(),line)
            if r['root_bound'] is not None:roots.append(r['root_bound']/1000)
            if r['objective'] is not None:ends.append(r['objective']/1000)
        if zoom and roots and ends:
            lo=min(roots);hi=max(ends);pad=max(1.,.08*(hi-lo));ax.set_ylim(lo-pad,hi+pad)
        ax.set_title(NAMES[track,strong],fontsize=9)
        ax.set_xlabel('Nodes explored',fontsize=8);ax.set_ylabel('Objective / 1,000',fontsize=8)
        ax.tick_params(labelsize=7);ax.grid(alpha=.18)
    if handles:fig.legend(list(handles.values()),list(handles),loc='lower center',bbox_to_anchor=(.53,.005),ncol=3,fontsize=7)
    fig.savefig(ROOT/'figures'/f'{target}.pdf');fig.savefig(ROOT/'figures'/f'{target}.png',dpi=170);plt.close(fig)


def discovery_figure(rows,protocol,target):
    a=pick(rows,protocol=protocol,family='L');budget=10 if protocol=='primary10' else 120
    fig,axes=plt.subplots(2,2,figsize=(7.05,4.1),layout='constrained')
    for ax,(track,strong) in zip(axes.flat,MODELS):
        for tag,shade,style in [('baseline','0','-'),('heuristics','.25','--'),('mip_start','.5','-.'),('focus_feasible','.65',':'),('focus_bound','.8','-')]:
            rr=pick(a,track=track,strong=strong,variant=tag)
            x,y=discovery_curve(rr,budget)
            if not x:continue
            ax.step(x,y,where='post',color=shade,ls=style,lw=1.1,label=SHORT[tag])
        horizon=max([budget,*[r['first_incumbent_seconds'] for r in a if r['first_incumbent_seconds'] is not None]])
        ax.set(title=NAMES[track,strong],xlabel='Solver seconds',ylabel='Fraction with incumbent',xlim=(0,horizon),ylim=(-.02,1.04))
        ax.grid(alpha=.18);ax.legend(fontsize=6,ncol=2,loc='lower right')
    fig.savefig(ROOT/'figures'/f'{target}.pdf');plt.close(fig)


def figures(data):
    plt.rcParams.update({'font.family':'serif','font.size':9,'mathtext.fontset':'cm','pdf.fonttype':42})
    search_figure(ROOT/'results','S_s701_r4','search_S_detail',True)
    search_figure(ROOT/'results','S_s701_r4','search_S_full',False)
    search_figure(ROOT/'results','L_s701_r4','search_L10_full',False)
    search_figure(ROOT/'supplement/long120/results','L_s702_r4','search_L120_full',False)
    search_figure(ROOT/'supplement_L120_extension/long120/results','L_s701_r4','search_L120_extension_full',False)
    search_figure(ROOT/'results','L_s701_r8','search_L10_final_full',False)
    search_figure(ROOT/'supplement_L120_final/long120/results','L_s701_r8','search_L120_final_full',False)
    discovery_figure(data['rows'],'primary10','discovery10')
    discovery_figure(data['rows'],'long120','discovery120')
    fig,axes=plt.subplots(1,2,figsize=(7.05,2.45),layout='constrained')
    sizes=np.array([20,40,60,80,100])
    axes[0].plot(sizes,2.**sizes,'--',color='.55',label=r'$2^{|I|}$ enumeration')
    for (track,strong),marker in zip(MODELS,['o','s','^','D']):
        rr=sorted(pick(data['scaling'],track=track,strong=strong),key=lambda r:r['sites'])
        for ax,k in zip(axes,['nodes','seconds']):
            a=[r for r in rr if r.get(k) is not None]
            ax.plot([r['sites'] for r in a],[max(r[k],1 if k=='nodes' else 1e-4) for r in a],
                    color='.2' if track=='base' else '.6',lw=.7,marker=marker,ms=4,markerfacecolor='white',markeredgecolor='black',
                    label=NAMES[track,strong])
            b=[r for r in a if not r['optimal']]
            ax.scatter([r['sites'] for r in b],[max(r[k],1 if k=='nodes' else 1e-4) for r in b],marker='x',color='black',s=28,zorder=5)
    for ax,label in zip(axes,['Nodes / enumeration patterns','Solver seconds']):
        ax.set_yscale('log');ax.set(xlabel='Sites |I|',ylabel=label,xticks=sizes,xlim=(15,105));ax.grid(alpha=.18);ax.legend(fontsize=7,ncol=2)
    fig.savefig(ROOT/'figures/scaling.pdf');fig.savefig(ROOT/'figures/scaling.png',dpi=170);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(7.05,2.45),layout='constrained')
    axes[0].plot(sizes,2.**sizes,'--',color='.55',label=r'$2^{|I|}$ enumeration')
    for (track,strong),marker in zip(MODELS,['o','s','^','D']):
        rr=sorted(pick(data['scaling120'],track=track,strong=strong),key=lambda r:r['sites'])
        for ax,k in zip(axes,['nodes','seconds']):
            a=[r for r in rr if r.get(k) is not None]
            ax.plot([r['sites'] for r in a],[max(r[k],1 if k=='nodes' else 1e-4) for r in a],
                color='.2' if track=='base' else '.6',lw=.7,marker=marker,ms=4,
                markerfacecolor='white',markeredgecolor='black',label=NAMES[track,strong])
            limited=[r for r in a if not r['optimal']]
            ax.scatter([r['sites'] for r in limited],[max(r[k],1 if k=='nodes' else 1e-4) for r in limited],
                       marker='x',color='black',s=28,zorder=5)
    for ax,label in zip(axes,['Nodes / enumeration patterns','Solver seconds']):
        ax.set_yscale('log');ax.set(xlabel='Sites |I|',ylabel=label,xticks=sizes,xlim=(15,105))
        ax.grid(alpha=.18);ax.legend(fontsize=7,ncol=2)
    fig.savefig(ROOT/'figures/scaling120.pdf');fig.savefig(ROOT/'figures/scaling120.png',dpi=170);plt.close(fig)
    # Keep enumeration in the required overview, and separate the measured trees here.
    fig,axes=plt.subplots(1,2,figsize=(7.05,2.85),layout='constrained')
    for ax,field,title in zip(axes,['scaling','scaling120'],['10-second budget','120-second budget']):
        for (track,strong),marker,style in zip(MODELS,['o','s','^','D'],['-','--','-.',':']):
            rr=sorted(pick(data[field],track=track,strong=strong),key=lambda r:r['sites'])
            ax.plot([r['sites'] for r in rr],[max(r['nodes'],1) for r in rr],
                color='.15' if track=='base' else '.5',ls=style,lw=1.,marker=marker,ms=4.5,
                markerfacecolor='white',markeredgecolor='black',label=NAMES[track,strong])
            limited=[r for r in rr if not r['optimal']]
            ax.scatter([r['sites'] for r in limited],[max(r['nodes'],1) for r in limited],marker='x',color='black',s=35,zorder=5)
        ax.set_yscale('log');ax.set(xlabel='Sites |I|',ylabel='Explored nodes',title=title,xticks=sizes,xlim=(15,105))
        ax.grid(alpha=.2);ax.legend(fontsize=8,ncol=2)
    fig.savefig(ROOT/'figures/scaling_nodes_only.pdf');fig.savefig(ROOT/'figures/scaling_nodes_only.png',dpi=180);plt.close(fig)


def make():
    d=analyze()
    from analyze_exact_root_lp import analyze as exact_root_analysis
    exact=exact_root_analysis();d['exact_roots']=exact
    from analyze_b_root_lp import analyze as b_root_analysis
    exact_b=b_root_analysis();d['baseline_heuristic_roots']=exact_b
    from analyze_interpretation import analyze as interpretation_analysis
    interpretation=interpretation_analysis();d['interpretation']=interpretation
    figures(d)
    rows=d['rows'];summ=d['summary'];pairs=d['pairs'];gaps=d['gaps'];roots=d['roots'];scaling=d['scaling'];c=d['coverage']
    tokens={};rr=[]
    for fam,track,ratio in itertools.product(['S','L'],['base','modular'],[2,4,8]):
        a=pick(gaps,family=fam,track=track,ratio=ratio)
        rr.append([fam,'CFL' if track=='base' else 'C',ratio,
             interval(avg(a,'original_gap_lower'),avg(a,'original_gap_upper'),scale=100),
             interval(avg(a,'strong_gap_lower'),avg(a,'strong_gap_upper'),scale=100)])
    tokens['GAPS']=table('llrrr',r'Family & Track & Ratio & Original gap (\%) & Linked gap (\%)',rr)
    rr=[]
    for tag in ['heuristics','most_fractional','strong_branching','mip_start']:
        cells=[]
        for track,strong in MODELS:
            a=pick(pairs,protocol='primary10',family='S',track=track,strong=strong,variant=tag)
            q=a[0] if a else {}
            cells.append(f"{q.get('node_wins_on_common_optimal',0)}/{q.get('n_common_optimal',0)}; {q.get('time_wins_on_common_optimal',0)}/{q.get('n_common_optimal',0)}")
        rr.append([SHORT[tag],*cells])
    tokens['S_PAIRED']=table('lrrrr',r'Setting & CFL & CFL$^+$ & C & C$^+$',rr)
    rr=[]
    for track,strong in MODELS:
        rr.append([NAMES[track,strong],*[fo(pick(rows,protocol='primary10',family='L',track=track,strong=strong,variant=tag)) for tag in ['baseline','heuristics','mip_start','focus_feasible','focus_bound']]])
    tokens['L_FEASIBILITY']=table('lrrrrr',r'Model & Baseline & Heur .05 & Own start & Focus 1 & Focus 3',rr)
    rr=[]
    for track,strong in MODELS:
        cells=[]
        for fam in ['S','L']:
            pair=[]
            for tag in ['baseline','heuristics']:
                a=pick(exact_b['rows'],family=fam,track=track,strong=strong,variant=tag)
                pair.append(interval(avg(a,'root_gap_lower'),avg(a,'root_gap_upper'),scale=100))
            cells.append(pair[0]+r' $\to$ '+pair[1])
        rr.append([NAMES[track,strong],*cells])
    tokens['BASE_ROOT_GAPS']=table('lrr',r'Model & S root LP gap, baseline $\to$ heur. (\%) & L root LP gap, baseline $\to$ heur. (\%)',rr)
    tokens['B_ROOT_N']=str(exact_b['coverage']['measured'])
    tokens['B_ROOT_CHECKS']=str(exact_b['coverage']['checks_passed'])
    b_index={(r['family'],r['seed'],r['ratio'],r['track'],r['strong']):r for r in exact_b['rows'] if r['variant']=='baseline'}
    b_pairs=[(b_index[r['family'],r['seed'],r['ratio'],r['track'],r['strong']],r) for r in exact_b['rows'] if r['variant']=='heuristics']
    tokens['B_ROOT_EQUAL']=str(sum(abs(a['root_lp_objective']-b['root_lp_objective'])<=1e-5 for a,b in b_pairs))
    tokens['B_ROOT_PAIR_N']=str(len(b_pairs))
    rr=[]
    for r in exact_b['rows']:
        raw=json.loads((ROOT/r['file']).read_text())
        rr.append([f"{r['family']}/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],SHORT[r['variant']],
            fmt(r['root_lp_objective'],8),interval(r['root_gap_lower'],r['root_gap_upper'],3,100),
            fmt(r['fresh_global_proxy'],8),fmt(raw['root_samples'][-1]['seconds'],3)])
    tokens['B_ROOT_DETAIL_APPENDIX']=longtable('lllrrrr',r'Case & Model & Setting & Final root LP & LP gap \% & Global-bound proxy & Root sample s',rr,'8','9.8')
    rr=[]
    for r in interpretation['exceptions']:
        rr.append([r['case']+', '+('C$^+$' if r['model']=='C+' else 'C'),
            fmt(r['first_root_lp'],8),fmt(r['baseline_last'],8),fmt(r['heuristic_last'],8),fmt(r['difference'],8)])
    tokens['ROOT_EXCEPTION_COMPARISON']=table('lrrrr',r'Case/model & Common first LP & Last: baseline & Last: heur. & H $-$ B',rr)
    rr=[]
    for r in interpretation['callbacks']:
        rr.append([r['case']+', '+('C$^+$' if r['model']=='C+' else 'C'),
            'B' if r['setting']=='baseline' else 'H',r['sample'],fmt(r['root_lp'],8),fmt(r['global_bound'],8),fmt(1000*r['seconds'],3)])
    tokens['ROOT_EXCEPTION_CALLBACKS']=table('llrrrr',r'Case/model & Setting & Snapshot & Root LP & Global bound & Native ms',rr)
    rr=[]
    for protocol,label in [('primary10','10 s, $n=9$'),('long120','120 s, $n=9$')]:
        for track,strong in MODELS:
            cells=[fo(pick(rows,protocol=protocol,family='L',track=track,strong=strong,variant=tag)) for tag in ['baseline','focus_feasible','focus_bound']]
            rr.append([label,NAMES[track,strong],*cells])
    tokens['FOCUS_COUNTS']=table('llrrr',r'Budget / planned cases & Model & Baseline F/O & Focus 1 F/O & Focus 3 F/O',rr)
    rr=[]
    example={r['variant']:r for r in pick(rows,protocol='primary10',family='S',seed=701,ratio=4,track='base',strong=False)}
    for tag in ['baseline','focus_feasible','focus_bound']:
        r=example[tag]
        rr.append([SHORT[tag],milliseconds(r['first_incumbent_seconds']),fmt(r['first_incumbent_objective'],2),
                   milliseconds(r['first_one_percent_seconds']),milliseconds(r['seconds']),fmt(r['nodes'],0)])
    tokens['FOCUS_EXAMPLE']=table('lrrrrr',r'Setting & First ms & First feasible cost & $T_{1\%}$ ms & Proof ms & Nodes',rr)
    tokens['FOCUS_EX_OPTIMUM']=fmt(example['baseline']['ip_upper'],2)
    for token,tag,key,kind in [
        ('HEUR_FIRST_MS','heuristics','first_incumbent_seconds','ms'),
        ('BASE_FIRST_MS','baseline','first_incumbent_seconds','ms'),
        ('HEUR_FIRST_COST','heuristics','first_incumbent_objective','cost'),
        ('BASE_FIRST_COST','baseline','first_incumbent_objective','cost'),
        ('HEUR_EX_NODES','heuristics','nodes','count'),('BASE_EX_NODES','baseline','nodes','count'),
        ('HEUR_TIME_MS','heuristics','seconds','ms'),('BASE_TIME_MS','baseline','seconds','ms'),
        ('STRONG_EX_NODES','strong_branching','nodes','count'),('STRONG_TIME_MS','strong_branching','seconds','ms'),
        ('START_EX_COST','mip_start','start_cost','cost'),('START_EX_NODES','mip_start','nodes','count')]:
        value=example[tag][key]
        tokens[token]=milliseconds(value) if kind=='ms' else fmt(value,0 if kind=='count' else 2)
    tokens['START_EX_GAP']=fmt(100*example['mip_start']['start_gap_upper'],2)
    for fam in ['S','L']:
        a=pick(d['markers'],protocol='primary10',family=fam,variant='focus_feasible')
        tokens['FOCUS_H_'+fam]=str(sum(r['h_marker_count']>0 for r in a))
    rr=[]
    for fam,(track,strong),tag in itertools.product(['L'],MODELS,['all_cuts','implied_cuts']):
        a=pick(exact['rows'],family=fam,track=track,strong=strong,variant=tag)
        rr.append([fam,NAMES[track,strong],'All' if tag=='all_cuts' else 'Implied',fmt(avg(a,'root_lp_objective'),2),
             interval(avg(a,'root_gap_lower'),avg(a,'root_gap_upper'),1,100),
             interval(avg(a,'closure_lower'),avg(a,'closure_upper'),1,100),
             f"{sum(x['root_lp_objective'] is not None for x in a)}/9"])
    tokens['ROOT_BOUNDS']=table('lllrrrr',r'Family & Model & Cuts & Root LP & Root gap (\%) & Closed (\%) & n',rr,r'\small')
    rr=[]
    for track in ['base','modular']:
        r=pick(exact['rows'],family='S',seed=701,ratio=4,track=track,strong=False,variant='implied_cuts')[0]
        ref=pick(gaps,family='S',seed=701,ratio=4,track=track)[0]
        rr.append(['CFL' if track=='base' else 'C',fmt(r['root_lp_objective'],8),fmt(ref['strong_lp'],8),
                   fmt(r['root_lp_minus_linked_lp'],8)])
        if track=='modular':tokens['EXACT_C_EXAMPLE']=fmt(r['root_lp_objective'],8)
    tokens['IMPLIED_EXAMPLE']=table('lrrr',r'Model & Original + implied: root LP & Linked LP & Difference',rr)
    tokens['ROOT_LOG_AUDITS']=str(len(d['root_log_checks']))
    rr=[]
    for fam,(track,strong) in itertools.product(['S','L'],MODELS):
        cells=[]
        for tag in ['all_cuts','implied_cuts']:
            a=pick(summ,protocol='primary10',family=fam,track=track,strong=strong,variant=tag)
            q=a[0]
            cells.extend([f"{q['n_feasible']}/{q['n_optimal']}",nt(q)])
        rr.append([fam,NAMES[track,strong],*cells])
    tokens['CUT_PERFORMANCE']=table('llrrrr',r'Family & Model & All F/O & All nodes / s & Implied F/O & Implied nodes / s',rr)
    rr=[]
    refidx={(r['family'],r['seed'],r['ratio'],r['track']):r for r in gaps}
    for fam,track in itertools.product(['S','L'],['base','modular']):
        a=pick(exact['rows'],family=fam,track=track,strong=False,variant='implied_cuts')
        delta=[r['root_lp_objective']-refidx[fam,r['seed'],r['ratio'],track]['strong_lp'] for r in a if r['root_lp_objective'] is not None]
        rr.append([fam,'CFL' if track=='base' else 'C',len(delta),sum(z>=-1e-4 for z in delta),
                   fmt(min(delta) if delta else None),fmt(max(delta) if delta else None)])
    tokens['LINK_COMPARISON']=table('llrrrr',r'Family & Track & Roots & At least linked LP & Min. difference & Max. difference',rr,r'\footnotesize')
    rr=[]
    for m in [20,40,60,80,100]:
        cells=[]
        for track,strong in MODELS:
            a=pick(scaling,sites=m,track=track,strong=strong)[0]
            cells.append(fmt(a['nodes'],0)+' / '+fmt(a['seconds'],2)+(r'$^\dagger$' if not a['optimal'] else ''))
        rr.append([m,5*m,*cells])
    tokens['SCALE']=table('rrrrrr',r'$|I|$ & $|J|$ & CFL: nodes / s & CFL$^+$ & C & C$^+$',rr)
    rr=[]
    for m in [20,40,60,80,100]:
        cells=[]
        for track,strong in MODELS:
            a=pick(d['scaling120'],sites=m,track=track,strong=strong)
            r=a[0] if a else {}
            cells.append(fmt(r.get('nodes'),0)+' / '+fmt(r.get('seconds'),2)+
                         (r'$^\dagger$' if r and not r['optimal'] else ''))
        rr.append([m,5*m,*cells])
    tokens['SCALE120']=table('rrrrrr',r'$|I|$ & $|J|$ & CFL: nodes / s & CFL$^+$ & C & C$^+$',rr)
    tokens['SCALE120_N']=str(len(d['scaling120']))
    tokens['SCALE120_OPT']=str(sum(r['optimal'] for r in d['scaling120']))
    link=pick(d['model_pairs'],protocol='primary10',family='S',track='base',variant='baseline')[0]
    for token,key,dec in [('LINK_S_NODES_O','original_nodes_on_common_optimal',1),
                          ('LINK_S_NODES_L','linked_nodes_on_common_optimal',1),
                          ('LINK_S_TIME_O','original_seconds_on_common_optimal',3),
                          ('LINK_S_TIME_L','linked_seconds_on_common_optimal',3)]:
        tokens[token]=fmt(link[key],dec)
    rr=[]
    chosen=set(itertools.product([701,702,703],[2,4,8]))
    short_matched=[r for r in pick(rows,protocol='primary10',family='L') if (r['seed'],r['ratio']) in chosen]
    tokens['LONG_MATCHED10_FEASIBLE']=str(sum(r['objective'] is not None for r in short_matched))
    tokens['LONG_MATCHED10_OPTIMAL']=str(sum(r['optimal'] for r in short_matched))
    for tag in VARIANTS:
        cells=[]
        for track,strong in MODELS:
            a=[r for r in pick(rows,protocol='primary10',family='L',track=track,strong=strong,variant=tag) if (r['seed'],r['ratio']) in chosen]
            b=pick(rows,protocol='long120',family='L',track=track,strong=strong,variant=tag)
            cells.append(fo(a)+r' $\to$ '+fo(b))
        rr.append([SHORT[tag],*cells])
    tokens['LONG_COUNTS']=table('lrrrr',r'Setting & CFL & CFL$^+$ & C & C$^+$',rr)
    for track,strong,name in [('base',False,'CFL'),('base',True,'CFLPLUS'),('modular',False,'C'),('modular',True,'CPLUS')]:
        for tag,label in [('baseline','BASE'),('all_cuts','CUT'),('mip_start','START')]:
            tokens['LONG_PROOF_'+name+'_'+label]=str(sum(r['optimal'] for r in pick(rows,protocol='long120',family='L',track=track,strong=strong,variant=tag)))
    rr=[]
    for track,strong in MODELS:
        a=pick(d['repeat_stats'],seed=702,ratio=4,track=track,strong=strong,variant='baseline')
        b=pick(d['repeat_stats'],seed=702,ratio=4,track=track,strong=strong,variant='mip_start')
        def cost(q):
            if not q:return '--'
            q=q[0]
            return fmt(1000*q['median_cost_seconds'],1)+' ['+fmt(1000*q['cost_q25_seconds'],1)+', '+fmt(1000*q['cost_q75_seconds'],1)+']'
        rr.append([NAMES[track,strong],cost(a),cost(b)])
    tokens['REPEAT_COST']=table('lrr',r'Model & Baseline median [Q1,Q3] ms & Own start median [Q1,Q3] ms',rr)
    # Appendix A: each numerical reference has a short ID and explicit evidence.
    rr=[];evidence=[]
    for i,r in enumerate(gaps,1):
        ref=f'R{i:02d}'
        rr.append([r['family'],r['seed'],r['ratio'],'CFL' if r['track']=='base' else 'C',
                   fmt(r['original_lp'],1),fmt(r['strong_lp'],1),interval(r['ip_lower'],r['ip_upper'],1),ref])
        source=(r['ip_certificate_source'] if r['ip_certificate_source'] else
                'lower: '+r['ip_lower_source']+'; upper: '+r['ip_upper_source'])
        evidence.append([ref,r'\path{'+source+'}'])
    tokens['GAP_APPENDIX']=table('lrrlrrrr',r'Family & Seed & Ratio & Track & Original LP & Linked LP & IP / interval & Ref.',rr)
    tokens['REFERENCE_APPENDIX']=longtable(r'p{.35in}>{\raggedright\arraybackslash}p{6.65in}',r'Ref. & Certificate or interval-endpoint evidence',evidence,'8.5','10.5')
    def trial_table(a):
        out=[]
        for r in a:
            root=fmt(r['root_bound'],1)+(r'$^\ddagger$' if r['root_bound'] is not None and not r['root_complete'] else '')
            out.append([f"{r['family']}/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],
                 SHORT[r['variant']]+(r'$^\dagger$' if not r['optimal'] else ''),
                 fmt(r['objective'],1),fmt(r['bound'],1),root,fmt(r['nodes'],0),fmt(r['seconds'],3),
                 milliseconds(r['first_incumbent_seconds'],1)])
        return longtable('lllrrrrrr',r'Case & Model & Setting & UB & LB & Root & Nodes & Seconds & First ms',out)
    tokens['PRIMARY_APPENDIX']=trial_table(pick(rows,protocol='primary10'))
    tokens['LONG_APPENDIX']=trial_table(pick(rows,protocol='long120'))
    rr=[]
    for r in scaling:
        gap=(r['objective']-r['bound'])/abs(r['objective']) if r['objective'] is not None and r['bound'] is not None else None
        rr.append([r['sites'],NAMES[r['track'],r['strong']],fmt(r['objective'],2),fmt(r['bound'],2),fmt(100*gap) if gap is not None else '--',r['status'].replace('_',r'\_')])
    tokens['SCALE_APPENDIX']=table('rlrrrl',r'Sites & Model & UB & LB & Gap (\%) & Status',rr)
    rr=[]
    for r in d['scaling120']:
        rr.append([r['sites'],NAMES[r['track'],r['strong']],fmt(r['objective'],2),fmt(r['bound'],2),
            fmt(100*r['solver_gap'],2) if r['solver_gap'] is not None else '--',
            fmt(r['nodes'],0),fmt(r['seconds'],3),milliseconds(r['first_incumbent_seconds']),
            r['status'].replace('_',r'\_')])
    tokens['SCALE120_APPENDIX']=table('rlrrrrrrl',r'Sites & Model & UB & LB & Gap \% & Nodes & Seconds & First ms & Status',rr,r'\footnotesize')
    counts=collections.Counter()
    for r in pick(rows,protocol='primary10',variant='all_cuts'):counts.update(json.loads(r['cut_classes']))
    tokens['CUT_CLASSES']=', '.join(counts)
    tokens['COVER_RUNS']=str(sum('Cover' in json.loads(r['cut_classes']) for r in pick(rows,protocol='primary10',variant='all_cuts')))
    tokens['FLOW_RUNS']=str(sum('Flow cover' in json.loads(r['cut_classes']) for r in pick(rows,protocol='primary10',variant='all_cuts')))
    rr=[]
    for p in sorted((ROOT/'root_diagnostics').glob('*/*/*.json')):
        if p.name.endswith('_solution.json'):continue
        r=json.loads(p.read_text())
        if not r.get('root_only_diagnostic'):continue
        fam,ss,qq=p.parent.parent.name.split('_')
        rr.append([fam+'/'+ss[1:]+'/'+qq[1:],NAMES[r['track'],r['strong']],SHORT[r['variant']],
                   fmt(r['root_bound'],2),fmt(r['seconds'],3),fmt(r['settings']['TimeLimit'],0),r['status'].replace('_',r'\_')])
    tokens['ROOT_ONLY_APPENDIX']=table('lllrrrl',r'Case & Model & Setting & Proxy bound & Seconds & Limit & Status',rr,r'\small')
    blocks=[]
    for i,(protocol,fam,track,strong) in enumerate([('primary10',f,t,s) for f in ['S','L'] for t,s in MODELS]+[('long120','L',t,s) for t,s in MODELS]):
        if i and i%3==0:blocks.append(r'\newpage')
        a=pick(summ,protocol=protocol,family=fam,track=track,strong=strong)
        lookup={r['variant']:r for r in a};tt=[]
        for tag in VARIANTS:
            r=lookup.get(tag)
            if r is None:continue
            tt.append([SHORT[tag],r['n'],f"{r['n_feasible']}/{r['n_optimal']}",nt(r),
                 milliseconds(r['mean_first_seconds'])+f" ({r['n_first']})",
                 fmt(r['mean_objective'],1)+f" ({r['n_objective']})",fmt(r['mean_bound'],1)+f" ({r['n_bound']})",
                 fmt(100*r['mean_solver_gap'],2)+f" ({r['n_gap']})" if r['mean_solver_gap'] is not None else '--'])
        blocks.append(r'\subtopic{'+protocol+', '+fam+', '+NAMES[track,strong]+r'.} '+"Planned $n=9$; F/O are counts, parentheses are valid-observation counts.")
        blocks.append(table('lrrrrrrr',r'Setting & N & F/O & Nodes / s & First ms (n) & UB (n) & LB (n) & Gap \% (n)',tt,r'\small'))
    tokens['GROUP_APPENDIX']='\n'.join(blocks)
    rr=[]
    for r in roots:
        rr.append([f"{r['family']}/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],SHORT[r['variant']],
            fmt(r['lp'],1),fmt(r['root_bound'],1),interval(r['root_gap_lower'],r['root_gap_upper'],1,100),
            interval(r['closure_lower'],r['closure_upper'],1,100),(r['root_source'] or '--')+fmt(r['measurement_budget'],0)])
    tokens['ROOT_DETAIL_APPENDIX']=longtable('lllrrrrl',r'Case & Model & Setting & LP & Root proxy & Gap \% & Proxy closed \% & Source',rr)
    rr=[]
    for r in exact['rows']:
        raw=json.loads((ROOT/r['file']).read_text())
        rr.append([f"{r['family']}/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],SHORT[r['variant']],
            fmt(r['lp'],2),fmt(r['root_lp_objective'],8),
            interval(r['root_gap_lower'],r['root_gap_upper'],3,100),
            interval(r['closure_lower'],r['closure_upper'],3,100),fmt(raw['root_samples'][-1]['seconds'],3)])
    tokens['EXACT_ROOT_DETAIL_APPENDIX']=longtable('lllrrrrr',r'Case & Model & Cuts & Initial LP & Final root LP & Gap \% & Closed \% & Root sample s',rr,'8','9.8')
    rr=[]
    for r in exact['rows']:
        rr.append([f"{r['family']}/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],SHORT[r['variant']],
            fmt(r['historical_proxy'],6),fmt(r['fresh_global_proxy'],6),fmt(r['root_lp_objective'],8),
            fmt(r['root_lp_minus_fresh_proxy'],8)])
    tokens['EXACT_ROOT_PROXY_COMPARISON']=longtable('lllrrrr',r'Case & Model & Cuts & Archived proxy & Fresh proxy & Fresh root LP & LP $-$ fresh proxy',rr,'8','9.8')
    tokens['EXACT_ROOT_N']=str(exact['coverage']['measured'])
    tokens['EXACT_ROOT_CHECKS']=str(exact['coverage']['checks_passed'])
    tokens['EXACT_ROOT_DIFFERS']=str(exact['coverage']['differs_from_same_callback_global_proxy'])
    rr=[]
    starts=[r for r in rows+d['repeats'] if r['variant']=='mip_start']
    for protocol,fam,track,strong in itertools.product(['primary10','long120','serial_repeats'],['S','L'],['base','modular'],[False,True]):
        a=pick(starts,protocol=protocol,family=fam,track=track,strong=strong)
        if not a:continue
        rr.append([{'primary10':'10 s','long120':'120 s','serial_repeats':'serial S'}[protocol],fam,NAMES[track,strong],len(a),fmt(avg(a,'start_cost'),1),
            interval(avg(a,'start_gap_lower'),avg(a,'start_gap_upper'),1,100),
            fmt(avg(a,'construction_seconds'),3)+f" ({sum(r['construction_seconds'] is not None for r in a)})",
            milliseconds(avg(a,'first_native_seconds')),milliseconds(avg(a,'first_native_plus_construction')),fmt(avg(a,'native_plus_construction'),3)])
    tokens['HEURISTIC_APPENDIX']=table('lllrrrrrrr',r'Series & F & Model & n & $z_H$ & Gap \% & $T_H$ s (n) & First ms & $T_H+$first ms & $T_H+$solve s',rr,r'\footnotesize')
    rr=[]
    for protocol,fam in [('serial_repeats','S'),('long120','L')]:
        for track,strong in MODELS:
            a=pick(starts,protocol=protocol,family=fam,track=track,strong=strong)
            if not a:continue
            b=pick(d['repeats'] if protocol=='serial_repeats' else rows,protocol=protocol,family=fam,track=track,strong=strong,variant='baseline')
            rr.append(['serial S' if protocol=='serial_repeats' else '120 s',NAMES[track,strong],len(a),
                fmt(avg(a,'construction_seconds'),3),milliseconds(avg(a,'first_native_seconds')),
                fmt(avg(a,'first_wall_plus_construction'),3)+f" ({sum(r['first_wall_plus_construction'] is not None for r in a)})",
                fmt(avg(a,'wall_plus_construction'),3),fmt(avg(b,'wall_plus_construction'),3)])
    tokens['WALL_APPENDIX']=table('llrrrrrr',r'Series & Model & n & $T_H$ s & Native first ms & $T_H+$wall first s (n) & $T_H+$wall solve s & Base wall solve s',rr,r'\footnotesize')
    pblocks=[]
    for i,(protocol,fam,track,strong) in enumerate([('primary10',f,t,s) for f in ['S','L'] for t,s in MODELS]+[('long120','L',t,s) for t,s in MODELS]):
        if i and i%3==0:pblocks.append(r'\newpage')
        tt=[]
        for r in pick(pairs,protocol=protocol,family=fam,track=track,strong=strong):
            tt.append([SHORT[r['variant']],f"{r['n_common_feasible']}/{r['n_common_gap']}",
                  (fmt(100*r['baseline_gap_on_common'],2)+r' $\to$ '+fmt(100*r['setting_gap_on_common'],2)) if r['baseline_gap_on_common'] is not None else '--',
                  r['n_common_optimal'],f"{r['node_wins_on_common_optimal']}/{r['time_wins_on_common_optimal']}",
                  f"{r['gained_incumbents']}/{r['lost_incumbents']}",f"{r['earlier_first']}/{r['n_common_first']}"])
        pblocks.append(r'\subtopic{'+protocol+', '+fam+', '+NAMES[track,strong]+'.}')
        pblocks.append(table('lrrrrrr',r'Setting & Both F/G & Pair gap B $\to$ V (\%) & Both O & N/T wins & F gain/loss & Earlier first',tt,r'\small'))
    tokens['PAIRED_APPENDIX']='\n'.join(pblocks)
    rr=[]
    for r in d['repeat_stats']:
        rr.append([f"S/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],SHORT[r['variant']],r['n'],
          fmt(1000*r['median_seconds'],2),fmt(1000*r['q25_seconds'],2)+'--'+fmt(1000*r['q75_seconds'],2),
          fmt(r['median_pair_ratio'],3),fmt(1000*r['median_cost_seconds'],2),fmt(r['median_nodes'],0)])
    tokens['REPEAT_APPENDIX']=longtable('lllrrrrrr',r'Case & Model & Setting & n & Median ms & Q1--Q3 ms & Pair ratio & $T_H+$solve ms & Nodes',rr)
    # Preserve the original prediction wording, then evaluate each claim.
    predictions=json.loads((ROOT/'predictions.json').read_text())['predictions']
    def wins(tag,field,den='n_common_optimal'):
        parts=[]
        for track,strong in MODELS:
            q=pick(pairs,protocol='primary10',family='S',track=track,strong=strong,variant=tag)[0]
            parts.append(NAMES[track,strong]+' '+str(q[field])+'/'+str(q[den]))
        return ', '.join(parts)
    more=[]
    for track,strong in MODELS:
        b={(r['seed'],r['ratio']):r for r in pick(rows,protocol='primary10',family='S',track=track,strong=strong,variant='baseline')}
        a=pick(rows,protocol='primary10',family='S',track=track,strong=strong,variant='most_fractional')
        more.append(NAMES[track,strong]+' '+str(sum(r['nodes']>b[r['seed'],r['ratio']]['nodes']+1e-8 for r in a))+'/'+str(len(a)))
    boundwins=[]
    for track,strong in MODELS:
        b={(r['seed'],r['ratio']):r for r in pick(rows,protocol='long120',family='L',track=track,strong=strong,variant='baseline')}
        a=pick(rows,protocol='long120',family='L',track=track,strong=strong,variant='focus_bound')
        p=[(b[r['seed'],r['ratio']],r) for r in a if (r['seed'],r['ratio']) in b
           and b[r['seed'],r['ratio']]['bound'] is not None and r['bound'] is not None]
        boundwins.append(NAMES[track,strong]+' '+str(sum(s['bound']>v['bound']+1e-4 for v,s in p))+'/'+str(len(p)))
    focus10=pick(rows,protocol='primary10',family='L',variant='focus_bound')
    focus120=pick(rows,protocol='long120',family='L',variant='focus_bound')
    evals={
      'a':('All 36 original/linked LP pairs obey bound ordering; the integer feasible sets agree analytically. '
           'Seed-averaged original gaps increase across ratios in each track/family. Linked gaps are smaller, '
           'but their ratio trend is not monotone in every block. The example proves a possible mechanism, not a universal theorem.'),
      'b':('S earlier-first wins are '+wins('heuristics','earlier_first','n_common_first')+
           '; fewer-node wins are '+wins('heuristics','node_wins_on_common_optimal')+
           '; faster native solves are '+wins('heuristics','time_wins_on_common_optimal')+
           '. Thus earlier feasibility, pruning and runtime are distinct outcomes. L feasibility counts and common-optimum denominators remain explicit in Appendices E/H.'),
      'c':('Most-fractional branching uses more nodes than baseline in '+', '.join(more)+
           '. Strong-branching fewer-node wins are '+wins('strong_branching','node_wins_on_common_optimal')+
           ', while its faster-solve wins are '+wins('strong_branching','time_wins_on_common_optimal')+
           '. Own-start fewer-node wins are '+wins('mip_start','node_wins_on_common_optimal')+
           '. An immediate native start is not an immediate end-to-end solution: Appendix G charges construction, and Appendix I tests timing dispersion.'),
      'd':('Focus 1 earlier-first wins in S are '+wins('focus_feasible','earlier_first','n_common_first')+
           '. Focus 3 has F/O='+fo(focus10)+' out of 36 at ten seconds and '+fo(focus120)+
           ' out of '+str(len(focus120))+' at 120 seconds. At the longer fixed budget its final LB exceeds matched baseline in '+
           ', '.join(boundwins)+'. Its H markers and automatic NoRel tree activity mean the effect includes heuristics; it is not a node-selection-only experiment. No literal best-first switch or dominance is claimed.'),
      'e':('Fresh post-cut root-LP objectives and per-instance gap closure are separated from timed search; the original global-bound proxies remain archived. '
           'All-cut fewer-node wins in S are '+wins('all_cuts','node_wins_on_common_optimal')+
           '; faster-solve wins are '+wins('all_cuts','time_wins_on_common_optimal')+
           '. Implied cuts are compared directly with the linked LP in Appendix F; reaching its bound does not establish row equivalence. '
           'The observed cover/flow-cover labels support relevance, not a claim that every textbook cover was separated.'),
      'f':('At ten seconds '+str(sum(r['optimal'] for r in scaling))+'/20 scaling searches finish; the separate 120-second confirmation finishes '+
           str(sum(r['optimal'] for r in d['scaling120']))+'/'+str(len(d['scaling120']))+'. Recorded nodes are nonmonotone. '
           'Completed searches demonstrate pruning relative to full pattern enumeration. Timed-out searches show processed work only. '
           'The original prediction mentions binary CFL enumeration; modular C requires $3^{|I|}$ patterns. '
           'Neither the five sizes nor the censored times identify a complexity growth rate.')}
    tokens['PREDICTION_AUDIT']='\n\n'.join(r'\subtopic{Part 3'+part+r'. Preserved prediction.} '+tex_text(predictions[part])+
           '\n\n'+r'\emph{Evaluation.} '+evals[part] for part in 'abcdef')
    fc=[];fw=[]
    for protocol,fam,track in [('primary10',f,t) for f in ['S','L'] for t in ['base','modular']]+[('long120','L',t) for t in ['base','modular']]+[('serial_repeats','S',t) for t in ['base','modular']]:
        q=pick(d['model_pairs'],protocol=protocol,family=fam,track=track,variant='baseline')[0]
        label={'primary10':'10 s '+fam,'long120':'120 s L','serial_repeats':'Serial S'}[protocol]
        tracklabel='CFL' if track=='base' else 'C'
        fc.append([label,tracklabel,q['n_pairs'],f"{q['original_feasible']}/{q['original_optimal']}",
                   f"{q['linked_feasible']}/{q['linked_optimal']}",q['n_common_optimal'],f"{q['linked_node_wins']}/{q['linked_time_wins']}"])
        fw.append([label,tracklabel,q['n_common_optimal'],
                   fmt(q['original_nodes_on_common_optimal'],1)+r' $\to$ '+fmt(q['linked_nodes_on_common_optimal'],1),
                   fmt(q['original_seconds_on_common_optimal'],3)+r' $\to$ '+fmt(q['linked_seconds_on_common_optimal'],3),
                   fmt(q['original_iterations_on_common_optimal'],0)+r' $\to$ '+fmt(q['linked_iterations_on_common_optimal'],0)])
    tokens['FORMULATION_COUNTS']=table('llrrrrr',r'Series & Track & N & Original F/O & Linked F/O & Both O & Linked N/T wins',fc,r'\small')
    tokens['FORMULATION_WORK']=table('llrrrr',r'Series & Track & Both O & Mean nodes O $\to$ L & Mean seconds O $\to$ L & Simplex iter. O $\to$ L',fw,r'\footnotesize')
    rr=[]
    codes={'matches_cut_stage':'C','matches_departure':'D','matches_both_stages':'B',
           'between_progress_snapshots':'Interval','not_printed':'N/A'}
    for r in d['root_log_checks']:
        rr.append([f"{r['family']}/{r['seed']}/{r['ratio']}",NAMES[r['track'],r['strong']],SHORT[r['variant']],
            fmt(r['callback_root_bound'],4),r.get('log_bound_token') or '--',
            r.get('departure_bound_token') or '--',codes.get(r['comparison'],'Review')])
    tokens['ROOT_LOG_TABLE']=table('lllrrrl',r'Case & Model & Setting & Last root CB & Log C: 0/0 & Log D: 0/open & Match',rr,r'\footnotesize')
    rr=[]
    for protocol,fam,track,strong in [('primary10',f,t,s) for f in ['S','L'] for t,s in MODELS]+[('long120','L',t,s) for t,s in MODELS]:
        a=pick(d['markers'],protocol=protocol,family=fam,track=track,strong=strong,variant='focus_feasible')
        rr.append(['10 s' if protocol=='primary10' else '120 s',fam,NAMES[track,strong],len(a),
                   sum(r['h_marker_count']>0 for r in a),sum(r['found_heuristic_messages']>0 for r in a),
                   ','.join(map(str,sorted({r['heuristics'] for r in a})))])
    tokens['FOCUS_MARKER_TABLE']=table('lllrrrr',r'Budget & Family & Model & n & Logs with H & Initial heuristic message & Heuristics',rr,r'\small')
    rr=[]
    batch_names={'L120_initial':'Initial','L120_extension':'Extension','L120_final':'Final'}
    for r in sorted(d['long_batches'],key=lambda r:(list(batch_names).index(r['execution_batch']),r['track'],r['strong'],list(VARIANTS).index(r['variant']))):
        rr.append([batch_names[r['execution_batch']],
            NAMES[r['track'],r['strong']],SHORT[r['variant']],r['n'],
            f"{r['n_feasible']}/{r['n_optimal']}",nt(r),
            milliseconds(r['mean_first_seconds'])+f" ({r['n_first']})",
            fmt(100*r['mean_solver_gap'],2)+f" ({r['n_gap']})" if r['mean_solver_gap'] is not None else '--'])
    tokens['LONG_BATCH_TABLE']=longtable('lllrrrrr',r'Batch & Model & Setting & N & F/O & Nodes / s & First ms (n) & Gap \% (n)',rr)
    rr=[]
    for r in d['budget_summaries']:
        rr.append([NAMES[r['track'],r['strong']],SHORT[r['variant']],r['n_pairs'],
            f"{r['ten_feasible']}/{r['ten_optimal']}"+r' $\to$ '+f"{r['long_feasible']}/{r['long_optimal']}",
            fmt(r['ten_mean_bound'],1)+f" ({r['ten_n_bound']})"+r' $\to$ '+fmt(r['long_mean_bound'],1)+f" ({r['long_n_bound']})",
            fmt(100*r['ten_mean_gap_common'],2)+r' $\to$ '+fmt(100*r['long_mean_gap_common'],2)
                if r['ten_mean_gap_common'] is not None else '--',r['n_common_gap']])
    tokens['BUDGET_QUALITY_TABLE']=longtable('llrrrrr',r'Model & Setting & N & F/O: 10 $\to$ 120 & Mean LB (n): 10 $\to$ 120 & Gap \%: 10 $\to$ 120 & Both G',rr)
    rr=[]
    for track,strong in MODELS:
        for protocol,label in [('primary10','10 s'),('long120','120 s')]:
            a=pick(rows,protocol=protocol,family='L',seed=701,ratio=4,track=track,strong=strong,variant='baseline')
            if not a:continue
            r=a[0]
            rr.append([label,NAMES[track,strong],fmt(r['objective'],2),fmt(r['bound'],2),
                fmt(100*r['solver_gap'],2) if r['solver_gap'] is not None else '--',
                fmt(r['nodes'],0),fmt(r['seconds'],3),r['status'].replace('_',r'\_')])
    tokens['LONG_EXTENSION_EXAMPLE']=table('llrrrrrl',r'Budget & Model & UB & LB & Gap \% & Nodes & Seconds & Status',rr,r'\footnotesize')
    a=pick(rows,protocol='long120',family='L',seed=701,ratio=4,track='base',strong=False,variant='baseline')
    b=pick(rows,protocol='long120',family='L',seed=701,ratio=4,track='base',strong=True,variant='baseline')
    tokens['EXT_CFL_GAP']=fmt(100*a[0]['solver_gap'],2) if a and a[0]['solver_gap'] is not None else '--'
    tokens['EXT_CFLPLUS_SECONDS']=fmt(b[0]['seconds'],2) if b else '--'
    resume_path=ROOT/'supplement_L120_extension/resume_plan.json'
    tokens['RESUME_NOTE']=''
    if resume_path.exists():
        resume=json.loads(resume_path.read_text())
        tokens['RESUME_NOTE']=(r'\subtopic{Interrupted execution and resume.} An environment restart left '+
            str(resume['completed_cells_before_resume'])+' of 108 extension cells finalized. The remaining '+
            str(len(resume['missing_cells']))+r' cells were resumed at the same 120-second limit; completed records were retained byte for byte. '
            r'The unfinalized native attempt and the earlier controller status/stdout remain in '
            r'\path{interrupted_runs/} and \path{controller_history/}; no final solver status is invented for that attempt. '
            r'\path{resume_plan.json} lists the missing cells and retained hashes. '
            r'The restart reuses the saved case/track heuristic; standalone comparisons still charge its original full measured construction cost, with no idle interval added.')
    # Text quantities are all computed, never manually transcribed.
    primaryL=pick(rows,protocol='primary10',family='L')
    common=pairs
    pooledB={ (r['seed'],r['ratio'],r['track'],r['strong']):r for r in pick(primaryL,variant='baseline')}
    cuts=pick(primaryL,variant='all_cuts')
    commoncuts=[(pooledB[r['seed'],r['ratio'],r['track'],r['strong']],r) for r in cuts if r['objective'] is not None and pooledB[r['seed'],r['ratio'],r['track'],r['strong']]['objective'] is not None]
    tokens['CUT_COMMON_N']=str(len(commoncuts))
    tokens['CUT_COMMON_BASE_GAP']=fmt(100*avg([a for a,b in commoncuts],'solver_gap'))
    tokens['CUT_COMMON_GAP']=fmt(100*avg([b for a,b in commoncuts],'solver_gap'))
    tokens['CUT_FOUND']=str(len([r for r in cuts if r['objective'] is not None]))
    tokens['BASE_FOUND']=str(sum(r['objective'] is not None for r in pick(primaryL,variant='baseline')))
    for k in ['new_mip_runs','proven_mip_runs','limited_mip_runs','mip_runs_without_incumbent','long120_runs','long120_optimal','long120_feasible','long120_limited','long120_extension_runs','long120_extension_optimal','long120_extension_feasible','long120_extension_limited','long120_final_runs','long120_final_optimal','long120_final_feasible','long120_final_limited','repeated_runs','repeated_optimal','audited_vectors']:
        tokens[k.upper()]=str(c[k])
    for tag,prefix in [('heuristics','HEUR'),('strong_branching','STRONG'),('mip_start','START'),('focus_feasible','FOCUS1'),('all_cuts','CUT')]:
        a=pick(pairs,protocol='primary10',family='S',variant=tag)
        for field,suffix in [('node_wins_on_common_optimal','NODES'),('time_wins_on_common_optimal','TIME'),('earlier_first','FIRST')]:
            tokens['S_'+prefix+'_'+suffix]=str(sum(r[field] for r in a))
    for m in [20,40,60]:
        tokens[f'SCALE_CFL_{m}_NODES']=fmt(pick(scaling,sites=m,track='base',strong=False)[0]['nodes'],0)
    tokens['CHECKS']=f"{c['checks_passed']}/{c['checks']}"
    tokens['SCALE_OPT']=str(sum(r['optimal'] for r in scaling))
    tokens['SCALE_NO_INC']=str(sum(r['objective'] is None for r in scaling))
    tokens['ROOT_EXTRA']=str(c['supplemental_root_runs'])
    tests=(ROOT/'results/test_results.txt').read_text()
    n=re.search(r'Ran (\d+) tests',tests)
    tokens['TESTS']=f"{n.group(1)}/{n.group(1)}" if n and re.search(r'\nOK\s*$',tests) else 'see retained test log'
    env=json.loads((ROOT/'supplement/environment.json').read_text())
    tokens['CPU']=env['cpu_model'].replace('_',r'\_')
    tokens['RAM']=fmt(env['memory_gib'],2)
    tokens['PYTHON']=env['python'];tokens['NUMPY']=env['numpy'];tokens['PYOMO']=env['pyomo'];tokens['GUROBI']='.'.join(map(str,env['gurobi']))
    unresolved=[r for r in gaps if not r['ip_proven']]
    tokens['REFERENCES_NOTE']=('Unproved references: '+ '; '.join(f"{r['family']}/{r['seed']}/{r['ratio']}, "+('CFL' if r['track']=='base' else 'C')+
             ': $z^*\\in'+interval(r['ip_lower'],r['ip_upper'],2)+'$' for r in unresolved)+'.') if unresolved else 'All reference optima are certified by an identified current or supplied run.'
    template=(ROOT/'source/report_template.tex').read_text()
    for key,value in tokens.items():template=template.replace('@@'+key+'@@',str(value))
    if '@@' in template:raise ValueError('unresolved report token: '+str(re.findall(r'@@.*?@@',template)))
    (ROOT/'Part3_Team7.tex').write_text(template)
    notes=('# Part 3 revision notes\n\n'
        '## Completed changes\n\n'
        '- Separate family/track/formulation/budget summaries, valid observation counts and matched-case comparisons.\n'
        '- Separate completed-root measurements, their source files and their budgets from fixed-budget search performance.\n'
        '- Initial heuristic quality, measured construction/native/wall timing and explicit cache/amortization accounting.\n'
        '- Five-repeat medians/quartiles, original and linked search plots, and full-denominator discovery curves.\n'
        '- Per-reference certificates/interval endpoints, preserved original predictions/evidence, and the supplied team allocation.\n\n'
        '## Actual supplemental computations in this snapshot\n\n'
        f"- Retained initial 120-second L cohort: 108/108 trials, 47 certified and 99 with incumbents.\n"
        f"- Retained first L extension: {c['long120_extension_runs']}/108 trials, {c['long120_extension_optimal']} certified, {c['long120_extension_feasible']} with incumbents and {c['long120_extension_limited']} time limits.\n"
        f"- Retained final L batch, L/701/8, L/702/2, L/703/4: {c['long120_final_runs']}/108 trials, {c['long120_final_optimal']} certified, {c['long120_final_feasible']} with incumbents and {c['long120_final_limited']} time limits.\n"
        f"- Complete assigned long-budget grid: {c['long120_runs']}/324 trials across all nine L cases; {c['long120_optimal']} certified and {c['long120_feasible']} with incumbents.\n"
        f"- Serial S repeats: {c['repeated_runs']}/540 retained, {c['repeated_optimal']} certified.\n"
        f"- Retained scaling confirmation: {c['scaling120_measured']}/20 trials at 120 seconds, {c['scaling120_optimal']} certified and {c['scaling120_feasible']} with incumbents.\n"
        '- The earlier six-case extension was narrowed to three. That history is unchanged; the remaining three cases were subsequently authorized under a separate fixed final-batch plan.\n'
        '- A restart interrupted an unfinalized attempt after 95 completed cells. Its native log and controller history remain archived; the missing thirteen cells were resumed with the same 120-second limit. The ninety-five completed cells were not rerun.\n'
        '- All nine assigned L seed/ratio combinations now have both budgets; all 324 cross-budget cells are matched, and the three long-budget batches remain separately identifiable.\n'
        '- Original 648 ten-second comparisons, 72 LPs, 20 scaling trials and 23 root-only observations remain preserved.\n'
        '- No 300-second strategy series was substituted into either budget.\n\n'
        '## Limits and manual review\n\n'
        '- Historical original-S construction times lost by the former cache are missing; they are not reconstructed from another solve.\n'
        '- A time-limited incumbent is feasible, not a proof of optimality; the complete assigned nine-case grid does not establish a population-wide ranking.\n'
        '- Review the supplied team allocation and the course responsibility/submission requirements before submission.\n')
    notes += ('\n## Final combined-report revision\n\n'
        '- Consolidated the team-confirmed AI disclosure at the end of the main report.\n'
        '- Corrected the Part 2 plan gap denominator, retained historical incumbents, and cited later certified optima.\n'
        '- Restored the Part 2 report template, corrected sibling paths, and kept archived numerical evidence unchanged.\n'
        '- Preserved all original global-bound proxies and budgets, and collected 144 fresh post-cut LP objectives from optimal MIPNODE_REL vectors with explicit root-completion witnesses.\n'
        f"- Retained cut-root diagnostics: {exact['coverage']['measured']}/144 measured, {exact['coverage']['checks_passed']}/{exact['coverage']['checks']} checks passed; saved vectors independently reconstruct every objective.\n"
        f"- New Part 3(b) baseline/heuristic diagnostics: {exact_b['coverage']['measured']}/144 measured, {exact_b['coverage']['checks_passed']}/{exact_b['coverage']['checks']} checks passed. All {exact_b['coverage']['native_files_preserved']} supplied native evidence files, including earlier cut-root vectors, remain unchanged.\n"
        '- Checked the handout: Part 3(b) requires node counts, times and root gaps; direct LP gaps now replace the proxy-only main table. Diagnostic and strategy timings remain separate.\n'
        '- Restored the short original Part 3(e) prediction beside the results, retaining predictions.json verbatim.\n')
    notes += ('\n## Interpretation and optional reference-free experiment\n\n'
        '- Added the two differing Part 3(b) pairs, their initial/final objectives and all root callback snapshots; the internal cause is explicitly unresolved.\n'
        '- Kept enumeration plots and added a separate logarithmic plot of actual nodes for both scaling budgets.\n'
        '- Inspected the original Part 1/Part 2 archives and available revision history. No earlier team Git history or configured remote was found; the missing-history explanation remains.\n'
        '- Executed eight target-free and eight known-target control runs on two predeclared S cases, with zero starts and a common 2,000-update cap. Appendix R reports the results; historical Part 2 records are unchanged.\n'
        f"- Interpretation checks: {interpretation['coverage']['checks_passed']}/{interpretation['coverage']['checks']}; all {interpretation['coverage']['supplied_native_files_preserved']} supplied native files remain unchanged.\n")
    notes += '\n## Appendix wording and spacing correction\n\n- Appendix R names the saved trace fields and limits the full multiplier-vector claim to the best bound.\n- The cut-class inventory is a separate paragraph with additional spacing.\n- This is an editorial revision: existing numerical results and test transcripts are retained; no experiment is rerun.\n'
    (ROOT/'REVISION_NOTES.md').write_text(notes)
    print('Generated stratified report, paired tables and figures.')


if __name__=='__main__':make()
