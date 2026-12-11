# IEOR 262A Part 3 - Team 7 - Track C

The report uses the submitted Parts 1/2's English monochrome LaTeX style.
The main text is at most six pages; detailed numerical evidence follows
in appendices. Original experimental observations are preserved.

## Separate experimental series

1. Original primary grid: 648 ten-second MIP trials, 72 certified initial
   LPs, both families, nine assigned instances per family, both tracks,
   both formulations, all nine settings.
2. Scaling: 20 ten-second baseline trials, m=20,40,60,80,100 and n=5m,
   seed701 and ratio4. These are not extended to a longer budget.
3. Root-only measurements: 23 separate trials complete roots censored by
   the original budget. They stop at the first callback certifying that
   the root has ended. Their times never replace primary search times.
4. Predeclared long-budget cohort: L/701/2, L/702/4, L/703/8; 108 new
   MIPs with 120 seconds each, both tracks/formulations, all nine settings.
5. Serial timing repetitions: the corresponding three S instances,
   five repetitions of all four formulations and nine settings: 540 MIPs.
   Each has ten seconds; the five fresh repetitions run serially.

supplement/plan.json predates the supplementary solves, fixes the cases,
budgets, repetitions and setting order, and contains SHA-256 hashes of
the original evidence. The original predictions.json is unchanged.
Original published tables are preserved in reference/original10s_tables.
Superseded search-plot renderings are in reference/original10s_figures;
the figures/ directory contains the current report's plots.

results/coverage.json gives the actual executed/optimal/limited/missing-
incumbent counts. A completed experiment need not be an optimal solve.
Do not turn an unexecuted cell, missing incumbent or censored first time
into zero.

## Controls and timing

Every MIP uses Presolve=0, Cuts=0, Heuristics=0, Threads=1, Seed=0,
MIPGap=0 and MIPGapAbs=0, except the stated one-factor variant:

- Heuristics=.05;
- VarBranch=2;
- VarBranch=3;
- independent feasible MIP start;
- MIPFocus=1;
- MIPFocus=3;
- Cuts=2;
- ImpliedCuts=2 with Cuts=0.

Original and long grids run at most two single-thread solver processes.
The timing-repeat phase runs one solver process, with deterministic
varied setting order across repetitions. Hardware, memory, versions and
concurrency are in supplement/environment.json; primary provenance is
retained separately. Do not pool runtime observations across protocols.

Native Gurobi runtime excludes Python model construction. Construction-
inclusive solver cost is T_H + native runtime, where T_H is the full
measured independent heuristic construction. Likewise T_H + native
first-incumbent time measures its construction-inclusive first solution.
New raw records also contain measured setup, wall first-incumbent and
wall solve times. Analysis uses the full call wall total, including
translation, solution loading, audits and evidence output; first-wall
times end at the first solution callback.
Baseline LP exports add setup/output overhead, so wall fields are
explicitly separate from native timing comparisons.

The new runner constructs one heuristic per case/track/repetition,
reuses it across two formulations, and records both a standalone charge
T_H and an explicitly amortized charge T_H/2. Standalone comparisons
charge the full construction once per MIP-start trial.

In the original S refresh, the old runner constructed a start before
each formulation and overwrote the first construction time in its cache.
That original-form time cannot be recovered. It is now missing, not
estimated from the last saved cache. The last linked-form cache time and
the original L shared-cache times remain identified. New serial timing
evidence supplies complete and directly measured accounting.

## Rebuild tables, figures and PDFs without rerunning the grids

From the package root:

    python -m pip install -r requirements.txt
    python analysis_part3.py
    python -m unittest discover -s tests -v > results/test_results.txt 2>&1
    python build_report.py
    tectonic Part3_Team7.tex --outdir . --keep-logs
    tectonic Part3_Team7_Main.tex --outdir . --keep-logs
    python package_submission.py --output-dir ../submission_output

Alternatively compile each TeX file twice with pdflatex. Upload the
TeX sources and figures directory together when using Overleaf.
The NumPy audits and analysis do not optimize models. The tiny exhaustive
solver tests require an available Gurobi license. Algebra/cohort tests can
be run separately with:

    python -m unittest discover -s tests -p test_analysis.py -v

## Resume or reproduce computations

Keep an academic license outside this directory. To resume the delivered
primary grid, root-only measurements and supplement:

    python run_part3.py --families S L --scaling --time-limit 10 --resume --resume-completed
    python complete_roots.py
    python run_supplement.py

The supplementary runner resumes matching executed trials, including
time limits, in its separate directories. Original files are never used
as destinations for supplemental solves. All 108 long trials have the
same budget, and every selected case receives all nine settings. The
original table remains separate. There is no 300-second strategy
series in this delivery unless a separately labeled series is added.

