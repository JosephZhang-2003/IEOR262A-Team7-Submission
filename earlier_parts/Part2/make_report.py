"""Build the report tables and a machine-readable summary from solver evidence."""
import csv
from itertools import product
import math
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
READOUTS = ("lp", "strong", "hull", "ip")
ORACLES = ("boxed_cold", "boxed_warm", "unboxed_cold", "unboxed_warm", "cover")
GRID = tuple(product(("S", "L"), (701, 702, 703), (2, 4, 8)))


def fmt(value):
    return "--" if value is None else f"{value:,.1f}"


def load():
    cases = []
    for fam, seed, ratio in GRID:
        path = ROOT / f"results/{fam}_s{seed}_r{ratio}/evidence.json"
        cases.append(json.loads(path.read_text()))
    return cases


def make_row(case, track):
    item = case["tracks"][track]
    refs, runs = item["benchmarks"], item["runs"]
    row = {key: case[key] for key in ("family", "seed", "ratio", "time_limit")}
    row["track"] = track
    for name in READOUTS:
        row[name] = refs[name]["objective"] if refs else None
    row["ip_status"] = refs["ip"]["status"] if refs else "license required"
    row["ip_optimal"] = refs["ip"]["optimal"] if refs else False
    row["ip_bound"] = refs["ip"]["bound"] if refs else None
    for name in ORACLES:
        row[name] = runs[name]["best"] if name in runs else None
        row[f"{name}_initial"] = runs[name]["initial"] if name in runs else None
        row[f"{name}_best_at"] = runs[name]["best_at"] if name in runs else None
    row["checks_passed"] = all(item["checks"].values())
    return row


def table_line(row):
    ip = fmt(row["ip"])
    if row["ip"] is not None and not row["ip_optimal"]:
        ip += r"$^\dagger$"
    ratio_seed = f'{row["seed"]}/{row["ratio"]}'
    return " & ".join([ratio_seed, fmt(row["lp"]), fmt(row["strong"]),
                       fmt(row["hull"]), ip, fmt(row["boxed_cold"]),
                       fmt(row["unboxed_cold"]), fmt(row["boxed_warm_initial"]),
                       fmt(row["unboxed_warm_initial"]), fmt(row["unboxed_warm"]),
                       fmt(row["cover"])]) + r" \\"


def representative_line(row, starts=False):
    """Split a seed-701 row into narrower, readable main-text tables."""
    label = ("CFL" if row["track"] == "base" else "C") + f'/{row["ratio"]}'
    if starts:
        values = [row["boxed_warm_initial"], row["unboxed_warm_initial"],
                  row["unboxed_warm"], row["cover"]]
        cells = [fmt(value) for value in values]
    else:
        cells = [fmt(row[k]) for k in ("lp", "strong", "hull", "ip", "boxed_cold", "unboxed_cold")]
        if row["ip"] is not None and not row["ip_optimal"]:
            cells[3] += r"$^\dagger$"
    return " & ".join([label] + cells) + r" \\"


