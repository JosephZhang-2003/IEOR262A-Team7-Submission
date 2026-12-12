# IEOR 262A — Team 7 final submission

The definitive report is `Team7_Final_Report.pdf` (12 pages of main text,
Part 3 evidence appendices, Appendix Q with complete Part 2 tables, then Appendix R with the optional target-free confirmation).
`Team7_Final_Main.pdf` contains the same 12 main pages.
The two PDFs are generated from the revised Part 1 and Part 2 source files and
`Part3_Team7.tex`. The AI-use statement appears once, at the end of the main
report. Individual Part 1 and Part 2 component PDFs are regenerated from the revised
sources; their shared AI-use statement appears only in the combined main report.
Sources and tools are consolidated at the end of the main report, with
numbered course results and citations retained at their points of use. The
component PDFs use the page numbers of their positions in the combined report.

## Report and evidence

The included plans, solver logs, measurements, predictions and certificates
document the reported experiments. The revision-history bundle contains the
available recorded history; the earlier team repository was not supplied.

## Rebuild the final report without rerunning optimization

Requirements: Python 3.12, the packages in `requirements.txt`, and Tectonic.
Run from this directory:

```bash
python -m pip install -r requirements.txt
python build_final_report.py
python verify_revision.py
```

The builder reconstructs Part 1, Part 2 and the detailed Part 2 appendix from
saved evidence, compiles the included Part 3 TeX, and merges the 3 + 3 + 6 main pages. It
writes the two final PDFs and `combined_report_sources.json`; it does not
rerun the optimizer. Tectonic may need access to a TeX bundle on the first run.
`Part3_Team7.tex` is the included generated source. To regenerate its tables
and figures from all saved records first, run `python build_report.py` with the
pinned Python packages. This refreshes derived root-level tables, so keep the
supplied snapshot when an independent comparison is desired.

## Checks and independent reruns

```bash
cd earlier_parts/Part1
python -m unittest -v test_report
cd ../Part2
python -m unittest -v test_oracle_offline
python -m unittest -v test_readable_tables
```

Those checks use saved evidence and NumPy; they do not require a Gurobi
license. The original 17-test Part 1 and 28-test Part 3 transcripts document
earlier runs. The preceding numerical revision reran the complete Part 3 suite,
including optimization tests and new vector-evidence checks; its transcript is
`results/interpretation_test_results.txt`; the earlier root-LP test transcript
  remains in `results/exact_root_lp_test_results.txt`. Full optimization tests and large
instances require Pyomo, Gurobi and an unrestricted academic license.

The 144-case root log audit and offline callback-arithmetic checks are:

```bash
python audit_root_measurements.py
python -m unittest -v tests/test_root_lp_measure.py
python analyze_exact_root_lp.py
python analyze_b_root_lp.py
python analyze_interpretation.py
python -m unittest discover -s tests -v
```

To collect a **new** final root relaxation objective for one case, use an
available Gurobi installation/license and a fresh output directory:

```bash
python collect_root_lp.py --family S --seed 701 --ratio 4 --track base --variant implied_cuts --output-dir root_lp_validation
```

Use `--variant all_cuts`, `--strong`, `--track modular`, or the L family as
needed. The final field is `root_lp_objective`; it is obtained from the last
optimal `MIPNODE_REL` vector only when root completion is observed. An
incomplete root or missing callback remains unavailable. The earlier
`root_bound` field remains the historical global-bound proxy; the new run is
separate and must not replace an original trial or its timing. A size-unlimited
academic Gurobi license is required for family L.

For the fixed 144-case S/L cut grid, preview the plan first, then run it in a
fresh directory:

```bash
python collect_root_lp_grid.py --time-limit 300 --workers 2 --output-dir root_lp_validation --dry-run
python collect_root_lp_grid.py --time-limit 300 --workers 2 --output-dir root_lp_validation
```

