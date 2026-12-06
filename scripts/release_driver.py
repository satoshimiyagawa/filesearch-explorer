"""Fail-closed local release driver; no publication or access to the search DB."""
import argparse
import os
import shutil
import subprocess
import sys
from scripts import release_tools as tools

ROOT = tools.ROOT

def run(*args, env=None):
    subprocess.run([str(x) for x in args], cwd=ROOT, check=True, env=env)

def prepare(reviewed=False):
    tools.target()
    print('Selected CPython:', sys.version.split()[0], flush=True)
    lock = tools.LOCK
    if not lock.exists():
        if reviewed:
            raise ValueError('No lock for selected Python. Run without --reviewed-lock first.')
        tools.resolve()
        tools.validate_lock(lock, sys.version_info[:2])
        print(f'Review {lock.name}, then run prepare_release.bat --reviewed-lock {sys.version_info.major}.{sys.version_info.minor}')
        return 2
    digest = tools.validate_lock(lock, sys.version_info[:2])
    if not reviewed:
        print(f'Review {lock.name} (SHA-256 {digest}), then run prepare_release.bat --reviewed-lock {sys.version_info.major}.{sys.version_info.minor}')
        return 2
    # Deliberately do not delete previous artifacts or reuse an environment.
    for name in ('.release-venv', 'release_candidate'):
        p = ROOT / name
        if p.exists() or p.is_symlink():
            raise ValueError(f'{name} already exists. Use a clean extraction or manually remove it after review.')
    run(sys.executable, '-m', 'venv', '.release-venv')
    py = ROOT / '.release-venv/Scripts/python.exe'
    run(py, '-m', 'pip', '--isolated', 'install', '--require-hashes', '--only-binary=:all:', '--index-url', 'https://pypi.org/simple', '-r', lock)
    if tools.validate_lock(lock, sys.version_info[:2]) != digest:
        raise ValueError('Lock changed during preparation')
    run(py, '-m', 'pip', 'install', '--no-deps', '-e', '.')
    run(py, '-m', 'scripts.release_tools', 'audit')
    run(py, '-m', 'scripts.ci_check', env={**os.environ, 'QT_QPA_PLATFORM':'offscreen'})
    run(py, '-m', 'scripts.build_Explorer_EXE', '--release-candidate')
    dest = ROOT / 'release_candidate'
    run(py, '-m', 'scripts.release_tools', 'inventory', dest / 'dependency_inventory.json')
    run(py, '-m', 'scripts.release_tools', 'notices', dest / 'third_party_notices')
    for name in ('README.md','README_ja.md','LICENSE'):
        shutil.copyfile(ROOT / name, dest / name)
    (dest / 'docs').mkdir()
    for name in ('THIRD_PARTY_REVIEW.md','USER_GUIDE.md','SECURITY.md','RELEASE_CHECKLIST.md','WINDOWS_ACCEPTANCE.md','RELEASE_STATUS.md'):
        shutil.copyfile(ROOT / 'docs' / name, dest / 'docs' / name)
    (dest / 'scripts').mkdir()
    for name in ('__init__.py', 'acceptance_gate.py', 'release_tools.py'):
        shutil.copyfile(ROOT / 'scripts' / name, dest / 'scripts' / name)
    if tools.validate_lock(lock, sys.version_info[:2]) != digest:
        raise ValueError('Lock changed during preparation')
    shutil.copyfile(lock, dest / 'scripts' / lock.name)
    (dest/'BUILD_RUNTIME.txt').write_text(f'CPython {sys.version.split()[0]}\nWindows x64\nLock SHA256: {digest}\n', encoding='utf-8')
    run(py, '-m', 'scripts.release_tools', 'manifest', dest)
    run(py, '-m', 'scripts.release_tools', 'verify', dest)
    print('Candidate built. Manual Windows, security and license review still required. DO NOT publish yet.')
    return 0

def main():
    p=argparse.ArgumentParser(); p.add_argument('--reviewed-lock',action='store_true'); a=p.parse_args()
    try:
        return prepare(a.reviewed_lock)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print('[ERROR]', exc, file=sys.stderr)
        print('Preparation stopped. Check Python/wheel compatibility or the failed step. No public release approved.', file=sys.stderr)
        return 1

if __name__=='__main__':
    raise SystemExit(main())
