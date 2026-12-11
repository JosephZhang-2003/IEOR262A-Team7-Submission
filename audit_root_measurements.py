"""Audit the recorded root proxy against the last printed 0/0 log objective.

Logs are snapshots, so a match does not certify the final post-cut LP value.
The CSV preserves the exact source, displayed token and comparison precision.
"""
import csv
import json
from pathlib import Path

from audit_solver_logs import display_tolerance, progress_rows

ROOT = Path(__file__).resolve().parent


def audit():
    with (ROOT / "results/completed_roots.csv").open(newline="") as handle:
        roots = list(csv.DictReader(handle))
    output = []
    for row in roots:
        if row["variant"] not in {"all_cuts", "implied_cuts"}:
            continue
        source = ROOT / row["source_file"]
        raw = json.loads(source.read_text())
        log = source.with_suffix(".log")
        text = log.read_text(errors="replace")
        lines = text.splitlines()
        printed = [x for x in progress_rows(text)
                   if x["nodes"] == 0 and x["unexplored"] == 0
                   and x["node_objective"] is not None]
        last = printed[-1] if printed else None
        token = None
        if last:
            parts = lines[last["line"] - 1].split()
            if parts[0] in {"H", "*"}:
                parts.pop(0)
            token = parts[2]
        proxy = raw.get("root_bound")
        matched = (abs(last["node_objective"] - proxy) <= display_tolerance(token)
                   if last is not None and proxy is not None else None)
        output.append({
            **{k: row[k] for k in ("family", "seed", "ratio", "track", "strong", "variant")},
            "source": row["source_file"], "log": str(log.relative_to(ROOT)),
            "log_line": last["line"] if last else None,
            "last_printed_root_objective": last["node_objective"] if last else None,
            "objective_token": token, "display_tolerance": display_tolerance(token) if token else None,
            "last_root_global_bound": proxy, "matches_displayed_precision": matched,
            "final_root_lp_captured": any("root_lp_objective" in s for s in raw.get("root_samples", [])),
        })
    assert len(output) == 144, len(output)
    dest = ROOT / "results/root_measurement_audit.csv"
    with dest.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    print(json.dumps({"records": len(output),
                      "matches": sum(r["matches_displayed_precision"] is True for r in output),
                      "differs": sum(r["matches_displayed_precision"] is False for r in output),
                      "final_root_lp_captured": sum(r["final_root_lp_captured"] for r in output)}, indent=2))


if __name__ == "__main__":
    audit()
