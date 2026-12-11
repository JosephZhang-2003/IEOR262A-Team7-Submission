"""Check the rebuilt PDFs and write current, reproducible report QA metadata."""
import json
from pathlib import Path
import re

import fitz

ROOT=Path(__file__).resolve().parent


def verify():
    coverage=json.loads((ROOT/'results/coverage.json').read_text())
    root_lp=json.loads((ROOT/'results/exact_root_lp_coverage.json').read_text())
    b_root_lp=json.loads((ROOT/'results/baseline_heuristic_root_lp_coverage.json').read_text())
    interpretation=json.loads((ROOT/'results/interpretation_coverage.json').read_text())
    main=fitz.open(ROOT/'Part3_Team7_Main.pdf')
    full=fitz.open(ROOT/'Part3_Team7.pdf')
    warnings=[]
    for name in ['Part3_Team7.log','Part3_Team7_Main.log']:
        warnings.extend(re.findall(r'(?:Overfull|Underfull) \\[hv]box[^\n]*',
            (ROOT/name).read_text(errors='replace')))
    outside=[]
    for i,page in enumerate(full):
        bounds=page.rect+(-.5,-.5,.5,.5)
        for block in page.get_text('dict')['blocks']:
            for line in block.get('lines',[]):
                for span in line['spans']:
                    if span['text'].strip() and not bounds.contains(fitz.Rect(span['bbox'])):
                        outside.append(dict(page=i+1,text=span['text'][:100],bbox=list(span['bbox'])))
    same=len(main)<=len(full) and all(main[i].get_text()==full[i].get_text() for i in range(len(main)))
    template=(ROOT/'source/report_template.tex').read_text()
    result=dict(main_pages=len(main),full_pages=len(full),main_matches_full=same,
        body_documentclass_11pt=r'\documentclass[11pt,letterpaper]{article}' in template,
        main_page_limit=6,tex_box_warnings=warnings,out_of_page_text_spans=outside,
        saved_primal_solutions_audited=coverage['audited_vectors'],
        consistency_checks=coverage['checks'],consistency_checks_passed=coverage['checks_passed'],
        long120_trials=coverage['long120_runs'],long120_final_trials=coverage['long120_final_runs'],
        fresh_root_lp_values=root_lp['measured'],fresh_root_lp_checks=root_lp['checks_passed'],
        supplied_native_files_preserved=root_lp['native_files_preserved'],
        baseline_heuristic_root_lp_values=b_root_lp['measured'],
        baseline_heuristic_root_lp_checks=b_root_lp['checks_passed'],
        interpretation_checks=interpretation['checks_passed'],
        target_free_runs=interpretation['target_free_runs'],known_target_controls=interpretation['known_target_controls'])
    result['all_passed']=(len(main)==6 and len(full)>6 and same and not warnings and not outside
        and result['body_documentclass_11pt'] and coverage['checks']==coverage['checks_passed']
        and coverage['long120_runs']==324 and coverage['long120_final_runs']==108
        and root_lp['completed']==root_lp['measured']==144 and root_lp['checks']==root_lp['checks_passed']
        and b_root_lp['completed']==b_root_lp['measured']==144 and b_root_lp['checks']==b_root_lp['checks_passed']
        and interpretation['checks']==interpretation['checks_passed'] and interpretation['target_free_runs']==8
        and interpretation['known_target_controls']==8)
    (ROOT/'results/report_qa.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    if not result['all_passed']:raise SystemExit('Report QA failed; inspect the retained metadata.')
    return result


if __name__=='__main__':verify()