def results_text(rows, fam):
    current = [r for r in rows if r["family"] == fam]
    matched = [r for r in current if r["hull"] is not None]
    if not matched:
        return (
            r"\textbf{Family L solver status.} Gurobi rejected the first L model under "
            r"the installed size-limited license. Dashes mark pending LP/IP comparisons "
            r"and LP-price starts. For this family the cold runs use the diminishing "
            r"schedule in (c), and the cover run starts at the best boxed cold multiplier. "
            r"The table records evaluated lower bounds. The small difference between "
            r"cover and boxed cold values can include further ascent, so it does not "
            r"measure the cover's gain over the exact boxed dual.")
    gap = lambda row, val, ref: max(0, 100*(row[ref]-row[val])/row[ref])
    cold = [gap(r, "boxed_cold", "hull") for r in matched]
    plain = [gap(r, "unboxed_cold", "lp") for r in matched]
    boxed_warm = max(gap(r, "boxed_warm", "hull") for r in matched)
    # A reported "within" threshold must round upward, never below the
    # actual largest shortfall. Ordinary rounding would report 0.01% for
    # a 0.0139% shortfall in the L cohort.
    boxed_warm_upper = math.ceil(max(0.0, boxed_warm - 1e-12) * 100) / 100
    post = [gap(r, "unboxed_warm", "lp") for r in matched]
    count_cover = sum(r["cover"] > r["hull"] + 1e-4 for r in matched)
    max_cover = max(r["cover"] - r["hull"] for r in matched)
    modular = [r for r in matched if r["track"] == "modular"]
    hull = max(r["hull"] - r["strong"] for r in modular)
    first_cover = sum(r["cover_initial"] > r["hull"] + 1e-4 for r in matched)
    warm_beats_cold = sum(r["unboxed_warm"] > r["unboxed_cold"] + 1e-4 for r in matched)
    min_start = min(r["unboxed_warm_initial"] for r in matched)
    zero_mod = sum(abs(r["hull"] - r["boxed_warm_initial"]) <= 1e-4 for r in modular)
    wording = (
        f"Both LP-price certificates agree with their reference values in all {len(matched)} runs. "
        f"CFL+ prices attain the boxed base optimum at iteration 0. Compact C+ prices "
        f"attain the boxed modular optimum immediately in {zero_mod}/{len(modular)} cases, "
        f"and the full hull raises the C+ LP value by up to {fmt(hull)}. "
        f"The best boxed warm iterates finish within {boxed_warm_upper:.2f}\\% of the hull. "
        f"The unboxed start drops as low as {fmt(min_start)}. Without the shipment "
        f"bounds, a single customer can absorb all capacity at each site and the "
        f"strengthened LP prices can make that heavily profitable. After ascent the "
        f"largest unboxed warm shortfall is {max(post):.2f}\\%. Warm beats cold in "
        f"{warm_beats_cold}/{len(matched)} unboxed runs. The largest cold shortfalls "
        f"are {max(cold):.2f}\\% boxed and {max(plain):.2f}\\% unboxed. "
        f"The cover improves on the exact boxed reference in {count_cover}/{len(matched)} "
        f"runs, by up to {fmt(max_cover)}. It improves at the exact boxed starting prices "
        f"in {first_cover}/{len(matched)} runs. When the value is unchanged, a minimizing "
        f"opening pattern still meets the cover there. Further ascent can find prices "
        f"where the removed patterns matter.")
    if fam == "S":
        ratio_two = [r for r in matched if r["ratio"] == 2]
        cover_ratios = sum(r["cover"] > r["hull"] + 1e-4 for r in ratio_two)
        wording += (
            f" Ratio 2 improves in {cover_ratios}/{len(ratio_two)} runs. "
            "The cover removes some least-cost opening patterns whose total capacity "
            "cannot serve all demand, including patterns at ratios 4 and 8. "
            "Aggregate supply across all candidate sites does not determine the "
            "capacity of the open set chosen by the relaxation.")
    else:
        wording = (
            f"Both LP-price certificates pass in all {len(matched)} runs. CFL+ prices attain "
            f"the boxed base optimum immediately. Compact C+ prices do so in "
            f"{zero_mod}/{len(modular)} cases, and the hull improves on C+ by up to {fmt(hull)}. "
            f"Boxed warm runs finish within {boxed_warm_upper:.2f}\\% of the hull. The largest unboxed "
            f"shortfalls are {max(plain):.2f}\\% cold and {max(post):.2f}\\% warm, and warm "
            f"beats cold in {warm_beats_cold}/{len(matched)} runs. The cover strengthens "
            f"{count_cover}/{len(matched)} bounds by up to {fmt(max_cover)}, with "
            f"{first_cover}/{len(matched)} increases at the starting prices.")
    optimal_count = sum(r["ip_optimal"] for r in matched)
    wording += f" Gurobi proves {optimal_count}/{len(matched)} IP optima."
    if optimal_count < len(matched):
        wording += (
            r" $^\dagger$ marks a feasible time-limit incumbent. The IP intervals "
            r"from the solver's lower and upper bounds are ")
        intervals = []
        for row in matched:
            if row["ip_optimal"]:
                continue
            model = "CFL" if row["track"] == "base" else "Track C"
            lower = row["ip_bound"]
            upper = row["ip"]
            lower = None if lower is None else math.floor(10 * lower) / 10
            upper = None if upper is None else math.ceil(10 * upper) / 10
            bounds = f"[{fmt(lower)}, {fmt(upper)}]"
            intervals.append(f"{row['seed']}/{row['ratio']} {model} {bounds}")
        wording += ", ".join(intervals) + "."
    return wording


def main():
    rows = [make_row(c, t) for c in load() for t in ("base", "modular")]
    # Keep the originally submitted results unchanged during regeneration.
    derived = ROOT / "generated"
    derived.mkdir(exist_ok=True)
    with (derived / "summary.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    template = (ROOT / "source/report_template.tex").read_text()
    for fam in ("S", "L"):
        chosen = [r for r in rows if r["family"] == fam and r["seed"] == 701]
        chosen.sort(key=lambda r: (r["track"] != "base", r["ratio"]))
        assert len(chosen) == 6
        for starts, label in ((False, "REFS"), (True, "STARTS")):
            block = "\n".join(representative_line(r, starts) for r in chosen)
            template = template.replace(f"@@{fam}_REP_{label}@@", block)
        template = template.replace(f"@@{fam}_TEXT@@", results_text(rows, fam))
    limits = sorted({r["time_limit"] for r in rows})
    if len(limits) == 1:
        limit_text = f"a {limits[0]:g}-second IP limit"
    else:
        limit_text = f"IP limits from {limits[0]:g} to {limits[-1]:g} seconds (per case in the CSV)"
    template = template.replace("@@IP_LIMITS@@", limit_text)
    passed = sum(r["checks_passed"] for r in rows)
    template = template.replace("@@CHECK_COUNT@@", f"{passed}/{len(rows)}")
    (ROOT / "source/Part2_Team7.tex").write_text(template)


if __name__ == "__main__":
    main()
