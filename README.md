# IEOR 262A Part 3 - Team 7 - Track C

The report uses the submitted Parts 1/2's English monochrome LaTeX style.
The main text is at most six pages; detailed numerical evidence follows
in appendices. Original experimental observations are preserved.

This revision addresses the review's mechanism and evidence questions:
first-feasible cost versus proof time; solver-heuristic activity under
MIPFocus=1; direct implied-cut/linked-LP comparisons; event-specific
root/log verification; and millisecond first-incumbent displays.
The new optimization series completes the final three L cases with 108
trials at 120 seconds. The earlier six-case/216-trial long-budget cohort,
all twenty 120-second scaling confirmations and all other supplied
evidence remain unchanged. All nine assigned L cases now have complete
120-second grids: 324 trials matched to the original 324 ten-second trials.

## Separate experimental series

1. Original primary grid: 648 ten-second MIP trials, 72 certified initial
   LPs, both families, nine assigned instances per family, both tracks,
   both formulations, all nine settings.
2. Scaling: 20 ten-second baseline trials, m=20,40,60,80,100 and n=5m,
   seed701 and ratio4. These are not extended to a longer budget.
3. Root-only measurements: 23 separate trials complete roots censored by
   the original budget. They stop at the first callback certifying that
   the root has ended. Their times never replace primary search times.
4. Predeclared long-budget cohort: L/701/2, L/702/4, L/703/8; 108 retained
   MIPs from the supplied version, with 120 seconds each, both tracks/formulations, all nine settings.
5. Serial timing repetitions: the corresponding three S instances,
   five repetitions of all four formulations and nine settings: 540 MIPs.
   Each has ten seconds; the five fresh repetitions run serially.
6. Retained scaling confirmation: all twenty original size/model cells,
   with a uniform 120-second native budget. All 20 find incumbents;
   14 prove optimality and 6 reach the time limit. Baseline controls
   are unchanged. Raw records are in supplement_scaling120/results;
   its plan and hardware metadata predate the first confirmation run.

7. L strategy extension: L/701/4, L/702/8, L/703/2, all four models
   and nine settings, 108 additional MIPs at 120 seconds. Results are
   in supplement_L120_extension/long120/results. Its plan preserves
   the original six-case request and dated amendment to three cases.
   The first selected case had begun before the amendment; do not
   describe this amended extension as a blind preregistration.
   Its amended completion and interruption history are retained unchanged.
8. Final L batch: L/701/8, L/702/2, L/703/4, all four models and nine
   settings, 108 new MIPs at 120 seconds. Its separate pre-execution plan
   fixes every cell, preserves previous native hashes and selects L/701/8
   for the additional search plots. Raw data and metadata are in
   supplement_L120_final. Combined comparisons match all nine assigned
   cases at both budgets; summaries also retain all three batches separately.

supplement/plan.json predates the initial supplementary solves, fixes the cases,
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
concurrency are in supplement/environment.json; each extension records
its own matching CPU/software/concurrency snapshot in
supplement_L120_extension/environment.json and
supplement_L120_final/environment.json. Primary provenance is retained
separately. Do not pool runtime observations across budgets; complete
long-budget cells retain an execution_batch field for cohort checks.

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

The supplementary runners construct one heuristic per case/track/repetition,
reuse it across two formulations, and record both a standalone charge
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
    python verify_report.py
    python build_combined_reports.py
    python package_submission.py --output-dir ../submission_output

Alternatively compile each TeX file twice with pdflatex. Upload the
TeX sources and figures directory together when using Overleaf.
The NumPy audits and analysis do not optimize models. The tiny exhaustive
solver tests require an available Gurobi license. Algebra/cohort tests can
be run separately with:

    python -m unittest discover -s tests -p test_analysis.py -v

To resume the separate twenty-cell confirmation, with an externally
configured academic license:

    python run_scaling120.py

To resume the three-case L extension without changing any original grid:

    python run_long120_extension.py

To resume the separate final three cases while preserving matching records:

    python run_final_L120.py

Matching optimal and time-limit records are preserved on resume. There
is no extra run that disables NoRel or changes another control. The new
records also retain read-only snapshots of effective solver parameters,
the first feasible objective/phase, and a root-passage witness.

## Resume or reproduce computations

Keep an academic license outside this directory. To resume the delivered
primary grid, root-only measurements and supplement:

    python run_part3.py --families S L --scaling --time-limit 10 --resume --resume-completed
    python complete_roots.py
    python run_supplement.py
    python run_long120_extension.py
    python run_final_L120.py
    python run_scaling120.py

The supplementary runner resumes matching executed trials, including
time limits, in its separate directories. Original files are never used
as destinations for supplemental solves. All 324 combined long trials have the
same budget, and every assigned L case receives all nine settings. The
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
supplement, supplement_L120_extension and supplement_L120_final folders;
run_supplement.py, run_long120_extension.py and run_final_L120.py record
fresh plans there. Retain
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
- MIPNODE_OBJBND is a global best bound at that callback; it is not the
  current-node objective. Logs with zero explored/zero unexplored nodes
  and zero explored/open children represent different snapshots.
  root_log_audit.csv preserves both, their source lines and their
  actual printed precision. For 24 preselected S/L/701/4 checks, every
  last-root callback matches at least one adjacent printed state.
- H markers identify solver-heuristic solutions, not a particular
  heuristic. Focus 1 retains Heuristics=0 but has H markers. Gurobi 14
  automatically enables the NoRel tree heuristic under focus 1 when
  NoRelTreeHeur remains at its default -1. The effect is an overall
  strategy effect, not an isolated node-order experiment.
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
- First-incumbent table columns use milliseconds. Very small positive
  values that would round to zero display an inequality instead.
  CSV/native JSON retain their original full-precision seconds.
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
- audit_solver_logs.py: native H/star markers, root-stage and departure
  snapshots, printed precision and representative source-line checks.
