"""Conservative Windows path classification. Unknown paths stay throttled."""
import os, ntpath, stat
from pathlib import Path

LOCAL='ローカル'; NETWORK='ネットワーク'; CLOUD='クラウド'; UNKNOWN='不明・制限対象'
MODES=('auto','limited','unlimited')
LABELS={'auto':'自動','limited':'制限あり','unlimited':'無制限（手動）'}

def clean(path):
    p=ntpath.normpath(str(path))
    if p.lower().startswith('\\\\?\\unc\\'):return '\\\\'+p[8:]
    if p.startswith('\\\\?\\'):return p[4:]
    return p

def cloud_path(path):
    p=ntpath.normcase(clean(path))
    for key in ('OneDrive','OneDriveCommercial','OneDriveConsumer','Dropbox','GoogleDrive'):
        base=os.environ.get(key)
        if base:
            b=ntpath.normcase(clean(base)).rstrip('\\')
            if p==b or p.startswith(b+'\\'):return True
    return any(x.lower()=='onedrive' or x.lower().startswith('onedrive - ') or x.lower() in ('dropbox','google drive','icloud drive','box sync','box drive') for x in p.split('\\'))

def drive_type(path):
    import ctypes
    drive,tail=ntpath.splitdrive(clean(path))
    if not drive or not tail.startswith('\\'):return 0
    return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(drive+'\\'))

def classify(path):
    if os.name!='nt':return UNKNOWN
    try:
        p=clean(path)
        if cloud_path(p):return CLOUD
        if p.startswith('\\\\'):return NETWORK
        typ=drive_type(p)
        if typ==4:return NETWORK
        if typ not in (2,3,5,6):return UNKNOWN
        # Inspect ancestors for junctions, cloud placeholders, and other reparse points.
        current=p; special=False
        while True:
            s=os.lstat(current); attrs=getattr(s,'st_file_attributes',0)
            if attrs & (0x1000|0x40000|0x400000):return CLOUD
            if attrs & 0x400:special=True
            parent=ntpath.dirname(current)
            if parent==current:break
            if not parent:return UNKNOWN
            current=parent
        resolved=clean(os.path.realpath(p,strict=True))
        if cloud_path(resolved):return CLOUD
        if resolved.startswith('\\\\') or drive_type(resolved)==4:return NETWORK
        if special:return UNKNOWN  # even a local-looking reparse target may hydrate remotely
        return LOCAL if drive_type(resolved) in (2,3,5,6) else UNKNOWN
    except (OSError,ValueError,AttributeError,TypeError):return UNKNOWN

def effective_rate(kind,mode,mbps,auto=True):
    if mode=='unlimited':return 0
    if mode=='auto' and auto and kind==LOCAL:return 0
    return max(0,mbps)

def file_rate(path,root_kind,mode,mbps,auto=True):
    if mode!='auto' or not auto or root_kind!=LOCAL:return effective_rate(root_kind,mode,mbps,False)
    return effective_rate(classify(path),mode,mbps,auto)
