# Sources and tools

- IEOR 262A Fall 2026 project handout, `262A-group-project (2)(1).pdf`,
  provided by the user. Requirements, prescribed solver settings, course
  theorem/section references, experiment grid, reporting rules.
- Team 7 `Part1_Team7_Submission(1).zip`: unchanged `cfl_data.py` and
  `cfl_part1.py`, model notation, Track C, authors, and report design.
- Team 7 `Part2_Team7(1).zip`: the 18 cases' benchmark blocks and solver
  logs, explicitly historical rather than new measurements. The original
  archive hashes and per-case evidence hashes are in `reference/`.
- [N] A. Atamtürk, *A Graduate Course in Mathematical Optimization*, October
  28, 2026 version: Part 1 convexity, convex-hull and extreme-point results.
- [N2] A. Atamtürk, *A Graduate Course in Mathematical Optimization*, November
  21, 2026 version: Part 2 knapsack, Lagrangian-duality and subgradient results.
  The cited version dates are those stated in the supplied reports.
- [B] E. Balas, “Disjunctive programming: Properties of the convex hull of
  feasible points,” *Discrete Applied Mathematics* 89 (1998), 3–44.
  https://doi.org/10.1016/S0166-218X(98)00136-X
  Convex-hull disaggregation for the Part 2 modular formulation.
- [G1] Gurobi Optimizer Reference Manual, Parameter Reference:
  https://docs.gurobi.com/projects/optimizer/en/current/reference/parameters.html
  VarBranch, MIPFocus, Cuts, ImpliedCuts, and common controls.
- [G2] Gurobi Optimizer Reference Manual, Callback Codes:
  https://docs.gurobi.com/projects/optimizer/en/current/reference/numericcodes/callbacks.html
  Native MIP, MIPSOL, MIPNODE bound/incumbent/node/time observations.
- NumPy: arrays and diagnostics; Matplotlib: grayscale figures; standard
  Python libraries: file processing, hashes and independent tests; LaTeX:
  report typesetting; Tectonic: PDF compilation; PyMuPDF: PDF page-count
  and layout inspection. Pyomo constructs every optimization model and Gurobi
  solves it. No alternative solver is substituted for the required solver.

Course references are those explicitly identified by the handout:
Section 5.1.8; Theorem 5.3.1; Remark 5.3.5; Example 5.3.2 and Exercise 11
of Section 5.3; Section 5.5.4; Definition 5.5.9 of Section 5.5.6.
The updated Chapter 5 notes themselves were not included with this request.

- [G3] Gurobi MIP Logging: https://docs.gurobi.com/projects/optimizer/en/current/concepts/logging/mip.html
  H/star solution-origin markers, progress columns and printed bound precision.
- [G4] Additions, Changes, and Removals in Gurobi 14.0:
  https://docs.gurobi.com/projects/optimizer/en/current/reference/releasenotes/changes.html
  Automatic NoRel tree activity under MIPFocus=1; checked against retained logs.

The callback field is the global best bound at its event, while the log may
print a later open-child state. The native log audit preserves both values.

The fresh root-only measurements use the distinction in [G2]: MIPNODE is
called once per root cut pass, and its explored-node count remains zero until
the root is complete. The final such relaxation includes the root cut passes.
The Python `Model.cbGetNodeRel` method returns that relaxation vector only at
an optimal MIPNODE event:
https://docs.gurobi.com/projects/optimizer/en/current/reference/python/model.html#Model.cbGetNodeRel
The collector evaluates the linear objective, including its constant, at that
vector and independently records root completion. Its full-precision numeric
value is distinct from `MIPNODE_OBJBND` and the printed progress log. Saved
vectors permit an independent objective and primal-row audit. These are
floating-point solver measurements, not rational optimality certificates.
