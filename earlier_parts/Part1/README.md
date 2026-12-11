# IEOR 262A Part 1 - Team 7

Members: Zitong Yu, Haotian Zhang, and Yufei Li.
Extension: Track C (modular capacity).
Reported instance: family S, 20 facilities, 80 customers, capacity ratio parameter 4, seed 701.

## Submission contents

- `Part1_Team7.pdf`: the revised three-page component, identical to `../Part1_Team7.pdf`; the final AI statement appears once at the end of the combined main report.
- `cfl_part1.py`: Pyomo formulations and the experiment driver for CFL, CFL+, modular C, and C+.
- `cfl_data.py`: the instructor-provided instance generator, unchanged.
- `test_part1.py`: eight model and solution consistency tests.
- `test_report.py` and `report_evidence.py`: nine additional checks of saved results, solver logs, and report consistency.
- `report_info.json` and `source/part1_report_template.tex`: fixtures required by the report consistency tests.
- `requirements.txt`: the Python dependencies used for the reported experiment.
- `results/`: the complete instance, result summaries, facility-opening and shipment CSVs, original predictions, run metadata, and test transcript.
- `logs/`: the original Gurobi logs for all eight LP/IP solves.
- `instances/`: the eight exported LP models.

## Installation and verification

Extract the ZIP and open a terminal in this directory. The recorded experiment used Python 3.12.14, Pyomo 6.11.0, and Gurobi 14.0.0.

```bash
python -m pip install -r requirements.txt
python -m unittest -v test_part1 test_report
```

The tests include small optimization problems and require a working Gurobi installation and license. They independently reconstruct objectives and feasibility checks from the saved solutions and compare the reported IP statistics with the solver logs. The model and test code is included in full.

## Reproduce the reported optimization experiment

Run the following command from this directory. A separate output directory preserves the submitted experiment files.

```bash
python cfl_part1.py --team 7 --seed 701 --family S --ratio 4 --time-limit 120 --out rerun_s701
```

This solves the LP relaxation and integer program for each of the four formulations and saves new results, solutions, logs, and LP models under `rerun_s701/`.

All LP/IP solves use `Presolve=0`, `Cuts=0`, and `Heuristics=0`. Additional settings are `Threads=1`, `Seed=0`, `MIPGap=0`, `MIPGapAbs=0`, and `TimeLimit=120` seconds. Timing and search statistics can differ across runs; compare objective values and use the statistics from the same run together.

The original experiment records are unchanged. The revised report component is regenerated from the current template and saved evidence. All three member names and their contribution statements appear in the report. The report-check fixtures are included so that the full set of 17 tests can be run from this package.
