"""Read-only inventory for a previously built RC.4 candidate. Never approves release."""
import argparse, json, hashlib
from pathlib import Path
from .acceptance_gate import candidate_digest

def inspect(candidate):
    digest = candidate_digest(candidate)
    files = [p for p in sorted(candidate.rglob('*')) if p.is_file()]
    native = [p.relative_to(candidate).as_posix() for p in files if p.suffix.lower() in {'.dll','.pyd','.exe','.so'}]
    suspicious = [p.relative_to(candidate).as_posix() for p in files if p.suffix.lower() in {'.db','.sqlite','.sqlite3','.bak','.log','.csv','.key','.pem','.pfx'} or '.db-' in p.name.lower() or p.name.lower()=='favorites.json']
    return {'manifest_sha256':digest,'native_files':native,'possible_private_or_review_files':suspicious,'qt_review_candidates':[n for n in native if any(x in n.lower() for x in ('qt6','pyside','shiboken','webengine','qtpdf'))], 'notice_files':[p.relative_to(candidate).as_posix() for p in files if 'third_party_notices' in p.parts], 'manual_review_required':True}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('candidate',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    candidate=a.candidate.resolve(); output=a.output.resolve()
    if output.is_relative_to(candidate):p.error('Output must be outside candidate')
    report=inspect(candidate)
    with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2,ensure_ascii=False)
    print('Inventory created. No release approval.')
if __name__=='__main__':main()
