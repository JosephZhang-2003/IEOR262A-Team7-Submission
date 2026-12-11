"""Regenerate Part 1's TeX from immutable evidence and the edited template."""
import json
from pathlib import Path

from report_evidence import collect_evidence, render_source, validate_summary

ROOT = Path(__file__).resolve().parent


def main():
    data = json.loads((ROOT / "results/part1_results.json").read_text())
    info = json.loads((ROOT / "report_info.json").read_text())
    validate_summary(data)
    evidence = collect_evidence(data, ROOT)
    template = (ROOT / "source/part1_report_template.tex").read_text()
    output = ROOT / "source/Part1_Team7.tex"
    output.write_text(render_source(data, evidence, info, template))
    print(f"Wrote {output}; saved experiment records were not modified.")


if __name__ == "__main__":
    main()
