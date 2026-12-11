# IEOR 262A Deliverable 2 · Team 7

The three-page English report covers Part 2(a)–(e), Track C, and the Part 3 plan.
The main tables show seed 701, while Appendix Q in the combined report gives
all 36 saved track/instance rows in larger, split tables.
The design uses all combinations of families S/L, seeds 701/702/703, and ratios 2/4/8.
The 18 instances each have a base CFL and a modular Track C record.

## Experiments

Each case has original and strengthened LP benchmarks, an IP benchmark,
zero-start and LP-price-start supergradient runs, and a capacity-cover run
started at the exact boxed-dual LP prices. The compact Track C benchmark
matches Part 1. Its full local hull uses separate small and large shipments for the boxed-dual
reference.

## Files

- `lagrangian.py` evaluates the boxed, unboxed and cover relaxations and runs
  supergradient ascent. It chooses modes by fractional knapsack or an exact
  capacity-deficit dynamic program, with no Gurobi calls in the oracle.
- `run_part2.py` reuses the adjacent `Part1` generator and model functions,
  solves benchmarks, and saves objective values, demand duals, feasibility
  residuals, convergence traces, Gurobi logs and the primary LP/IP exports.
- `results/summary.csv` contains per-track values and run status. Each case's
  `evidence.json` contains the traces, best multipliers, dual certificates where
  available, and consistency checks.
- `predictions.md` records predictions made before running the experiments.
- `test_part2.py` independently enumerates a small instance, checks supporting
  hyperplanes, solves a toy modular hull, compares the archived Part 1 instance,
  and reevaluates the saved bounds.
- `make_report.py` generates the CSV and LaTeX tables from the evidence.
  `source/report_template.tex` holds the fixed report prose and table layout.
  `make_part2_appendix.py` rebuilds the complete Appendix Q tables.
  The current combined-report component is `../Part2_Team7.pdf`. Rebuild all components with `python build_final_report.py` from the package root.

## Reproduce

Run from this directory with Python 3.12.

```bash
python -m pip install -r requirements.txt
python run_part2.py --out rerun_all
python run_part2.py --families L --seeds 701 --ratios 4 --time-limit 240 --out rerun_L_701_4
python run_part2.py --families L --seeds 702 --ratios 8 --time-limit 240 --out rerun_L_702_8
python -m unittest -v test_part2
python make_report.py
```

The full experiment requires an academic or other unrestricted Gurobi license. Use `--families`, `--seeds`, and
`--ratios` to rerun selected cases. A MIP has a 120-second time limit by default. The two L cases above were
rerun at 240 seconds after their first Track C solve hit the cap.
A time-limited incumbent is displayed with a dagger, and its bound and solve
status are in the CSV. LP duals are taken from optimal LP solves. The license
file is stored outside this project.

`make_report.py` writes `generated/summary.csv` and `source/Part2_Team7.tex`, preserving the archived summary. The reported historical time-limited values are distinguished from later certified integer optima.
