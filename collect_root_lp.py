"""Measure one fresh end-of-root LP objective without touching archived runs."""
import argparse
from pathlib import Path

from run_part3 import ROOT, family, solve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=["S", "L"], required=True)
    parser.add_argument("--seed", type=int, choices=[701, 702, 703], required=True)
    parser.add_argument("--ratio", type=int, choices=[2, 4, 8], required=True)
    parser.add_argument("--track", choices=["base", "modular"], required=True)
    parser.add_argument("--strong", action="store_true")
    parser.add_argument("--variant", choices=["all_cuts", "implied_cuts"], required=True)
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="A new directory outside the archived results")
    args = parser.parse_args()
    case = f"{args.family}_s{args.seed}_r{args.ratio}"
    form = f"{args.track}_{'strong' if args.strong else 'original'}"
    out = args.output_dir.resolve() / case / form
    protected = [ROOT / name for name in ("results", "root_diagnostics", "supplement",
                 "supplement_scaling120", "supplement_L120_extension", "supplement_L120_final",
                 "earlier_parts", "reference")]
    if any(out == path.resolve() or path.resolve() in out.parents for path in protected):
        raise SystemExit("Choose an output directory separate from archived evidence.")
    if (out / f"{args.variant}.json").exists():
        raise SystemExit("Output already exists; choose a fresh output directory.")
    instance = family(args.family, args.ratio, args.seed)
    result = solve(instance, args.track, args.strong, out, variant=args.variant,
                   limit=args.time_limit, stop_after_root=True, capture_root_lp=True)
    print(f"{case} {form} {args.variant}: {result['root_lp_measurement']}")
    print(f"root LP objective: {result['root_lp_objective']}")
    print(f"root-stage global-bound proxy: {result['root_bound']}")
    return 0 if result['root_lp_objective'] is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())
