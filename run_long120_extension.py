"""Add three assigned L cases with 108 separate 120-second runs."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import subprocess
import sys

import run_supplement
from run_part3 import ROOT, BASE, VARIANTS, data_hash, family, license_probe, save

DEST = ROOT / 'supplement_L120_extension'
RETAINED_CASES = list(run_supplement.CASES)
ALL_CASES = list(itertools.product([701, 702, 703], [2, 4, 8]))
CASES = [(701, 4), (702, 8), (703, 2)]
DEFERRED_CASES = [x for x in ALL_CASES if x not in RETAINED_CASES + CASES]
TRACKS = ['base', 'modular']


def paths():
    return [(DEST/'long120/results'/f'L_s{s}_r{r}'/
             f"{t}_{'strong' if h else 'original'}"/f'{v}.json', s, r, t, h, v)
            for (s, r), t, h, v in itertools.product(CASES, TRACKS, [False, True], VARIANTS)]


def retained(cell):
    p, seed, ratio, track, strong, variant = cell
    if not p.exists():
        return False
    r = json.loads(p.read_text())
    return (r.get('experiment') == 'long120' and r.get('status') in ['optimal', 'time_limit']
            and r.get('variant') == variant and r.get('track') == track and r.get('strong') == strong
            and r.get('data_sha256') == data_hash(family('L', ratio, seed))
            and r['settings']['TimeLimit'] == 120
            and all(r['settings'][k] == v for k, v in (BASE | VARIANTS[variant]).items()))


def plan():
    DEST.mkdir(exist_ok=True)
    p = DEST/'plan.json'
    if not p.exists():
        evidence = {}
        for folder in ['results', 'root_diagnostics', 'supplement', 'supplement_scaling120']:
            for f in sorted((ROOT/folder).rglob('*')):
                if (f.is_file() and f.suffix in {'.json', '.log', '.lp'}
                        and (folder != 'results' or len(f.relative_to(ROOT/folder).parts) > 1)):
                    evidence[str(f.relative_to(ROOT))] = hashlib.sha256(f.read_bytes()).hexdigest()
        evidence['predictions.json'] = hashlib.sha256((ROOT/'predictions.json').read_bytes()).hexdigest()
        save(p, dict(recorded_utc=datetime.now(timezone.utc).isoformat(), family='L',
            cases=[dict(seed=s, ratio=r) for s, r in CASES],
            retained_cases=[dict(seed=s, ratio=r) for s, r in RETAINED_CASES],
            tracks=TRACKS, strengths=[False, True], variants=VARIANTS, settings=BASE,
            time_limit=120, expected_new_mips=108, expected_retained_mips=108,
            expected_complete_mips=216, max_solver_processes=2, solver_threads=1,
            deferred_cases=[dict(seed=s,ratio=r) for s,r in DEFERRED_CASES],
            reason='User requested three additional assigned L cases after inspecting revision 4. The saved original execution records include the initial six-case plan and the subsequent scope amendment; independent replications fix the delivered three-case extension here.',
            prediction='Extending the uniform budget should improve discovery and proof counts on matched instances; strategy rankings and proof completion are not guaranteed. Original predictions remain unchanged.',
            start_accounting='A fresh independent start per new case/track is shared across the two formulations. Standalone costs charge its full construction; explicitly amortized fields charge one half.',
            existing_evidence_sha256=evidence))
    old = json.loads(p.read_text())
    assert old['cases'] == [dict(seed=s, ratio=r) for s, r in CASES]
    assert old['time_limit'] == 120 and old['expected_new_mips'] == 108
    if not (DEST/'environment.json').exists():
        save(DEST/'environment.json', run_supplement.hardware())


def worker(seed, ratio, track):
    assert track in TRACKS
    if (seed, ratio) not in CASES:
        print('Skipped deferred case after user scope amendment:',seed,ratio,track,flush=True)
        return 0
    # Reuse the identical solver/start/timing implementation without touching
    # the original supplement directory or its 108 completed native records.
    run_supplement.DEST = DEST
    return run_supplement.worker('L', seed, ratio, track)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--worker', action='store_true')
    p.add_argument('--seed', type=int, choices=[701, 702, 703])
    p.add_argument('--ratio', type=int, choices=[2, 4, 8])
    p.add_argument('--track', choices=TRACKS)
    args = p.parse_args()
    if args.worker:
        return worker(args.seed, args.ratio, args.track)
    plan()
    cells = paths()
    if all(retained(c) for c in cells):
        status_path=DEST/'status.json'
        status=json.loads(status_path.read_text()) if status_path.exists() else {}
        if status.get('stage')!='complete' or status.get('completed_mips')!=108:
            if status_path.exists():save(DEST/'controller_status_before_scope_finalization.json',status)
            if (DEST/'outcomes.json').exists():
                shutil.copyfile(DEST/'outcomes.json',DEST/'controller_outcomes_before_scope_finalization.json')
                old_outcomes=json.loads((DEST/'outcomes.json').read_text())
                included=[r for r in old_outcomes if (r['seed'],r['ratio']) in CASES]
                assert len(included)==6 and all(r['exit_code']==0 for r in included)
                save(DEST/'outcomes.json',included)
            save(status_path,dict(stage='complete',expected_mips=108,completed_mips=108,
                 scope='Three additional L cases; original six-case plan/amendment retained.'))
        print('All 108 matching extension records retained; no solver session.', flush=True)
        return 0
    probe = license_probe()
    save(DEST/'authorization.json', dict(large_models_authorized=probe['large_models_authorized'],
                                       error_code=probe.get('error_code')))
    if not probe['large_models_authorized']:
        save(DEST/'status.json', dict(stage='blocked_license', executed=False))
        return 2
    save(DEST/'status.json', dict(stage='running', expected_mips=108))
    logs = DEST/'controller_logs'
    logs.mkdir(exist_ok=True)

    def run(job):
        (seed, ratio), track = job
        selected = [c for c in cells if c[1:4] == (seed, ratio, track)]
        if all(retained(c) for c in selected):
            return dict(seed=seed, ratio=ratio, track=track, exit_code=0, retained=True)
        log = logs/f'L_s{seed}_r{ratio}_{track}.log'
        if log.exists():
            archive = logs/'previous_runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
            archive.mkdir(parents=True, exist_ok=True)
            shutil.move(str(log), str(archive/log.name))
        cmd = [sys.executable, str(Path(__file__).resolve()), '--worker',
               '--seed', str(seed), '--ratio', str(ratio), '--track', track]
        with log.open('w') as f:
            rc = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
        print('finished', seed, ratio, track, rc, flush=True)
        return dict(seed=seed, ratio=ratio, track=track, exit_code=rc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, itertools.product(CASES, TRACKS)))
    save(DEST/'outcomes.json', outcomes)
    complete = all(r['exit_code'] == 0 for r in outcomes) and all(retained(c) for c in cells)
    save(DEST/'status.json', dict(stage='complete' if complete else 'failed',
                               expected_mips=108, completed_mips=sum(retained(c) for c in cells)))
    return 0 if complete else 1


if __name__ == '__main__':
    raise SystemExit(main())
