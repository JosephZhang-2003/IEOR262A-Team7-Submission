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
    part3 = fitz.open(ROOT / "Part3_Team7.pdf")
    appendix = fitz.open(ROOT / "earlier_parts/Part2_Appendix.pdf")
    target_free_appendix=fitz.open(ROOT/'earlier_parts/Part2_TargetFree_Appendix.pdf')
    assert len(main) == 12 and len(appendix) == 4
    assert len(target_free_appendix)>=1
    assert len(full) == 6 + len(part3) + len(appendix)+len(target_free_appendix), (len(main), len(full))
    assert all(main[i].get_text() == full[i].get_text() for i in range(12)), "Combined main/full differ"
    body = "\n".join(main[i].get_text() for i in range(12))
    assert body.count("AI disclosure.") == 1 and body.count("ChatGPT") == 1
    assert "AI disclosure." in main[11].get_text() and "ChatGPT" not in "\n".join(main[i].get_text() for i in range(11))
    normalized_body = " ".join(body.split())
    assert "grammar checking" in normalized_body and "code improvements" in normalized_body
    assert "OpenAI ChatGPT (Codex, GPT-6)" in normalized_body
    assert "finer version not recorded" not in normalized_body
    assert body.count("Sources and tools.") == 1 and "Sources and tools." in main[11].get_text()
    assert all(token in main[11].get_text() for token in ["[H]", "[N, N2]", "[B]", "[G1–G4]"])
    assert "[N]" in main[1].get_text() and "[N2]" in main[3].get_text() and "[B]" in main[3].get_text()
    assert sum(page.get_text().count("ChatGPT") for page in full) == 1
    assert len({link.get("uri") for link in main[11].get_links() if link.get("uri")}) >= 5
    assert "Cold" in main[4].get_text() and "exact LP target" in normalized_body
    normalized_full=' '.join(' '.join(page.get_text().split()) for page in full)
    assert "global-bound proxies" in normalized_full and "MIPNODE_REL" in normalized_body
    assert "All 144 roots complete" in normalized_body
    b_text=' '.join(main[7].get_text().split())
    e_text=' '.join(main[9].get_text().split())
    assert 'root LP gap' in b_text and 'proxy gap' not in b_text
    assert '144 root LPs' in b_text and 'certified' in b_text
    assert 'Prediction and protocol.' in e_text and 'Aggressive cuts should strengthen root bounds' in e_text
    assert 'Appendix K' in e_text
    assert all("Appendix Q." in page.get_text() for page in appendix)
    q_start=6+len(part3)
    assert all(full[q_start+i].get_text() == appendix[i].get_text() for i in range(4))
    assert all(full[q_start+4+i].get_text()==target_free_appendix[i].get_text() for i in range(len(target_free_appendix)))
    assert 'Appendix R' in main[5].get_text()
    assert 'Two differing root-LP pairs' in normalized_full
    assert 'cause remains unresolved' in normalized_full
    assert (ROOT/'figures/scaling_nodes_only.pdf').is_file()
    interpretation=json.loads((ROOT/'results/interpretation_coverage.json').read_text())
    assert interpretation['checks']==interpretation['checks_passed'] and interpretation['target_free_runs']==8
    with (ROOT / "results/root_measurement_audit.csv").open(newline="") as handle:
        root_audit = list(csv.DictReader(handle))
    assert len(root_audit) == 144
    assert sum(r["matches_displayed_precision"] == "True" for r in root_audit) == 126
    assert sum(r["matches_displayed_precision"] == "False" for r in root_audit) == 18
    assert all(r["final_root_lp_captured"] == "False" for r in root_audit)
    exact=json.loads((ROOT/'results/exact_root_lp_coverage.json').read_text())
    assert exact['measured']==exact['completed']==144 and exact['checks']==exact['checks_passed']
    assert (ROOT/'root_lp_measurements/runs/status.json').is_file()
    b_exact=json.loads((ROOT/'results/baseline_heuristic_root_lp_coverage.json').read_text())
    assert b_exact['measured']==b_exact['completed']==144 and b_exact['checks']==b_exact['checks_passed']
    assert json.loads((ROOT/'root_lp_baseline_heuristics/runs/status.json').read_text())['stage']=='complete'
    for i, page in enumerate(full, 1):
        assert abs(page.rect.width - 612) < 0.1 and abs(page.rect.height - 792) < 0.1
        footer = [w[4] for w in page.get_text("words")
                  if w[1] > page.rect.height - 45 and 0.4 * page.rect.width < w[0] < 0.6 * page.rect.width]
        assert footer == [str(i)], (i, footer)
    for i in [0, 3, 6]:
        page = main[i]
        assert "Capacitated Facility Location" in page.get_text()
        spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"]]
        assert any(s["font"] == "LMRoman10-Regular" and abs(s["size"] - 10.91) < 0.1 for s in spans)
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
                 "earlier_parts/Part2/source/Part2_Team7.log",
                 "earlier_parts/Part2/source/Part2_Appendix.log",
                 "earlier_parts/Part2/source/Part2_TargetFree_Appendix.log"]:
        lines = (ROOT / name).read_text(errors="replace")
        assert not re.search(r"Overfull \\[hv]box", lines), f"Overfull TeX box in {name}"
    with (ROOT / "results/gaps.csv").open(newline="") as handle:
        gaps = list(csv.DictReader(handle))
    assert len(gaps) == 36 and all(
        float(r["original_lp"]) <= float(r["strong_lp"]) + 1e-4
        and float(r["strong_lp"]) <= float(r["ip_lower"]) + 1e-4 for r in gaps)
    print(json.dumps({"main_pages": len(main), "full_pages": len(full),
                      "ai_disclosure_count": 1, "native_records_sha256_verified": len(paths),
                      "sources_sections": 1, "continuous_page_numbers": len(full),
                      "part2_detailed_appendix_pages": len(appendix),
                      "target_free_appendix_pages":len(target_free_appendix),
                      "interpretation_checks":interpretation['checks_passed'],
                      "root_proxy_log_audit_cases": len(root_audit),
                      "new_exact_root_lp_values":exact['measured'],
                      "new_exact_root_lp_checks":exact['checks_passed'],
                      "baseline_heuristic_root_lp_values":b_exact['measured'],
                      "baseline_heuristic_root_lp_checks":b_exact['checks_passed'],
                      "lp_gap_reference_checks": len(gaps), "text_clipping": len(clipped)}, indent=2))


if __name__ == "__main__":
    verify()
