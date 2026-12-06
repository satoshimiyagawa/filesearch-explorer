"""Local release preparation. Never publishes or reads the user's search DB."""
import argparse, hashlib, json, re, subprocess, sys, tempfile, os, platform
from pathlib import Path
from urllib.parse import urlparse
from importlib import metadata
import tomllib
ROOT=Path(__file__).resolve().parents[1]
SUPPORTED=(12,13,14,15)
def lock_name(version):
    if tuple(version) not in [(3,n) for n in SUPPORTED]:
        raise ValueError('Unsupported CPython version')
    return f'requirements_windows_x64_py{version[0]}{version[1]}.lock'

LOCK=ROOT/"scripts"/lock_name(sys.version_info[:2])

def lock_header(version):
    return f'# Windows x64 / CPython {version[0]}.{version[1]}; review and commit before release' 

def lock_text(report, version=None):
    version = version or sys.version_info[:2]
    rows={}
    for item in report['install']:
        m=item['metadata']; name=m['name']; package_version=m['version']; d=item['download_info']; u=urlparse(d['url']); h=d.get('archive_info',{}).get('hashes',{}).get('sha256','')
        if u.scheme!='https' or u.hostname!='files.pythonhosted.org' or not u.path.endswith('.whl') or not re.fullmatch(r'[a-f0-9]{64}',h):
            raise ValueError('Non-PyPI wheel or missing SHA256: '+name)
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or not re.fullmatch(r'[A-Za-z0-9.+!_-]+',package_version):raise ValueError('Invalid package metadata')
        key=re.sub(r'[-_.]+','-',name).lower()
        if key in rows:raise ValueError('Duplicate dependency: '+key)
        rows[key]=f'{key}=={package_version} --hash=sha256:{h}'
    if not {'pyside6','pypdf','pillow','defusedxml','cryptography','pyinstaller','pip-audit','regex'}<=rows.keys():raise ValueError('Incomplete resolution')
    return lock_header(version)+'\n'+'\n'.join(rows[k] for k in sorted(rows))+'\n'

def target():
    if sys.platform!='win32' or sys.implementation.name!='cpython' or sys.version_info[:2] not in [(3,n) for n in SUPPORTED] or platform.machine().lower() not in ('amd64','x86_64') or sys.maxsize<=2**32 or sys.version_info.releaselevel!='final':
        raise SystemExit('Use Windows x64 CPython 3.12–3.15 (64-bit).')

def pip(*args):
    subprocess.run([sys.executable,'-m','pip','--isolated',*args],check=True,cwd=ROOT)

def resolve():
    target()
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'report.json'
        requirements=Path(d)/'requirements.in'
        project=tomllib.loads((ROOT/'pyproject.toml').read_text(encoding='utf-8'))['project']
        requirements.write_text('\n'.join(project['dependencies']+project['optional-dependencies']['build']+project['optional-dependencies']['audit'])+'\n',encoding='utf-8')
        pip('install','--dry-run','--ignore-installed','--no-cache-dir','--only-binary=:all:','--index-url','https://pypi.org/simple','--report',str(p),'-r',str(requirements))
        content=lock_text(json.loads(p.read_text(encoding='utf-8')))
    # Never silently replace a reviewed lock.
    with LOCK.open('x',encoding='utf-8',newline='\n') as f:f.write(content)
    print('Review and commit:',LOCK.name)

def audit():
    target()
    if not LOCK.is_file():raise SystemExit('Missing reviewed lock; run resolve first.')
    validate_lock(LOCK, sys.version_info[:2])
    subprocess.run([sys.executable,'-m','pip','check'],check=True,cwd=ROOT)
    subprocess.run([sys.executable,'-m','pip_audit','--require-hashes','-r',str(LOCK)],check=True,cwd=ROOT)

def _regular(path):
    import stat
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400 or st.st_nlink>1:
        raise ValueError('Unexpected nonregular or linked file: '+str(path))

def manifest_rows(path):
    path=Path(path)
    if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400:raise ValueError('Linked artifact directory')
    rows=[]
    for p in sorted(path.rglob('*')):
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&0x400:raise ValueError('Unexpected link: '+str(p))
        if p.is_dir():continue
        _regular(p)
        if p==path/'SHA256SUMS.txt':continue
        rel=p.relative_to(path).as_posix()
        if any(ch in rel for ch in '\r\n\\'):raise ValueError('Invalid manifest filename')
        with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        rows.append(f'{h}  {rel}\n')
    if not rows:raise ValueError('Empty artifact folder')
    return rows

