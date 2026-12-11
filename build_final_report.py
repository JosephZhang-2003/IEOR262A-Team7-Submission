"""Rebuild every final PDF from saved evidence and the included TeX sources.

This does not rerun optimization or overwrite raw solver evidence.  Part 3's
committed generated TeX is compiled directly. To regenerate its tables from
raw records, install the pinned requirements and run build_report.py first.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import fitz

ROOT = Path(__file__).resolve().parent


def run(args, cwd):
    print("+", " ".join(map(str, args)), "(in", cwd.relative_to(ROOT), ")", flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def main():
    if not shutil.which("tectonic"):
        raise SystemExit("Tectonic is required to compile the included TeX sources.")
    p1 = ROOT / "earlier_parts/Part1"
    p2 = ROOT / "earlier_parts/Part2"
    run([sys.executable, "build_part1_source.py"], p1)
    run(["tectonic", "--keep-logs", "--outdir", "source", "source/Part1_Team7.tex"], p1)
    shutil.copyfile(p1 / "source/Part1_Team7.pdf", ROOT / "earlier_parts/Part1_Team7.pdf")
    shutil.copyfile(p1 / "source/Part1_Team7.pdf", p1 / "Part1_Team7.pdf")
    run([sys.executable, "make_report.py"], p2)
    run(["tectonic", "--keep-logs", "--outdir", "source", "source/Part2_Team7.tex"], p2)
    shutil.copyfile(p2 / "source/Part2_Team7.pdf", ROOT / "earlier_parts/Part2_Team7.pdf")
    for name in ("Part3_Team7.tex", "Part3_Team7_Main.tex"):
        run(["tectonic", "--keep-logs", "--outdir", ".", name], ROOT)
    with fitz.open(ROOT / "Part3_Team7.pdf") as part3:
        appendix_start = 7 + len(part3)
    run([sys.executable, "make_part2_appendix.py", "--first-page", str(appendix_start)], p2)
    run(["tectonic", "--keep-logs", "--outdir", "source", "source/Part2_Appendix.tex"], p2)
    shutil.copyfile(p2 / "source/Part2_Appendix.pdf", ROOT / "earlier_parts/Part2_Appendix.pdf")
    with fitz.open(p2/'source/Part2_Appendix.pdf') as appendix_q:
        target_free_start=appendix_start+len(appendix_q)
    run([sys.executable,'make_target_free_appendix.py','--first-page',str(target_free_start)],p2)
    run(['tectonic','--keep-logs','--outdir','source','source/Part2_TargetFree_Appendix.tex'],p2)
    shutil.copyfile(p2/'source/Part2_TargetFree_Appendix.pdf',ROOT/'earlier_parts/Part2_TargetFree_Appendix.pdf')
    run([sys.executable, "build_combined_reports.py"], ROOT)
    print("Rebuilt Team7_Final_Main.pdf and Team7_Final_Report.pdf.")


if __name__ == "__main__":
    main()
