"""Validate the revised report and preservation of supplied experiment data."""
import csv
import hashlib
import json
from pathlib import Path
import re

import fitz

ROOT = Path(__file__).resolve().parent


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def native_record(name):
    p = Path(name)
    if p.parts[0] in {"root_diagnostics", "supplement", "supplement_scaling120",
                      "supplement_L120_extension", "supplement_L120_final"}:
        return True
    if p.parts[0] == "results":
        return len(p.parts) >= 3
    return (len(p.parts) >= 4 and p.parts[:2] in [("earlier_parts", "Part1"), ("earlier_parts", "Part2")]
            and p.parts[2] in {"results", "logs", "instances"})


def verify():
    main = fitz.open(ROOT / "Team7_Final_Main.pdf")
    full = fitz.open(ROOT / "Team7_Final_Report.pdf")
    assert len(main) == 12 and len(full) == 62, (len(main), len(full))
    assert all(main[i].get_text() == full[i].get_text() for i in range(12)), "Combined main/full differ"
    body = "\n".join(main[i].get_text() for i in range(12))
    assert body.count("AI disclosure.") == 1 and body.count("ChatGPT") == 1
    assert "AI disclosure." in main[11].get_text() and "ChatGPT" not in "\n".join(main[i].get_text() for i in range(11))
    assert "grammar checking" in body and "code improvements" in body
    assert "Appendix A" in full[12].get_text()
    second_source = (ROOT / "earlier_parts/Part2/source/report_template.tex").read_text()
    assert r"(z^*_{\rm IP}-z^*_{\rm LP})/z^*_{\rm IP}" in second_source
    assert "186,606.79" in body and "185,908.94" in body
    for path, optimum in [
        ("supplement/long120/results/L_s703_r8/base_original/implied_cuts.json", 186606.79),
        ("supplement/long120/results/L_s703_r8/modular_strong/heuristics.json", 185908.94),
    ]:
        r = json.loads((ROOT / path).read_text())
        assert r["optimal"] and abs(r["objective"] - optimum) < 1e-4 and abs(r["bound"] - optimum) < 1e-4
    assert (ROOT / "earlier_parts/Part1/cfl_data.py").is_file()
    assert 'ROOT.parent / "Part1"' in (ROOT / "earlier_parts/Part2/run_part2.py").read_text()
    archived = json.loads((ROOT / "reference/user_supplied_manifest.json").read_text())["sha256"]
    paths = {name: expected for name, expected in archived.items() if native_record(name)}
    failures = [name for name, expected in paths.items()
                if not (ROOT / name).is_file() or sha(ROOT / name) != expected]
    assert not failures, f"Native evidence changed or missing: {failures[:5]}"
    clipped = []
    for number, page in enumerate(full, 1):
        bounds = page.rect + (-0.5, -0.5, 0.5, 0.5)
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if span["text"].strip() and not bounds.contains(fitz.Rect(span["bbox"])):
                        clipped.append((number, span["text"][:50]))
    assert not clipped, f"Text falls outside a page: {clipped[:5]}"
    for name in ["Part3_Team7.log", "Part3_Team7_Main.log",
                 "earlier_parts/Part1/source/Part1_Team7.log",
                 "earlier_parts/Part2/source/Part2_Team7.log"]:
        lines = (ROOT / name).read_text(errors="replace")
        assert not re.search(r"Overfull \\[hv]box", lines), f"Overfull TeX box in {name}"
    with (ROOT / "results/gaps.csv").open(newline="") as handle:
        gaps = list(csv.DictReader(handle))
    assert len(gaps) == 36 and all(
        float(r["original_lp"]) <= float(r["strong_lp"]) + 1e-4
        and float(r["strong_lp"]) <= float(r["ip_lower"]) + 1e-4 for r in gaps)
    print(json.dumps({"main_pages": len(main), "full_pages": len(full),
                      "ai_disclosure_count": 1, "native_records_sha256_verified": len(paths),
                      "lp_gap_reference_checks": len(gaps), "text_clipping": len(clipped)}, indent=2))


if __name__ == "__main__":
    verify()