For independent primary replication, omit the resume flags and select a
new destination, for example --out replication_primary. Per-invocation
environment metadata are saved there; the delivered environment snapshot
is retained. The report's rebuild commands use the delivered canonical
data. New replication series require a distinct label and are not pooled
into those tables. The runner archives prior JSON/log/solution files in
previous_runs if a destination is deliberately reused.

For an independent supplement replication, copy code, vendor inputs and
reference evidence into an isolated directory without the delivered
supplement folder; run_supplement.py records a fresh plan there. Retain
the delivered evidence separately. Scaling runs baseline only, not nine
settings. The current PDF can be reproduced directly from its saved
canonical data without repeating optimization.

## Analysis definitions

- All grouped strategy tables separate family, track, formulation and
  budget. They retain total N, feasible and optimal counts, native times,
  nodes, conditional first time, UB/LB and solver gap with valid counts.
- Paired comparisons match instance IDs within a budget/formulation.
  Gap comparisons use the same common-incumbent subset on both sides.
  Node/time wins as evidence about completed search trees use only pairs
  where both runs certify optimality. Feasibility gains and losses are
  retained separately.
- Initial gap is 1-LP/IPopt. For L<=IPopt<=U, use
  [1-LP/L, 1-LP/U]. References identify the actual certificate or both
  endpoint source files in reference_evidence.csv.
- Root completion requires optimal termination or callback/node evidence
  that search passed the root. A last optimal root MIPNODE bound is
  distinct from a later multi-node final global bound.
- Completed-root tables mark P10 for primary observations and A120 for
  separate root-only supplements. Partial primary observations remain
  in the raw data and per-run table, with their partial-state marker.
- Closure is (root-LP)/(IPopt-LP), calculated per case before averaging.
  A zero initial gap gives N/A. Different initial gaps prevent ranking
  formulations only by closure; remaining root gaps are also shown.
- Final solver gap is (UB-LB)/abs(UB), conditional on an incumbent.
- Initial heuristic quality uses [z_H/U-1, z_H/L-1]; an unproved best
  known incumbent is never labeled the exact optimum.
- Discovery plots use the full executed cohort denominator, including
  runs without an incumbent. Soft time-limit overrun observations retain
  their actual times rather than moving their jumps earlier.
- Native UB/LB node curves use running valid envelopes. Missing UBs are
  absent rather than replaced by zeros or reference optima.
- Repeat tables give five-run native medians, quartiles and paired
  runtime ratios for each instance/model/setting. Construction-inclusive
  costs are separately labeled.
- Formulation comparisons match original/linked models by instance,
  setting, budget and repetition. Completed-pair work and iteration
  counts retain their own denominators. The unchanged original
  predictions receive an explicit item-by-item audit in Appendix K.
- Cut classes are parsed from actual logs, not inferred from a textbook.
- Censored scaling runtimes are lower bounds on time to optimality.
  Nodes and enumeration's complete vectors are different units:
  2^m for CFL and 3^m valid mode patterns for modular C.

## Files and provenance

- Part3_Team7.pdf and Part3_Team7_Main.pdf: full and main-only reports.
- Part3_Team7.tex, source/report_template.tex and figures/: portable
  LaTeX source and figures rebuilt by build_report.py.
- analysis_part3.py: stratified summaries, paired cohorts, completed
  roots, cost accounting, repeated-time statistics and new checks.
- collect_results.py: primary records, certified/interval references,
  explicit evidence sources and primary consistency checks.
- audit_saved_solutions.py: independent reconstruction of saved primal
  vectors with NumPy and the immutable generator.
- run_part3.py, complete_roots.py, run_supplement.py and run_parallel.py:
  optimization runners and separate protocols.
- results/: canonical original observations and generated analysis CSVs.
- root_diagnostics/: separate root-only observations.
- supplement/: predeclared plan, hardware, raw long/repeat results,
  callbacks, solutions and logs.
- reference/: supplied certificates, hashes and preserved original tables.
- vendor/: byte-unchanged Part 1 data generator and model builder.
- tests/: mathematical, exhaustive tiny-model, cohort, censoring,
  root-gap, accounting and provenance validation.
- SOURCES.md, CONTRIBUTIONS.md and REVISION_NOTES.md.
- package_submission.py: completed-grid, PDF, test, original-record and
  credential checks, SHA-256 manifest and submission ZIP generation.

The six-page main text combines with Parts 1/2's three pages each for
the twelve-page main-report limit. Contributions use the supplied team
allocation. Keep the real repository history. License files and secret
values are excluded from the distribution.
