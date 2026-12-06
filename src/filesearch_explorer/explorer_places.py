"""Per-user navigation shortcuts, independent of the search database."""
import os,json,uuid,ctypes
from pathlib import Path

KNOWN=[('デスクトップ','B4BFCC3A-DB2C-424C-B029-7FE99A87C641','Desktop'),('ダウンロード','374DE290-123F-4565-9164-39C4925E467B','Downloads'),('ドキュメント','FDD39AD0-238F-46AF-ADB4-6C85480369C7','Documents'),('ピクチャ','33E28130-4E1E-4676-835A-98395C3BC3BB','Pictures'),('ミュージック','4BD8D571-6D19-48D3-BE97-422220080E43','Music'),('ビデオ','18989B1D-99B5-455B-841C-AB7C74E4DDFC','Videos')]
def known_path(guid,fallback):
    if os.name=='nt':
        from ctypes import wintypes as w
        g=(ctypes.c_ubyte*16).from_buffer_copy(uuid.UUID(guid).bytes_le);p=ctypes.c_void_p()
        fn=ctypes.windll.shell32.SHGetKnownFolderPath;fn.argtypes=[ctypes.c_void_p,w.DWORD,w.HANDLE,ctypes.POINTER(ctypes.c_void_p)];fn.restype=ctypes.c_long
        try:
            if fn(ctypes.byref(g),0x4000,None,ctypes.byref(p))==0 and p.value:return ctypes.wstring_at(p)
        finally:
            if p.value:ctypes.windll.ole32.CoTaskMemFree(p)
    return str(Path.home()/fallback)
def defaults():
    items=[('ホーム',str(Path.home()))]+[(n,known_path(g,f)) for n,g,f in KNOWN]
    for k in ('OneDrive','OneDriveCommercial','OneDriveConsumer'):
        if os.environ.get(k):items.append(('OneDrive',os.environ[k]))
    seen=set();return [(n,p) for n,p in items if not (key(p) in seen or seen.add(key(p)))]
def key(p):return os.path.normcase(os.path.normpath(p))
class Favorites:
    def __init__(self,path=None):
        self.path=Path(path or Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'FileSearchExplorer'/'favorites.json');self.items=[]
        if self.path.exists():
            data=json.loads(self.path.read_text(encoding='utf-8'));self.items=[p for p in data if isinstance(p,str) and os.path.isabs(p)]
    def save(self,items):
        self.path.parent.mkdir(parents=True,exist_ok=True);tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,self.path);self.items=items
    def add(self,p):
        p=os.path.normpath(p)
        if not os.path.isabs(p):raise ValueError('絶対パスを指定してください。')
        if not any(key(x)==key(p) for x in self.items):self.save(self.items+[p])
    def remove(self,p):self.save([x for x in self.items if key(x)!=key(p)])


def list_subfolders(path):
    """Enumerate immediate children only; never open file contents or recurse."""
    with os.scandir(path) as entries:
        return sorted([(entry.name, entry.path) for entry in entries
                       if entry.is_dir(follow_symlinks=False)],
                      key=lambda pair: (pair[0].casefold(), pair[0]))
