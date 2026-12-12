"""Record actual local revision work and export its Git history as a bundle."""
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parent


def git(*args,check=True):
    return subprocess.run(['git','-C',str(ROOT),*args],check=check,capture_output=True,text=True)


def main():
    if not (ROOT/'.git').exists():
        raise SystemExit('Restore or inspect the supplied bundle first; no earlier team history will be invented.')
    # These post-package integrity files would create circular bundle hashes.
    for name in ['results/distribution_manifest.json','results/final_validation.json']:
        if git('ls-files','--error-unmatch',name,check=False).returncode==0:git('rm','--cached','--',name)
    selected=[]
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file():continue
        r=p.relative_to(ROOT)
        if any(x in {'.git','__pycache__'} for x in r.parts):continue
        if r.parts[0]=='reproducibility':continue
        if p.suffix in {'.lic','.pyc','.tmp','.bundle','.zip'}:continue
        if (p.suffix in {'.py','.md','.tex','.bat'} or p.name in {'requirements.txt','.gitignore'} or
            (p.suffix in {'.pdf','.png'} and (len(r.parts)==1 or r.parts[0] in {'figures','earlier_parts'})) or
            (r.parent==Path('results') and p.suffix in {'.csv','.txt'}) or
            r in [Path('combined_report_sources.json'),Path('results/coverage.json'),Path('results/report_qa.json'),Path('reference/vendor_sha256.json'),
                  Path('reference/input_manifest.json'),Path('earlier_parts/provenance.json'),
                  Path('supplement_scaling120/plan.json'),Path('supplement_scaling120/environment.json'),
                  Path('supplement_scaling120/status.json'),Path('supplement_scaling120/outcomes.json'),
                  Path('supplement_L120_extension/plan.json'),Path('supplement_L120_extension/environment.json'),
                  Path('supplement_L120_extension/status.json'),Path('supplement_L120_extension/outcomes.json'),
                  Path('supplement_L120_extension/initial_six_case_plan.json'),
                  Path('supplement_L120_extension/scope_amendment.json'),
                  Path('supplement_L120_extension/resume_plan.json'),
                  Path('supplement_L120_extension/resume_environment.json'),
                  Path('supplement_L120_final/plan.json'),Path('supplement_L120_final/environment.json'),
                  Path('supplement_L120_final/status.json'),Path('supplement_L120_final/outcomes.json'),
                  Path('results/exact_root_lp_coverage.json'),
                  Path('root_lp_measurements/original_native_sha256.json'),
                  Path('results/baseline_heuristic_root_lp_coverage.json'),
                  Path('results/b_revision_validation_history.json'),
                  Path('results/interpretation_coverage.json'),
                  Path('results/copyedit_validation.json'),
                  Path('supplement_interpretation/original_native_sha256.json'),
                  Path('supplement_interpretation/history_scan.json'),
                  Path('supplement_interpretation/target_free/plan.json'),
                  Path('supplement_interpretation/target_free/environment.json'),
                  Path('supplement_interpretation/target_free/status.json'),
                  Path('root_lp_baseline_heuristics/original_native_sha256.json')]):
            if git('check-ignore',str(r),check=False).returncode!=0:selected.append(str(r))
    # Stage removals as well as modifications to the current tracked snapshot.
    git('add','-u')
    git('add','--',*selected)
    if git('diff','--cached','--quiet',check=False).returncode:
        git('-c','user.name=OpenAI Codex','-c','user.email=codex@local.invalid','commit','-m',
            'Remove internal review files and streamline the AI disclosure')
    dest=ROOT/'reproducibility';dest.mkdir(exist_ok=True)
    git('bundle','create',str(dest/'revision_history.bundle'),'--all')
    git('bundle','verify',str(dest/'revision_history.bundle'))
    log=git('log','--format=%H %aI %an%n%s').stdout
    (dest/'REVISION_HISTORY.txt').write_text(log)
    print('Exported genuine local history; no backdating or prior member commits created.')
    print(git('rev-parse','HEAD').stdout.strip())


if __name__=='__main__':main()
