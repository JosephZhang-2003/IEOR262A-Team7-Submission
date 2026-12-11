# IEOR 262A — Team 7 final submission

The definitive report is `Team7_Final_Report.pdf` (12 pages of main text plus
Part 3 appendices). `Team7_Final_Main.pdf` contains the same 12 main pages.
The two PDFs are generated from the revised Part 1 and Part 2 source files and
`Part3_Team7.tex`. The AI-use statement appears once, at the end of the main
report. Individual Part 1 and Part 2 component PDFs are regenerated from the revised
sources; their shared AI-use statement appears only in the combined main report.
Sources and tools are consolidated at the end of the main report, with
numbered course results and citations retained at their points of use. The
component PDFs use the page numbers of their positions in the combined report.

## Report changes in this revision

- Unified the three parts' body type, margins, title and heading styles, and
  made page numbering continuous through the appendices. Wide result tables
  use smaller type so that their columns fit.
- Consolidated source descriptions and tool uses on the final main-text page;
  citation labels remain in the relevant proofs and formulations. The
  `SOURCES.md` file supplies links and additional source details.
- Consolidated the AI-use statement at the end of the main report, using the
  team-confirmed scope. Corrected the Part 2 plan's LP gap denominator to the
  IP optimum and distinguished historical time-limited incumbents from the
  later certified L/703/8 optima.
- Restored an editable Part 2 report template and aligned the Part 2 runner and
  tests with the supplied `earlier_parts/Part1` directory. Report regeneration
  writes its derived summary to `earlier_parts/Part2/generated/` rather than
  overwriting the historical `results/summary.csv`.
- Clarified the Part 3 root callback as a root-stage global-bound proxy; no
  callback value, solver result, numerical experiment, or assigned solver
  setting was changed.
- Preserved the previously supplied revision-history bundle and added this
  actual revision. The team's earlier original repository history was not
  present in the supplied material and is not invented here.

## Rebuild the final report without rerunning optimization

Requirements: Python 3.12, the packages in `requirements.txt`, and Tectonic.
Run from this directory:

```bash
python -m pip install -r requirements.txt
python build_final_report.py
python verify_revision.py
```

The builder reconstructs Part 1 and Part 2 TeX from the saved evidence,
compiles the included Part 3 TeX, and merges the 3 + 3 + 6 main pages. It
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
```

Those checks use saved evidence and NumPy; they do not require a Gurobi
license. The original 17-test Part 1 and 28-test Part 3 transcripts document
runs in the earlier recorded environment; a transcript is not a claim that the
full suite was rerun during this report revision. The full optimization tests
and large instances require Pyomo, Gurobi and an unrestricted academic license.

For an independent Part 2 sample run, use a *new* output directory:

```bash
python run_part2.py --families S --seeds 701 --ratios 4 --out rerun_s701_r4
```

Run that command from `earlier_parts/Part2`. Omitting `--out` writes into the
archived results directory, so use a separate destination for new experiments.
The full Part 3 grid, logs, primal solutions, 10-second and 120-second batches,
scaling runs, and root-only diagnostics remain in their separate directories.
Budgets and measured timings should be compared within the documented cohorts.

## Files

- `earlier_parts/Part1/`: Part 1 models, template, tests and saved results.
- `earlier_parts/Part2/`: Part 2 oracle, runner, restored template and evidence.
- `source/report_template.tex`, `Part3_Team7.tex`, `figures/`: Part 3 sources.
- `results/`, `root_diagnostics/`, `supplement*/`: observed logs, solutions,
  diagnostics, plans, and separately labelled 10-/120-second experiment batches.
- `reproducibility/revision_history.bundle`: actual available revision history.
- `reference/`: preserved benchmarks, handout and provenance records.
- `SUBMISSION_CHECKLIST.md` and `REVISION_NOTES.md`: scope and manual checks.

No license file or credential belongs in the submission. Before submitting,
team members should confirm the final AI-use statement and supply their actual
earlier repository history if the course requires it.
