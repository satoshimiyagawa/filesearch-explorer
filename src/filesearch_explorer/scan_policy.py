"""Metadata-only traversal rules. Never follow unknown reparse points."""
import os, stat
from pathlib import Path
from datetime import datetime
from .drive_policy import cloud_path

CLOUD_TAG=0x9000001A

def cloud_tag(tag):
    return (tag & 0xFFFF0FFF)==CLOUD_TAG

def placeholder(st):
    return bool(getattr(st,'st_file_attributes',0)&(0x1000|0x40000|0x400000))

def raw_metadata(path,st):
    # Python stat may resolve non-name-surrogate reparse points on Windows.
    # FindFirstFileW reads directory metadata without opening the data stream.
    if os.name!='nt' or not (cloud_path(path) or getattr(st,'st_file_attributes',0)&0x400):return st
    import ctypes
    from ctypes import wintypes as w
    from types import SimpleNamespace
    class FindData(ctypes.Structure):
        _fields_=[('attrs',w.DWORD),('creation',w.FILETIME),('access',w.FILETIME),('write',w.FILETIME),('sizehi',w.DWORD),('sizelo',w.DWORD),('tag',w.DWORD),('reserved',w.DWORD),('name',w.WCHAR*260),('alt',w.WCHAR*14)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    find=k.FindFirstFileW;find.argtypes=[w.LPCWSTR,ctypes.POINTER(FindData)];find.restype=w.HANDLE
    close=k.FindClose;close.argtypes=[w.HANDLE];close.restype=w.BOOL
    p=os.path.abspath(path)
    extended = chr(92)*2+'?'+chr(92)
    if len(p)>=248 and not p.startswith(extended):
        p=extended+'UNC'+chr(92)+p[2:] if p.startswith(chr(92)*2) else extended+p
    data=FindData();h=find(p,ctypes.byref(data))
    if h==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    try:return SimpleNamespace(st_mode=st.st_mode,st_file_attributes=data.attrs,st_reparse_tag=data.tag if data.attrs&0x400 else 0)
    finally:close(h)

def dir_reason(path,st,excluded,include=True):
    if not include:return 'サブフォルダ無効'
    name=Path(path).name.lower()
    if name in {'$recycle.bin','system volume information'}:return '保護フォルダ: '+name
    # Generic business folder names must not be excluded in cloud storage.
    if name in excluded and not (cloud_path(path) and name in {'temp','appdata','node_modules','microsoftedgebackups'}):return '除外フォルダ名: '+name
    tag=getattr(st,'st_reparse_tag',0);attrs=getattr(st,'st_file_attributes',0)
    if stat.S_ISLNK(st.st_mode) or tag in (0xA0000003,0xA000000C):return 'リンク・ジャンクション'
    if attrs&0x400 and not cloud_tag(tag):return '不明な再解析ポイント'
    return None

def within(root,path):
    try:return os.path.commonpath([os.path.normcase(os.path.abspath(root)),os.path.normcase(os.path.abspath(path))])==os.path.normcase(os.path.abspath(root))
    except ValueError:return False

def validate_dir(root,path,excluded,include=True,*,directory_policy=None):
    if not within(root,path):raise ValueError('対象ルート外です')
    if not include and os.path.normcase(os.path.abspath(root))!=os.path.normcase(os.path.abspath(path)):raise ValueError('サブフォルダ無効')
    current=os.path.abspath(path);base=os.path.normcase(os.path.abspath(root))
    while True:
        st=raw_metadata(current,os.lstat(current))
        if not stat.S_ISDIR(st.st_mode):raise ValueError('通常フォルダではありません: '+current)
        reason=dir_reason(current,st,excluded if os.path.normcase(current)!=base else set())
        if reason:raise ValueError(reason+': '+current)
        if directory_policy and os.path.normcase(current)!=base and not directory_policy(current,st):raise ValueError("非表示・システム・保護フォルダ: "+current)
        if os.path.normcase(current)==base:break
        current=os.path.dirname(current)

def init_skips(c):
    c.execute('''CREATE TABLE IF NOT EXISTS scan_skips(root_id INTEGER NOT NULL REFERENCES search_roots(id) ON DELETE CASCADE,path TEXT NOT NULL,reason TEXT NOT NULL,last_seen TEXT NOT NULL,PRIMARY KEY(root_id,path))''')

def record_skip(c,rid,path,reason):
    c.execute('INSERT INTO scan_skips VALUES(?,?,?,?) ON CONFLICT(root_id,path) DO UPDATE SET reason=excluded.reason,last_seen=excluded.last_seen',(rid,path,reason,datetime.now().isoformat(timespec='seconds')))

def validate_file(root,path,excluded,include=True,*,directory_policy=None):
    """Reject swapped links and out-of-root targets before a parser reads content.
    This is a best-effort check, not an atomic Windows handle-based sandbox.
    """
    if not within(root,path):raise ValueError('対象ルート外のファイルです')
    validate_dir(root,os.path.dirname(path),excluded,include,directory_policy=directory_policy)
    st=raw_metadata(path,os.lstat(path));tag=getattr(st,'st_reparse_tag',0)
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or tag in (0xA0000003,0xA000000C) or (getattr(st,'st_file_attributes',0)&0x400 and not cloud_tag(tag)):
        raise ValueError('リンクまたは通常ファイル以外は解析しません')
    return st
