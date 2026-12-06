"""Offline evidence checklist. Never publishes or accesses an index DB."""
import argparse, hashlib, json, re, sys
from pathlib import Path
from .release_tools import verify_manifest

IDS = tuple(f'W{i:02}' for i in range(1,13)) + ('DEPENDENCY_AUDIT','NATIVE_LICENSES','APP_LICENSE','SOURCE_REVIEW')

def candidate_digest(candidate):
    verify_manifest(candidate)
    return hashlib.sha256((candidate/'SHA256SUMS.txt').read_bytes()).hexdigest()

def template(candidate):
    return {'manifest_sha256':candidate_digest(candidate),'tests':{key:{'status':'NOT RUN','evidence':''} for key in IDS}}

def blockers(candidate, record):
    if record.get('manifest_sha256') != candidate_digest(candidate):
        raise ValueError('Evidence belongs to a different candidate')
    tests=record.get('tests',{})
    if set(tests)!=set(IDS): raise ValueError('Missing or unexpected test IDs')
    return [key for key in IDS if tests[key].get('status')!='PASS' or not isinstance(tests[key].get('evidence'),str) or not tests[key]['evidence'].strip()]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['init','check']);p.add_argument('candidate',type=Path);p.add_argument('record',type=Path);a=p.parse_args()
    try:
        candidate=a.candidate.resolve(); record=a.record.resolve()
        if record.is_relative_to(candidate): raise ValueError('Keep evidence outside candidate')
        if a.action=='init':
            data=template(candidate)
            with record.open('x',encoding='utf-8') as f: json.dump(data,f,indent=2,ensure_ascii=False)
            print('Evidence template created. All tests NOT RUN.');return 0
        pending=blockers(candidate,json.loads(record.read_text(encoding='utf-8')))
        if pending: print('BLOCKED:',', '.join(pending));return 1
        print('Checklist complete; evidence is self-reported and requires independent human review. No publication performed.');return 0
    except (OSError,ValueError,TypeError,AttributeError) as e:
        print('BLOCKED:',e,file=sys.stderr);return 1
if __name__=='__main__': raise SystemExit(main())
