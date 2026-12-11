"""Generate readable complete Part 2 tables from the saved evidence."""
import argparse
from pathlib import Path

from make_report import load, make_row, fmt

ROOT = Path(__file__).resolve().parent


def line(row, starts=False):
    label = f'{row["seed"]}/{row["ratio"]}'
    if starts:
        keys = ("boxed_warm_initial", "unboxed_warm_initial", "unboxed_warm", "cover")
    else:
        keys = ("lp", "strong", "hull", "ip", "boxed_cold", "unboxed_cold")
    cells = [fmt(row[key]) for key in keys]
    if not starts and row["ip"] is not None and not row["ip_optimal"]:
        cells[3] += r"$^\dagger$"
    return " & ".join([label] + cells) + r" \\"


def generate(first_page):
    rows = [make_row(case, track) for case in load() for track in ("base", "modular")]
    sections = []
    for family in ("S", "L"):
        for track in ("base", "modular"):
            chosen = [r for r in rows if r["family"] == family and r["track"] == track]
            assert len(chosen) == 9
            title = f"Family {family}, " + ("base CFL" if track == "base" else "Track C")
            refs = "\n".join(line(r) for r in chosen)
            starts = "\n".join(line(r, starts=True) for r in chosen)
            sections.append(r"\topic{Appendix Q. Part 2 detailed results: " + title + "}\n" +
                r"All nine seed/ratio cases are retained. The two tables are joined by Seed/r; costs are rounded to one decimal." + "\n" +
                r"\reftable{" + refs + "}\n" + r"\starttable{" + starts + "}\n" +
                r"LP and LP$^+$ are the compact formulations; Hull is the boxed-dual reference. Cold B/U start with zero multipliers and use the exact LP target for step size and stopping. $B_0,U_0$ use LP$^+$ demand prices; Warm U is the best unboxed iterate. Cover is the best boxed value with the aggregate capacity row." + "\n" +
                r"$^\dagger$ marks a feasible historical time-limit incumbent, not a proof. Later certificates and the original solver intervals are recorded on page 6 and Appendix A." + "\n")
    header = r'''\RequirePackage{fix-cm}
\documentclass[11pt,letterpaper]{article}
\usepackage[margin=0.70in]{geometry}
\usepackage{amsmath,amssymb,booktabs,array,microtype}
\setlength{\parindent}{0pt}
\setlength{\parskip}{4pt}
\newcommand{\topic}[1]{\vspace{3pt}{\large\bfseries #1}\par\vspace{2pt}}
\newcommand{\reftable}[1]{{\normalsize\setlength{\tabcolsep}{4pt}\begin{center}\begin{tabular}{@{}lrrrrrr@{}}\toprule
Seed/r & LP & LP$^+$ & Hull & IP & Cold B & Cold U\\\midrule
#1
\bottomrule\end{tabular}\end{center}}}
\newcommand{\starttable}[1]{{\normalsize\setlength{\tabcolsep}{5pt}\begin{center}\begin{tabular}{@{}lrrrr@{}}\toprule
Seed/r & $B_0$ & $U_0$ & Warm U & Cover\\\midrule
#1
\bottomrule\end{tabular}\end{center}}}
\begin{document}
'''
    content = header + f"\\setcounter{{page}}{{{first_page}}}\n" + "\n\\newpage\n".join(sections) + "\n\\end{document}\n"
    (ROOT / "source/Part2_Appendix.tex").write_text(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-page", type=int, required=True)
    args = parser.parse_args()
    generate(args.first_page)
