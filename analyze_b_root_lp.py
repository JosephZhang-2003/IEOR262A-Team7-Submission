"""Audit the separately measured baseline/heuristics roots for Part 3(b)."""
import json
from run_part3 import ROOT
from analyze_exact_root_lp import analyze as audit


def analyze(require_complete=True):
    return audit(require_complete,variants=('baseline','heuristics'),
                 destination=ROOT/'root_lp_baseline_heuristics/runs',
                 prefix='baseline_heuristic_root_lp',
                 preservation_manifest=ROOT/'root_lp_baseline_heuristics/original_native_sha256.json')


if __name__=='__main__':print(json.dumps(analyze()['coverage'],indent=2))
