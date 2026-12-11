"""Combine the revised 3+3-page reports with the six-page Part 3."""
import hashlib
import json
from pathlib import Path
import fitz

ROOT=Path(__file__).resolve().parent


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    sources=['earlier_parts/Part1_Team7.pdf','earlier_parts/Part2_Team7.pdf',
             'Part3_Team7_Main.pdf','Part3_Team7.pdf','earlier_parts/Part2_Appendix.pdf',
             'earlier_parts/Part2_TargetFree_Appendix.pdf']
    hashes={name:sha(ROOT/name) for name in sources}
    statepath=ROOT/'combined_report_sources.json'
    prior=json.loads(statepath.read_text()) if statepath.exists() else {}
    targets=['Team7_Final_Main.pdf','Team7_Final_Report.pdf']
    if (prior.get('source_sha256')==hashes and all((ROOT/n).exists() and
            sha(ROOT/n)==prior.get('target_sha256',{}).get(n) for n in targets)):
        return prior
    inputs=[fitz.open(ROOT/n) for n in sources]
    assert [len(d) for d in inputs[:3]]==[3,3,6], 'Combined main must be 3+3+6 pages'
    counts={}
    for target,last in zip(targets,[inputs[2],inputs[3]]):
        out=fitz.open()
        for d in [inputs[0],inputs[1],last]:out.insert_pdf(d)
        toc=[[1,'Part 1: revised report',1],[1,'Part 2: revised report',4],
             [1,'Part 3: revised report',7]]
        if len(out)>12:
            toc.append([1,'Part 3 evidence appendices',13])
            appendix_first_page = len(out) + 1
            out.insert_pdf(inputs[4])
            toc.append([1,'Appendix Q: Part 2 detailed tables',appendix_first_page])
            target_free_first_page=len(out)+1
            out.insert_pdf(inputs[5])
            toc.append([1,'Appendix R: Part 2 target-free confirmation',target_free_first_page])
        out.set_toc(toc)
        out.set_metadata({'title':'IEOR 262A Team 7: combined final report',
                          'subject':'Revised Parts 1/2 and Part 3 with supporting appendices'})
        out.save(ROOT/target,garbage=4,deflate=True);counts[target]=len(out);out.close()
    assert counts['Team7_Final_Main.pdf']==12
    state=dict(source_sha256=hashes,target_sha256={n:sha(ROOT/n) for n in targets},pages=counts)
    statepath.write_text(json.dumps(state,indent=2)+'\n')
    for d in inputs:d.close()
    return state


if __name__=='__main__':print(json.dumps(build(),indent=2))