- run_scaling120.py and supplement_scaling120/: the new, separate
  twenty-trial experiment; its immutable-input plan hashes the retained
  version-3 native evidence before any new solve.
- earlier_parts/: unchanged supplied Parts 1/2 reports and complete
  source/results. Their combined six pages plus the six-page Part 3
  form the twelve-page combined main PDF. Supporting appendices remain
  separate from this limit.
- reproducibility/revision_history.bundle: genuine history of importing
  the supplied Part 3 snapshot and performing this revision. No past
  team commits or member authorship are fabricated. Large raw evidence
  is present in the ZIP and pinned by the distribution SHA-256 manifest;
  the code/history bundle need not duplicate these raw datasets.
- SOURCES.md, CONTRIBUTIONS.md and REVISION_NOTES.md.
- package_submission.py: completed-grid, PDF, test, original-record and
  credential checks, SHA-256 manifest and submission ZIP generation.
- verify_report.py: current page counts, 11-point document class, main/full
  agreement, TeX box warnings and text clipping checks; it replaces the
  superseded report_qa.json from earlier snapshots when the PDFs are rebuilt.

The six-page main text combines with Parts 1/2's three pages each for
the twelve-page main-report limit. Contributions use the supplied team
allocation. Keep the real repository history. License files and secret
values are excluded from the distribution.

## Submission items that remain the team's responsibility

Read SUBMISSION_CHECKLIST.md. At the user's explicit instruction, the
course's Responsibility rule (4) acknowledgment for Part 3 has not been added.
This package therefore makes no claim of complete submission-policy
compliance or a guaranteed score. The supplied Parts 1/2 are included
unchanged; their theoretical content has not been rewritten here.
Their preexisting tool/source statements are retained without alteration.
The original team repository history was not supplied. The included
bundle records only actual snapshot import/revision work, with real
commit dates and tooling authorship, not the team's prior history.

To inspect the included history without changing report/data files:

    git init
    git fetch reproducibility/revision_history.bundle
    git log FETCH_HEAD

The S/701/4 illustration also reports the observed time to a solution
within 1% of its independently certified optimum. This is a descriptive
after-solve metric, not an input to the heuristic or solver. Missing
threshold crossings stay missing. Historical first-objective traces
were checked against their saved native first timestamps.

Completed-controller resume guards preserve the existing supplemental
logs and metadata when all requested trial records already match their
prescribed budgets and controls. The genuine revision bundle is built
from the validated source/report changes, not from fabricated past
team commits. create_revision_history.py is for recording a new local
revision when a repository is present; ordinary report rebuilds reuse
the delivered history bundle.

## Amended three-case L extension

The extension initially targeted the six remaining L cases. The user then
requested only three additional cases (108 MIPs). The initial plan and the
dated scope amendment are preserved. The already-running L/701/4 workers
finish their selected case; subsequent workers for deferred cases exit
without optimization. The initial controller retains its obsolete
six-case completion check and can therefore report an incomplete target.
The current runner preserves that status/outcome history and finalizes the
actual amended 108-cell grid without rerunning matching completed trials.
This is a controller/scope event, not a fabricated solver failure or proof.

long120_batch_summaries.csv retains full counts, primal/dual bounds and
conditional-time/gap denominators by the initial, extension and final batches;
long120_batch_comparisons.csv contains same-case pairs within each batch.
long120_budget_pairs.csv records every same-case/setting cross-budget pair,
including both source paths, incumbents, bounds, gaps, native times and statuses.
All nine-case aggregates use identical matched cases. No result from a
different budget fills a missing long-budget cell.
The saved original predictions are unchanged.

L/701/4 shares its input with the m=100, n=500, seed=701, ratio=4
scaling cell. The earlier scaling-baseline runs remain a separate series;
the extension reruns its own baseline and all eight variants. These
replicate baseline measurements are not extra independent strategy cases.

## Preserved interruption and restart

After 95 of the 108 extension cells were finalized, the execution
environment restarted during an unfinalized attempt. Its native log is
retained under interrupted_runs, and the initial controller status/stdout
are in controller_history. resume_plan.json fixes the thirteen missing
cells and the hashes of the completed native records before the resume.
The resumed runner skips those ninety-five cells and retains matching
optimal/time-limit records. An unfinished attempt is not assigned a
fabricated solver termination status. The saved per-case/track start is
reused across the restart; standalone MIP-start costs still include its
original measured construction cost. No idle time is counted as solve time.

## Completion of the final three L cases

After the amended first extension was completed, the user requested the
last three assigned cases, L/701/8, L/702/2 and L/703/4. Their separate
supplement_L120_final/plan.json fixes 108 new cells before the batch starts,
with the same nine one-factor settings, 120-second limit, one solver thread
and maximum two concurrent solver processes. It hashes the earlier native
evidence without changing the original predictions or the old amendment.
The full assigned seed-by-ratio grid is now covered at both budgets.
This removes within-grid case selection but does not establish a ranking
for an unobserved population. Batch-specific tables remain available.

The final runner retains matching completed records before checking the
license. If an execution is interrupted, it archives unfinalized attempts
under interrupted_runs before resuming missing cells. Such attempts never
receive a fabricated solver status. A hardware/software/concurrency change
requires a separately labeled replication; it is not silently pooled.

reference/revision5_tables preserves the previous report's derived tables;
the canonical results/ tables and PDF exports reflect the complete grid.
long120_budget_summaries.csv also gives per-model/setting cross-budget
feasibility/proof counts, valid-bound counts and paired gap means on the
identical subset with gaps in both runs. The report displays these in Appendix P.
