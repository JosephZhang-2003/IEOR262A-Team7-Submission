# Team 7 Part 2 predictions

Recorded before running the Part 2 experiments. The grid is S and L, each
with all nine seed/ratio pairs from {701, 702, 703} × {2, 4, 8}.

- (a)–(b) The evaluator should agree with enumeration on small instances.
  A demand residual from its minimizer should satisfy the supergradient
  inequality even when the chosen minimizer is tied.
- (c)–(d) The boxed base dual optimum will equal CFL+ LP, and the unboxed
  optimum will equal CFL LP. The corresponding modular optima will equal
  the full local-hull LP and C LP, respectively. The full hull may improve
  on compact C+ when fractional module mixtures use its weaker links.
  With a finite iteration budget, cold runs should approach the reference
  values. The CFL+ LP prices should certify the boxed base bound immediately.
  Warm-starting the unboxed run from the strengthened LP prices should
  generally require further moves, since those prices come from a different
  relaxation.
- (e) The aggregate constraint will never weaken the exact dual bound.
  I expect measurable improvement on at least one S case at ratio 2, where
  discarded open sets may be nearer to the cover threshold. Some runs may
  show zero gain if the cover is already met by the minimizing open sets.
  A bound equal to the boxed reference at the tested iterates alone does
  not prove equality of the dual optima.