The grid uses at most two single-thread worker processes. The cap is uniform,
but each run stops after root passage or optimal termination. Use
`--families S` to measure 72 small cases only.
Pass `--resume` after interruption; existing records, including time limits,
are retained. A new directory is required to rerun a time-limited diagnostic.
The included batch is `root_lp_measurements/runs/`; its plan and environment
metadata identify this diagnostic cohort. To build the report from a new batch,
explicitly select that directory in `analyze_exact_root_lp.py`; its validation
requires all 144 cells and the documented 300-second settings. Run the analysis,
`build_report.py`, then `build_final_report.py`. Original proxy records remain
separate. `results/exact_root_lp.csv` keeps round-trip floating-point precision,
per-instance closure, remaining root gap and evidence paths. Group means average
the per-instance ratios; zero initial LP gaps have no closure ratio. The frozen
hashes in `root_lp_measurements/original_native_sha256.json` check preservation
of 6,900 supplied native files.

For an independent Part 2 sample run, use a *new* output directory:

```bash
python run_part2.py --families S --seeds 701 --ratios 4 --out rerun_s701_r4
```

Run that command from `earlier_parts/Part2`. Omitting `--out` writes into the
archived results directory, so use a separate destination for new experiments.
The full Part 3 grid, logs, primal solutions, 10-second and 120-second batches,
scaling runs, and root-only diagnostics remain in their separate directories.
Budgets and measured timings should be compared within the documented cohorts.

## Additional Part 3(b) root measurements

```bash
python collect_b_root_lp.py --output-dir fresh_b_root_validation --time-limit 300 --workers 2
```

Keep new measurements separate from the included batch. The report analysis
uses `root_lp_baseline_heuristics/runs/`; `analyze_b_root_lp.py` validates every
relaxation vector, completion witness, input hash, solver control and certified
reference. `results/baseline_heuristic_root_lp.csv` records full precision and
per-instance root LP gaps; grouped means use all nine matched instances. The
`root_bound` field remains the global-bound proxy. Its small changes need not
indicate a changed LP relaxation. Supplementary diagnostic node counts and
times never replace the original 10-/120-second strategy measurements.

## Target-free confirmation and focused audits

The included optional confirmation is independent of the historical Part 2 grid:

```bash
python run_target_free.py
python analyze_interpretation.py
```

The runner refuses to overwrite its saved directory. For an independent rerun,
make a separate copy of the project and, in that copy, rename
`supplement_interpretation/target_free/` to `target_free_archived/` in the same
parent directory before running the commands above. This preserves the earlier
records and gives the runner a fresh output path. Do not erase included evidence. Cases, schedules and source hashes are in
`supplement_interpretation/target_free/plan.json`. All target-free traces are
saved before reading exact reference objectives; the latter are used only for
the separate known-target control and ex-post assessment. The two schedules
differ, so this is not a one-factor causal comparison of target availability.
`build_report.py` regenerates the exception tables and separate node plot;
`build_final_report.py` also regenerates Appendix R. All original native files
are checked against `supplement_interpretation/original_native_sha256.json`.

## Files

- `earlier_parts/Part1/`: Part 1 models, template, tests and saved results.
- `earlier_parts/Part2/`: Part 2 oracle, runner, restored template and evidence.
- `earlier_parts/Part2_Appendix.pdf`: complete, split Part 2 tables (Appendix Q).
- `source/report_template.tex`, `Part3_Team7.tex`, `figures/`: Part 3 sources.
- `results/`, `root_diagnostics/`, `supplement*/`: observed logs, solutions,
  diagnostics, plans, and separately labelled 10-/120-second experiment batches.
- `root_lp_baseline_heuristics/`: additional Part 3(b) plan, vectors, logs and native-evidence preservation hashes.
- `root_lp_measurements/`: retained Part 3(e) root-only plan, metadata, vectors and logs;
  `results/exact_root_lp*.csv`: full-precision measurements and audit tables.
- `reproducibility/revision_history.bundle`: actual available revision history.
- `reference/`: preserved benchmarks, handout and provenance records.

No license file or credential belongs in the submission. Before submitting,
team members should confirm the final AI-use statement and supply their actual
earlier repository history if the course requires it.