def manifest(path):
    path=Path(path)
    rows=manifest_rows(path)
    fd,name=tempfile.mkstemp(prefix='.manifest-',suffix='.tmp',dir=path)
    try:
        with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as out:out.writelines(rows)
        os.replace(name,path/'SHA256SUMS.txt')
    finally:
        if os.path.exists(name):os.unlink(name)

def verify_manifest(path):
    """Recompute inventory without modifying the candidate; reject extra files."""
    path=Path(path)
    expected=''.join(manifest_rows(path)).encode('utf-8')
    p=path/'SHA256SUMS.txt'; _regular(p)
    if p.read_bytes()!=expected:
        raise ValueError('Artifact manifest mismatch (changed, missing or extra file)')
    print('Manifest verified:', path)

def validate_lock(path=LOCK, version=None):
    """Accept only the canonical single-wheel lock format generated by resolve."""
    _regular(path)
    lines=path.read_text(encoding='utf-8').splitlines()
    if version is not None and (path.name!=lock_name(version) or not lines or lines[0]!=lock_header(version)):
        raise ValueError('Lock target does not match selected Python runtime')
    names=set()
    for line in lines:
        if not line.strip() or line.startswith('#'):continue
        m=re.fullmatch(r'([a-z0-9]+(?:-[a-z0-9]+)*)==([A-Za-z0-9.+!_-]+) --hash=sha256:([a-f0-9]{64})',line)
        if not m or m[1] in names:raise ValueError('Invalid or duplicate lock entry')
        names.add(m[1])
    if not {'pyside6','pypdf','pillow','defusedxml','cryptography','pyinstaller','pip-audit','regex'}<=names:raise ValueError('Incomplete lock')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(path):
    rows=[]
    for d in metadata.distributions():
        rows.append({'name':d.metadata['Name'],'version':d.version,'license_expression':d.metadata.get('License-Expression'),'license':d.metadata.get('License'),'license_files':d.metadata.get_all('License-File') or []})
    path.write_text(json.dumps(sorted(rows,key=lambda x:x['name'].lower()),ensure_ascii=False,indent=2),encoding='utf-8')

def collect_notices(path, distributions=None):
    """Collect installed wheel notices, not a certification of bundled licenses."""
    path=Path(path);path.mkdir(exist_ok=False)
    rows=[]
    for d in sorted(distributions if distributions is not None else metadata.distributions(),key=lambda x:x.metadata['Name'].lower()):
        name=d.metadata['Name'];version=d.version
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or not re.fullmatch(r'[A-Za-z0-9.+!_-]+',version) or name in ('.','..'):raise ValueError('Invalid distribution metadata')
        folder=path/(name+'-'+version);found=[]
        base=Path(d.locate_file('')).resolve()
        for entry in d.files or []:
            parts=entry.parts
            if not parts or '..' in parts or entry.is_absolute():continue
            lower=entry.name.lower()
            if not (lower.startswith(('license','licence','copying','copyright','notice','third_party','third-party')) or any(x.lower()=='licenses' for x in parts)):continue
            src=Path(d.locate_file(entry))
            if not src.is_file() or src.is_symlink() or not src.resolve().is_relative_to(base):continue
            _regular(src)
            dest=folder.joinpath(*parts);dest.parent.mkdir(parents=True,exist_ok=True)
            import shutil
            shutil.copyfile(src,dest);found.append(entry.as_posix())
        rows.append({'name':name,'version':version,'license_expression':d.metadata.get('License-Expression'),'license':d.metadata.get('License'),'collected':found,'manual_review_required':True})
    (path/'NOTICE_INVENTORY.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    (path/'READ_ME.txt').write_text('Installed package notices only. Review actual bundled native libraries, missing notices, corresponding source, and redistribution rights before publishing. Not a license compliance certificate.\n',encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['resolve','audit','manifest','verify','validate-lock','inventory','notices','lock-name']);p.add_argument('path',nargs='?',type=Path);a=p.parse_args()
    if a.command=='resolve':resolve()
    elif a.command=='audit':audit()
    elif a.command=='manifest':manifest(a.path)
    elif a.command=='verify':verify_manifest(a.path)
    elif a.command=='validate-lock':target();print(validate_lock(LOCK,sys.version_info[:2]))
    elif a.command=='lock-name':target();print(LOCK.name)
    elif a.command=='inventory':inventory(a.path)
    else:collect_notices(a.path)
