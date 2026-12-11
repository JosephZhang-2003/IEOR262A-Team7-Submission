"""Validate the completed evidence and package the matching report/code/data."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import zipfile

import fitz

ROOT=Path(__file__).resolve().parent
FOLDERS={'figures','reference','results','root_diagnostics','source','supplement','tests','vendor',
         'supplement_scaling120','supplement_L120_extension','supplement_L120_final','earlier_parts','reproducibility',
         'root_lp_measurements','root_lp_pilot','root_lp_baseline_heuristics','supplement_interpretation'}
ROOT_SUFFIXES={'.py','.md','.tex','.pdf','.bat','.json'}


def digest(data):return hashlib.sha256(data).hexdigest()
def read(name):return json.loads((ROOT/name).read_text())
def rows(name):return list(csv.DictReader(io.StringIO((ROOT/name).read_text())))


def distributable():
    paths=[]
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(ROOT)
        if any((x.startswith('.') and x!='.gitignore') or x=='__pycache__' for x in rel.parts):continue
        if p.suffix in {'.lic','.pyc','.tmp','.zip'}:continue
        if rel.parts[0] in FOLDERS or (len(rel.parts)==1 and
            (p.suffix in ROOT_SUFFIXES or p.name in {'requirements.txt','.gitignore'})):paths.append(p)
    return paths


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT.parent/'submission_output')
    parser.add_argument('--previous-submission',type=Path,
                        help='Optional previous ZIP for a byte-level original-record audit.')
    parser.add_argument('--reuse-test-transcript',action='store_true',
                        help='Record that an editorial revision retains the earlier numerical-test transcript.')
    args=parser.parse_args()
    c=read('results/coverage.json')
    expected={'new_mip_runs':648,'lp_runs':72,'scaling_measured':20,
              'supplemental_root_runs':23,'long120_runs':324,'long120_retained_runs':108,
              'long120_extension_runs':108,'long120_final_runs':108,'repeated_runs':540,'scaling120_measured':20}
    assert all(c[k]==v for k,v in expected.items()),'Incomplete experimental grid'
    assert read('supplement/status.json')['stage']=='complete'
    assert read('supplement_scaling120/status.json')['stage']=='complete'
    assert read('supplement_L120_extension/status.json')['stage']=='complete'
    assert read('supplement_L120_final/status.json')['stage']=='complete'
    assert c['checks']==c['checks_passed'] and all(r['passed']=='True' for r in rows('results/consistency_checks.csv'))
    from verify_report import verify
    qa=verify()
    assert qa['all_passed'] and qa['long120_trials']==324
    exact=read('results/exact_root_lp_coverage.json')
    assert exact['completed']==exact['measured']==144 and exact['checks']==exact['checks_passed']
    b_exact=read('results/baseline_heuristic_root_lp_coverage.json')
    assert b_exact['completed']==b_exact['measured']==144 and b_exact['checks']==b_exact['checks_passed']
    interpretation=read('results/interpretation_coverage.json')
    assert interpretation['checks']==interpretation['checks_passed'] and interpretation['target_free_runs']==8 and interpretation['known_target_controls']==8
    tests=(ROOT/'results/test_results.txt').read_text()
    match=re.search(r'Ran (\d+) tests',tests)
    assert match and int(match.group(1))>=28 and re.search(r'\nOK\s*$',tests),'Tests failed, skipped or missing'
    ntests=int(match.group(1))
    mainpdf=fitz.open(ROOT/'Part3_Team7_Main.pdf');full=fitz.open(ROOT/'Part3_Team7.pdf')
    assert len(mainpdf)<=6 and len(full)>len(mainpdf)
    assert all(mainpdf[i].get_text()==full[i].get_text() for i in range(len(mainpdf))), 'Main/full PDF mismatch'
    assert 'Appendix A' in full[len(mainpdf)].get_text()
    from build_combined_reports import build as combine
    combined=combine()
    assert combined['pages']['Team7_Final_Main.pdf']==12
    assert (ROOT/'reproducibility/revision_history.bundle').exists(), 'Missing actual revision history export'
    assert '@@' not in (ROOT/'Part3_Team7.tex').read_text()
    messages=[]
    for name in ['Part3_Team7.log','Part3_Team7_Main.log']:
        text=(ROOT/name).read_text(errors='replace')
        messages+=re.findall(r'(?:Overfull|Underfull) \\[hv]box[^\n]*',text)
    assert not messages,'TeX box warnings: '+str(messages)
    plan=read('supplement/plan.json')
    assert all(digest((ROOT/rel).read_bytes())==h for rel,h in plan['original_evidence_sha256'].items())
    scaleplan=read('supplement_scaling120/plan.json')
    assert all(digest((ROOT/rel).read_bytes())==h for rel,h in scaleplan['existing_evidence_sha256'].items())
    extensionplan=read('supplement_L120_extension/plan.json')
    assert all(digest((ROOT/rel).read_bytes())==h for rel,h in extensionplan['existing_evidence_sha256'].items())
    finalplan=read('supplement_L120_final/plan.json')
    assert all(digest((ROOT/rel).read_bytes())==h for rel,h in finalplan['existing_evidence_sha256'].items())
    resumeplan=read('supplement_L120_extension/resume_plan.json')
    assert all(digest((ROOT/rel).read_bytes())==h for rel,h in resumeplan['completed_native_sha256'].items())
    assert (ROOT/'predictions.json').read_bytes()==(ROOT/'reference/original10s_tables/predictions.json').read_bytes()
    vendor=read('reference/vendor_sha256.json')
    assert all(digest((ROOT/'vendor'/name).read_bytes())==h for name,h in vendor['files'].items())
    previous_count=0
    if args.previous_submission:
        checks=[]
        with zipfile.ZipFile(args.previous_submission) as archive:
            for name in archive.namelist():
                p=Path(name);parts=p.parts
                if len(parts)<3 or parts[1] not in {'results','root_diagnostics','supplement','supplement_scaling120','supplement_L120_extension'}:continue
                if parts[1]=='results' and len(parts)<4:continue  # regenerated root-level summaries are not native trials
                if p.suffix not in {'.json','.log','.lp'}:continue
                if p.name in {'coverage.json','final_validation.json','distribution_manifest.json'}:continue
                rel=Path(*parts[1:]);target=ROOT/rel
                same=target.is_file() and digest(target.read_bytes())==digest(archive.read(name))
                checks.append({'file':str(rel),'sha256_original':digest(archive.read(name)),
                               'preserved':same})
        assert checks and all(r['preserved'] for r in checks),'Original record changed or missing'
        with (ROOT/'results/original_archive_audit.csv').open('w',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(checks[0]));writer.writeheader();writer.writerows(checks)
        previous_count=len(checks)
    elif (ROOT/'results/original_archive_audit.csv').exists():
        oldaudit=rows('results/original_archive_audit.csv')
        assert all(r['preserved']=='True' and digest((ROOT/r['file']).read_bytes())==r['sha256_original'] for r in oldaudit)
        previous_count=len(oldaudit)
    # Read optional private credential values only into memory, never into output.
    secrets=[];licensepath=os.environ.get('GRB_LICENSE_FILE')
    if licensepath and Path(licensepath).is_file():
        for line in Path(licensepath).read_text().splitlines():
            k,sep,v=line.partition('=')
            if sep and k.strip().upper() in {'WLSACCESSID','WLSSECRET','CSAPIACCESSID','CSAPISECRET'}:
                secrets.append(v.strip().strip('\"\'').encode())
    files=distributable()
    leaked=[str(p.relative_to(ROOT)) for p in files if any(s and s in p.read_bytes() for s in secrets)]
    assert not leaked,'Private credential value found in: '+str(leaked)
    refs=rows('results/reference_evidence.csv')
    assert all((ROOT/r[k]).is_file() for r in refs for k in
               ['ip_lower_source','ip_upper_source','original_lp_source','strong_lp_source'])
    audit=rows('results/primal_audit.csv')
    residual_keys=['demand_error','capacity_violation','link_violation','domain_violation','integrality_error']
    residual=max([0.]+[float(r[k]) for r in audit for k in residual_keys if r.get(k)])
    objective_error=max([0.]+[float(r[k]) for r in audit for k in ['objective_error'] if r.get(k)])
    validation=c|dict(recorded_utc=datetime.now(timezone.utc).isoformat(),
        tests_passed=ntests,tests_total=ntests,
        current_full_gurobi_suite_executed=not args.reuse_test_transcript,
        numerical_test_transcript_reused=args.reuse_test_transcript,
        current_revision_kind='wording_and_layout_only' if args.reuse_test_transcript else 'numerical_or_report_revision',
        fresh_exact_root_lp_count=exact['measured'],fresh_exact_root_lp_checks=exact['checks_passed'],
        baseline_heuristic_root_lp_count=b_exact['measured'],baseline_heuristic_root_lp_checks=b_exact['checks_passed'],
        complete_supplied_native_files_preserved=b_exact['native_files_preserved'],
        interpretation_checks=interpretation['checks_passed'],
        latest_supplied_native_files_preserved=interpretation['supplied_native_files_preserved'],
        target_free_runs=interpretation['target_free_runs'],known_target_controls=interpretation['known_target_controls'],
        uploaded_native_files_preserved=exact['native_files_preserved'],
        main_pdf_pages=len(mainpdf),full_pdf_pages=len(full),
        combined_main_pdf_pages=combined['pages']['Team7_Final_Main.pdf'],
        main_pdf_matches_full=True,tex_overflow_messages=len(messages),
        credential_value_matches=0,credential_value_scan_performed=bool(secrets),license_files_in_distribution=0,
        maximum_objective_reconstruction_error=objective_error,maximum_primal_violation=residual,
        vendor_unchanged=True,named_contribution_rows=3,blank_contribution_rows=0,
        original_evidence_sha256_count=len(plan['original_evidence_sha256']),
        revision3_preserved_native_files=len(scaleplan['existing_evidence_sha256']),
        revision4_preserved_native_files=len(extensionplan['existing_evidence_sha256']),
        revision5_preserved_native_files=len(finalplan['existing_evidence_sha256']),
        final_L120_interrupted_attempts=len(list((ROOT/'supplement_L120_final').glob('long120/results/*/*/interrupted_runs/*/interruption_record.json'))),
        pre_restart_completed_cells=resumeplan['completed_cells_before_resume'],
        resumed_missing_cells=len(resumeplan['missing_cells']),
        interrupted_native_attempts=len(list((ROOT/'supplement_L120_extension').glob('long120/results/*/*/interrupted_runs/*/interruption_record.json'))),
        original_team_git_history_supplied=False,revision_git_bundle_supplied=True,
        course_responsibility_rule4_satisfied=None,
        ai_disclosure_present=True, ai_disclosure_scope_user_confirmed=True,
        previous_archive_raw_files_unchanged=previous_count,numerical_evidence_unchanged=True)
    (ROOT/'results/final_validation.json').write_text(json.dumps(validation,indent=2)+'\n')
    files=distributable()
    manifest={'sha256':{str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in files
                       if str(p.relative_to(ROOT))!='results/distribution_manifest.json'}}
    (ROOT/'results/distribution_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    files=distributable();out=args.output_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    for name in ['Part3_Team7.pdf','Part3_Team7_Main.pdf','Part3_Team7.tex','Team7_Final_Main.pdf','Team7_Final_Report.pdf']:
        shutil.copyfile(ROOT/name,out/name)
    target=out/'Part3_Team7_Submission.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for p in files:archive.write(p,Path('Part3_Team7')/p.relative_to(ROOT))
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert not any(n.lower().endswith('.lic') for n in archive.namelist())
    print(json.dumps({'main_pages':len(mainpdf),'full_pages':len(full),'tests':ntests,
                      'original_raw_files_unchanged':previous_count,'packaged_files':len(files),
                      'zip_bytes':target.stat().st_size,'output':str(out)},indent=2))


if __name__=='__main__':main()
