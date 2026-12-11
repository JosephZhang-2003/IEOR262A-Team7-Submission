"""Typeset the separate, target-free Part 2 confirmation from saved records."""
import argparse
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def generate(first_page):
    with (ROOT/'results/target_free_summary.csv').open() as handle:rows=list(csv.DictReader(handle))
    lines=[]
    for r in rows:
        lines.append(' & '.join([r['case'],'CFL' if r['track']=='base' else 'C','B' if r['boxed']=='True' else 'U',
            *[f"{float(r[k]):,.2f}" for k in ['reference','target_free_best','known_target_best']],
            f"{float(r['target_free_shortfall_pct']):.3f}",f"{float(r['known_target_shortfall_pct']):.3f}"])+r'\\')
    text=r'''\documentclass[11pt,letterpaper]{article}
\usepackage[margin=0.70in]{geometry}
\usepackage{amsmath,amssymb,booktabs,microtype}
\usepackage[hidelinks]{hyperref}
\setlength{\parindent}{0pt}\setlength{\parskip}{4pt}
\setlength{\emergencystretch}{2em}
\begin{document}
\setcounter{page}{@@PAGE@@}
{\large\bfseries Appendix R Part 2 ascent without an LP target}\par
\textbf{Design and original forecast.} Two small cases with different capacity ratios, S/701/4 and S/703/8, each use CFL/Track C and boxed/unboxed oracles. Each algorithm starts at $\lambda^0=0$ and receives a cap of 2,000 updates (2,001 evaluations). The original Part 2 forecast is that ascent approaches the matching boxed-hull or unboxed LP reference; this supplement examines its finite-budget performance without giving that reference to the target-free optimizer. The cases and schedule were fixed before these supplemental runs; historical Part 2 data are unchanged.

Let $g^k=d-\sum_i x_i(\lambda^k)$ be the oracle supergradient. The target-free rule is
\[
\lambda^{k+1}=\lambda^k+\alpha_k g^k,\qquad
\alpha_k=\frac{0.8\sqrt{|J|}}{(1+k/20)^{0.8}\|g^k\|_2}.
\]
It accepts no LP target, certificate prices or incumbent input, and stops only at the cap or $g^k=0$. All eight target-free traces were saved before loading reference objectives. A separate control uses the original Polyak rule $\alpha_k=1.6(T-w(\lambda^k))/\|g^k\|_2^2$ and may also stop within $10^{-6}$ of $T$. In fact, every run used the full 2,000 updates. Both algorithms retain $\max_{0\le k\le2000}w(\lambda^k)$ (Sec. 4.9.2 [N2]).

\textbf{Results and ex-post assessment.} B/U denote boxed/unboxed. TF uses no target; KT is the known-target control. Reference $T$ is the boxed hull LP value or the unboxed original LP optimum. It is used after the TF run only to assess $100(T-w_{\rm best})/|T|$; this is a dual-reference shortfall, not an IP optimality gap.
{\small\begin{center}\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}lllrrrrr@{}}\toprule
Case & Track & Mode & $T$ & TF best LB & KT best LB & TF \% & KT \%\\\midrule
@@ROWS@@
\bottomrule\end{tabular}\end{center}}
\textbf{Interpretation.} The target-free boxed runs finish within 0.069\% of their reference; the unboxed shortfalls are 1.752--4.041\%. Every KT control gives a higher best bound on these eight comparisons. The target-free unboxed schedule therefore retains a substantial finite-budget shortfall on these cases. The schedules differ, so the comparison does not isolate target information as the sole causal factor. Two S cases do not establish a general ranking or convergence rate.

\textbf{Reproduction and checks.} \texttt{run\_target\_free.py} runs the NumPy oracles serially; no new LP/MIP solve is used. The frozen plan, source hashes, environment, update counts and measured times are in \path{supplement_interpretation/target_free/}. The archived traces contain iteration numbers, dual values, best-so-far values and supergradient norms. The full multiplier vector is saved only for the best recorded bound. \path{results/target_free_summary.csv} contains full precision and certificate paths. Every bound was checked against its certified dual reference; saved best multipliers were independently reevaluated, and best-value traces are nondecreasing. Solver timings from earlier experiments are not replaced, and no timing advantage is inferred from these serial runs. Main Part 2 statements continue to describe the original target-assisted records.
\end{document}
'''.replace('@@PAGE@@',str(first_page)).replace('@@ROWS@@','\n'.join(lines))
    path=Path(__file__).resolve().parent/'source/Part2_TargetFree_Appendix.tex';path.write_text(text)
    return path


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--first-page',type=int,required=True)
    print(generate(parser.parse_args().first_page))
