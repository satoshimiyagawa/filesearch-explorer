"""UI-independent shared session and index worker."""
import threading, queue, os, sys
from pathlib import Path
from dataclasses import dataclass, field
from registration import retry_file, retry_history, run_scan
from scan_policy import validate_dir
from FileSearch_v1_9 import EXCLUDED_DIR
from FileSearch_v1_9 import Database, DB_NAME, run_modes, scan_lock, check_space, context, fatal_log, describe, friendly, norm_path

@dataclass
class TabState:
    folder: str
    history: list = field(default_factory=list)
    cursor: int = -1
    query: str = ''
    def __post_init__(self):
        if not self.history: self.folder=os.path.normpath(self.folder); self.history=[self.folder]; self.cursor=0
    def navigate(self, folder):
        folder=os.path.normpath(folder)
        if folder!=self.folder:
            self.history=self.history[:self.cursor+1]+[folder]; self.cursor+=1; self.folder=folder
        self.query=''
    def step(self, delta):
        target=self.cursor+delta
        if 0<=target<len(self.history):
            self.cursor=target; self.folder=self.history[target]; self.query=''
        return self.folder

class IndexController:
    def __init__(self, db):
        self.db=db; self.stop=threading.Event(); self.pause=threading.Event(); self.events=queue.Queue(); self.worker=None; self.guard=threading.Lock(); self.mode=None
    @property
    def busy(self): return self.worker is not None and self.worker.is_alive()
    def start(self, mode='auto'):
        with self.guard:
            if self.busy: return False
            self.stop.clear(); self.pause.clear(); self.mode=mode; self.worker=threading.Thread(target=self._run,args=(mode,),daemon=False); self.worker.start(); return True
    def mutate(self,fn):
        with self.guard:
            if self.busy:raise RuntimeError('DB更新中は変更できません。')
            with scan_lock(self.db.path):return fn()
    def _run(self,mode):
        context(mode=mode,stage='開始')
        try:
            with scan_lock(self.db.path):
                check_space(self.db.path)
                if mode in ('compact','backup','diagnostics'):
                    if mode=='compact':
                        check_space(self.db.path,2*self.db.path.stat().st_size);self.db.optimize();self.db.compact();self.events.put(('s','DB圧縮完了'))
                    elif mode=='backup':
                        check_space(self.db.path,self.db.path.stat().st_size+ (Path(str(self.db.path)+'-wal').stat().st_size if Path(str(self.db.path)+'-wal').exists() else 0));self.events.put(('s','バックアップ完了：'+str(self.db.backup())))
                    else:self.events.put(('diagnostics',self.db.diagnostics(),self.db.integrity()))
                    return
                if self.db.get('auto_backup','1')=='1':
                    self.events.put(('s','バックアップ作成中'))
                    check_space(self.db.path,sum(p.stat().st_size for p in (self.db.path,Path(str(self.db.path)+'-wal')) if p.exists()))
                    self.db.backup()
                if not self.stop.is_set():
                    limits=dict(minutes=self.db.geti('scan_minutes',60),maxfiles=self.db.geti('scan_maxfiles',0),mbps=self.db.geti('scan_mbps',2))
                    if isinstance(mode,tuple) and mode[0]=='delete_root':
                        with self.db.connect() as c:
                            c.execute('DELETE FROM scan_errors WHERE root_id=?',(mode[1],));c.execute('DELETE FROM search_roots WHERE id=?',(mode[1],))
                        self.events.put(('s','DB登録情報の削除完了（原本変更なし）'))
                    elif isinstance(mode,tuple) and mode[0]=='rescan':
                        rid,path=mode[1:];r=next((r for r in self.db.roots() if r['id']==rid and r['enabled']),None)
                        if r is None:raise ValueError('有効な対象を選択してください。')
                        validate_dir(r['root_path'],path,EXCLUDED_DIR,r['include_subfolders']);run_scan(self.db,self.stop,self.pause,self.events.put,scope=(rid,path),**limits)
                    elif isinstance(mode,tuple) and mode[0]=='retry':retry_file(self.db,self.stop,self.events.put,mode[1],mode[2],mbps=limits['mbps'])
                    elif mode=='retry_history':retry_history(self.db,self.stop,self.pause,self.events.put,**limits)
                    elif mode in ('auto','discover','delta','exist'):run_modes(self.db,self.stop,self.pause,self.events.put,mode,**limits)
                    else:raise ValueError('不明な更新モード')
        except Exception as exc:
            log=fatal_log(self.db.path,exc); self.events.put(('f',describe(exc)+'\n'+friendly(exc)+'\n'+str(log or 'ログ保存失敗')))
        finally: self.events.put(('idle',))
    def cancel(self): self.stop.set(); self.pause.clear()

def db_path(mode='auto'):
    from db_storage import private_directory,select_db_path
    directory=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    return select_db_path(directory,private_directory(),mode)


def add_search_root(db,path):
    """Register only; never start a scan or change existing root ownership."""
    path=os.path.normpath(os.path.abspath(os.fspath(path)))
    if not os.path.isdir(path):raise ValueError('アクセス可能なフォルダを指定してください。')
    target=norm_path(path);roots=db.roots()
    for r in roots:
        if norm_path(r['root_path'])==target:return ('exists' if r['enabled'] else 'disabled',r['root_path'])
    for r in roots:
        if not r['enabled'] or not r['include_subfolders']:continue
        base=norm_path(r['root_path'])
        try:
            if os.path.commonpath([base,target])==base:return 'covered',r['root_path']
        except ValueError:continue
    db.add_root(path);return 'added',path
