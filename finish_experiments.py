"""Reproduce the delivered protocol and make one evidence ZIP for review."""
import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from run_part3 import ROOT, license_probe


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--time-limit',type=float,default=10)
    args=parser.parse_args()
    probe=license_probe()
    if not probe['large_models_authorized']:
        print('The required large models are not authorized by this Gurobi license.')
        print('Configure your academic license outside this folder, following the handout.')
        print('Do not upload or share license files or credentials.')
        print(probe.get('message',''))
        return 2
    coverage=json.loads((ROOT/'results/coverage.json').read_text()) if (ROOT/'results/coverage.json').exists() else {}
    if not (coverage.get('new_mip_runs')==648 and coverage.get('lp_runs')==72 and coverage.get('scaling_measured')==20):
        subprocess.run([sys.executable,'run_part3.py','--families','S','L','--scaling',
                        '--resume','--resume-completed','--time-limit',str(args.time_limit)],cwd=ROOT,check=True)
    if coverage.get('supplemental_roots_completed')!=23:
        subprocess.run([sys.executable,'complete_roots.py'],cwd=ROOT,check=True)
    subprocess.run([sys.executable,'run_supplement.py'],cwd=ROOT,check=True)
    subprocess.run([sys.executable,'run_scaling120.py'],cwd=ROOT,check=True)
    subprocess.run([sys.executable,'run_long120_extension.py'],cwd=ROOT,check=True)
    subprocess.run([sys.executable,'run_final_L120.py'],cwd=ROOT,check=True)
    subprocess.run([sys.executable,'analysis_part3.py'],cwd=ROOT,check=True)
    with (ROOT/'results/test_results.txt').open('w') as log:
        tests=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],
                             cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    target=ROOT/'Part3_Results_Return.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for folder in ['results','root_diagnostics','supplement','supplement_scaling120','supplement_L120_extension','supplement_L120_final']:
            for path in sorted((ROOT/folder).rglob('*')):
                if path.is_file():archive.write(path,path.relative_to(ROOT))
        for name in ['environment.json','predictions.json']:
            archive.write(ROOT/name,name)
    coverage=json.loads((ROOT/'results/coverage.json').read_text())
    print(json.dumps(coverage,indent=2))
    print('Return this result file for the final analysis and report update:',target)
    if tests.returncode:
        print('Some checks failed; their unmodified output is included. Do not suppress them.')
    return tests.returncode


if __name__=='__main__':raise SystemExit(main())
