"""Persistent, transactional scan queue; no Tk calls from worker."""
import os, time, stat, sqlite3, threading
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager
from .drive_policy import classify, file_rate
from .scan_policy import dir_reason, placeholder, init_skips, record_skip, validate_dir, within, raw_metadata, validate_file
from .file_types import options, eligible, dir_allowed, selected, parse_state, MODE_STATE, SECRET_STATE, protected, TEXT_EXT
from .error_support import context, local_failure, record_error, prune_errors, begin_batch, check_space, ScanCancelled


class Checkpoint:
    def __init__(self,c,mode):
        self.c=c;self.mode=mode;self.n=0;self.start=time.monotonic();self.roots=set()
    def tick(self,rid=None):
        self.n+=1
        if rid is not None:self.roots.add(rid)
        if self.n>=100 or time.monotonic()-self.start>=30:self.flush()
    def flush(self):
        now=datetime.now().isoformat(timespec='seconds')
        self.c.executemany("INSERT INTO root_activity(root_id,mode,last_processed) VALUES(?,?,?) ON CONFLICT(root_id,mode) DO UPDATE SET last_processed=excluded.last_processed",((r,self.mode,now) for r in self.roots))
        prune_errors(self.c);self.c.execute('DELETE FROM scan_skips WHERE rowid IN (SELECT rowid FROM scan_skips ORDER BY last_seen DESC,rowid DESC LIMIT -1 OFFSET 10000)');self.c.commit();self.n=0;self.roots.clear();self.start=time.monotonic()

class ReadMeter:
    def __init__(self, mbps=2, *, stop=None):
        self.rate=max(0,mbps)*1_000_000; self.bytes=0; self.next=time.monotonic(); self.policy=None
        self.stop=stop
    def charge(self,n):
        self.bytes+=n
        if self.rate:
            self.next=max(self.next,time.monotonic())+n/self.rate
            time.sleep(max(0,self.next-time.monotonic()))
    def open(self,path,mode='rb'):
        if self.policy is not None:
            kind,override,mbps,auto=self.policy
            self.rate=file_rate(path,kind,override,mbps,auto)*1_000_000
            self.next=time.monotonic()
        return MeteredFile(open(path,mode),self)

class MeteredFile:
    def __init__(self,f,meter):self.f=f;self.meter=meter
    def __enter__(self):return self
    def __exit__(self,*args):self.f.close()
    def __getattr__(self,k):return getattr(self.f,k)
    def read(self,n=-1):
        if n==0:return b''
        parts=[];left=n
        while left!=0:
            size=262144 if left<0 else min(left,262144)
            b=self.f.read(size);self.meter.charge(len(b));parts.append(b)
            if len(b)<size:break
            if left>0:left-=len(b)
        return b''.join(parts)
    def readline(self,n=-1):
        parts=[];left=n
        while left!=0:
            size=262144 if left<0 else min(left,262144)
            b=self.f.readline(size);self.meter.charge(len(b));parts.append(b)
            if len(b)<size or b.endswith(b'\n'):break
            if left>0:left-=len(b)
        return b''.join(parts)
    def readinto(self,b):
        data=self.read(len(b));b[:len(data)]=data;return len(data)

@contextmanager
def scan_lock(dbpath):
    # OS releases the lock even on abnormal process termination. Keep lock file.
    with open(str(dbpath)+'.scanlock','a+b') as f:
        if os.fstat(f.fileno()).st_size==0:f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)

def init_queue(c):
    init_skips(c)
    c.executescript('''CREATE TABLE IF NOT EXISTS scan_sessions(root_id INTEGER PRIMARY KEY REFERENCES search_roots(id) ON DELETE CASCADE, token TEXT NOT NULL, checked INTEGER NOT NULL DEFAULT 0, errors INTEGER NOT NULL DEFAULT 0, resumed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS scan_tasks(id INTEGER PRIMARY KEY,root_id INTEGER NOT NULL REFERENCES scan_sessions(root_id) ON DELETE CASCADE,path TEXT NOT NULL,kind INTEGER NOT NULL,UNIQUE(root_id,path));
CREATE INDEX IF NOT EXISTS idx_scan_tasks_root ON scan_tasks(root_id,id);''')

def pending(db):
    with db.connect() as c:return c.execute('SELECT count(*) FROM scan_sessions').fetchone()[0]

def needs_refresh(row, path, st, desired):
    previous=row['parse_state']
    return (
        (st.st_mtime,st.st_size)!=(row['modified'],row['size'])
        or (desired and previous!=desired)
        or (not desired and previous in (MODE_STATE,SECRET_STATE))
        or previous=='解析失敗'
        or (previous.startswith('オンライン専用') and not placeholder(raw_metadata(path,st)))
    )

def run_scan(db,stop,pause,emit,*,minutes=60,maxfiles=0,mbps=2,scope=None):
    # Import lazily so the main app can import this module safely.
    from .FileSearch_v1_9 import (norm_path,norm_text,extract,folder_id,pack_body,EXCLUDED_DIR)
    context(mode='discover',stage='準備');check_space(db.path)
    start=time.monotonic();deadline=start+minutes*60 if minutes else float('inf');total=err=0;meter=ReadMeter(mbps,stop=stop);reason='完了';offline=False
    maxb=db.geti('max_content_mb',100)*1024*1024;maxchars=db.geti('max_content_chars',0);compress=db.get('compress_body','1')=='1'
    hidden,system,groups=options(db);directory_policy=lambda p,st:dir_allowed(p,st,hidden,system)
    stamp=datetime.now().isoformat(timespec='microseconds')
    with db.connect() as c:
        c.execute("UPDATE scan_history SET status='異常終了／再開可能' WHERE status='実行中'")
        h=c.execute('INSERT INTO scan_history(started_at,status) VALUES(?,?)',(stamp,'実行中')).lastrowid
    def boundary():
        nonlocal reason
        if pause.is_set():emit(('s','DB更新：一時停止中（保存済み）'))
        while pause.is_set() and not stop.is_set() and time.monotonic()<deadline:stop.wait(.25)
        if stop.is_set():reason='中断・保存'
        elif time.monotonic()>=deadline:reason='時間上限・保存'
        elif maxfiles and total>=maxfiles:reason='件数上限・保存'
        return reason!='完了'
    def progress(c,rid):
        s=c.execute('SELECT checked FROM scan_sessions WHERE root_id=?',(rid,)).fetchone();q=c.execute('SELECT count(*) FROM scan_tasks WHERE root_id=? AND kind=1',(rid,)).fetchone()[0];dirs=c.execute('SELECT count(*) FROM scan_tasks WHERE root_id=? AND kind=0',(rid,)).fetchone()[0]
        elapsed=max(.001,time.monotonic()-start);eta=f'{q*elapsed/total/60:.1f}分' if total else '算出待ち'
        emit(('s',f'DB更新：今回 {total:,}件 / ルート累計 {s[0]:,}件 / 発見済み残 {q:,}ファイル・{dirs:,}フォルダ（発見済み分目安 {eta}） / 読込 {meter.bytes/1e6:.1f}MB ({meter.bytes/1e6/elapsed:.2f}MB/s)'))
    def log(c,rid,path,ex):
        nonlocal err
        err+=1;record_error(c,rid,path,ex);c.execute('UPDATE scan_sessions SET errors=errors+1 WHERE root_id=?',(rid,))
    try:
        db.refresh_drive_types();roots=[r for r in db.roots() if r['enabled']];auto=db.get('scan_auto_local','1')=='1'
        with db.connect() as c:
            active={x[0] for x in c.execute('SELECT root_id FROM scan_sessions')}
            if scope is not None:
                rid,selected_path=scope; roots=[r for r in roots if r['id']==rid]
                if not roots:raise ValueError('有効な対象ルートがありません')
                validate_dir(roots[0]['root_path'],selected_path,EXCLUDED_DIR,roots[0]['include_subfolders'],directory_policy=directory_policy)
                new_session=c.execute('INSERT OR IGNORE INTO scan_sessions(root_id,token,resumed) VALUES(?,?,1)',(rid,stamp+':'+str(rid))).rowcount
                if new_session and not within(selected_path,roots[0]['root_path']):c.execute('INSERT OR IGNORE INTO scan_tasks(root_id,path,kind) VALUES(?,?,0)',(rid,roots[0]['root_path']))
                if not any(within(selected_path,row[0]) for row in c.execute('SELECT path FROM scan_tasks WHERE root_id=?',(rid,))):
                    c.execute('INSERT OR IGNORE INTO scan_tasks(root_id,path,kind) VALUES(?,?,0)',(rid,selected_path))
            elif not any(r['id'] in active for r in roots):
                for r in roots:
                    rid=r['id'];c.execute('INSERT INTO scan_sessions(root_id,token) VALUES(?,?)',(rid,stamp+':'+str(rid)));c.execute('INSERT INTO scan_tasks(root_id,path,kind) VALUES(?,?,0)',(rid,r['root_path']))
            else:
                roots=[r for r in roots if r['id'] in active]
                c.execute('UPDATE scan_sessions SET resumed=1')
        for r in roots:
            if boundary():break
            if not r['enabled']:continue
            rid=r['id'];root=r['root_path'];meter.policy=(r['root_type'],r['speed_mode'],mbps,auto)
            if not os.path.isdir(root):
                with db.connect() as c:c.execute("UPDATE search_roots SET connection_state='未接続' WHERE id=?",(rid,))
                offline=True;emit(('s',f'接続不可：{r["display_name"]}（保留し他のルートを継続）'));continue
            with db.connect() as c:
                existing=c.execute('SELECT token FROM scan_sessions WHERE root_id=?',(rid,)).fetchone()
                if existing:
                    token=existing[0]
                else:
                    token=stamp+':'+str(rid);c.execute('INSERT INTO scan_sessions(root_id,token) VALUES(?,?)',(rid,token));c.execute('INSERT INTO scan_tasks(root_id,path,kind) VALUES(?,?,0)',(rid,root))
                c.execute("UPDATE search_roots SET connection_state='正常' WHERE id=?",(rid,))
            with db.connect() as c:
                # FULL sync makes committed tasks durable even on power loss (subject to storage guarantees).
                c.execute('PRAGMA synchronous=FULL')
                # Checkpoint commits queue advancement and FTS updates atomically.
                last_report=time.monotonic();cp=Checkpoint(c,'discover')
                while True:
                    if pause.is_set() or stop.is_set() or time.monotonic()>=deadline or (maxfiles and total>=maxfiles):cp.flush()
                    if boundary():break
                    if scope is None:task=c.execute('SELECT id,path,kind FROM scan_tasks WHERE root_id=? ORDER BY id LIMIT 1',(rid,)).fetchone()
                    else:
                        c.create_function('within_scope',1,lambda p: within(scope[1],p),deterministic=True)
                        task=c.execute('SELECT id,path,kind FROM scan_tasks WHERE root_id=? AND within_scope(path) ORDER BY id LIMIT 1',(rid,)).fetchone()
                    if task is None:
                        if scope is not None:
                            cp.flush();break # a scoped scan never marks the whole root complete
                        if not os.path.isdir(root):reason='接続切断・保存';break
                        # Discovery never deletes registered files; existence is independent.
                        cp.flush();errors=c.execute('SELECT errors FROM scan_sessions WHERE root_id=?',(rid,)).fetchone()[0]
                        now=datetime.now().isoformat(timespec='seconds')
                        if not errors:
                            c.execute('UPDATE search_roots SET last_scan=? WHERE id=?',(now,rid));c.execute("INSERT INTO root_activity(root_id,mode,last_completed) VALUES(?,'discover',?) ON CONFLICT(root_id,mode) DO UPDATE SET last_completed=excluded.last_completed",(rid,now))
                        c.execute('DELETE FROM scan_sessions WHERE root_id=?',(rid,));c.commit()
                        
                        break
                    path=task['path'];tid=task['id']
                    context(mode='discover',root=root,path=path,processed=total,task=tid)
                    if not c.in_transaction:check_space(db.path)
                    begin_batch(c)
                    c.execute('SAVEPOINT item')
                    try:
                        if task['kind']==0:
                            validate_dir(root,path,EXCLUDED_DIR,r['include_subfolders'],directory_policy=directory_policy)
                            c.execute('DELETE FROM scan_skips WHERE root_id=? AND path=?',(rid,path))
                            entries=[]
                            with os.scandir(path) as it:
                                for ent in it:
                                    if ent.is_symlink():
                                        record_skip(c,rid,ent.path,'リンク・ジャンクション')
                                    elif ent.is_dir(follow_symlinks=False):
                                        meta=raw_metadata(ent.path,ent.stat(follow_symlinks=False));why=dir_reason(ent.path,meta,EXCLUDED_DIR,r['include_subfolders'])
                                        if not why and not dir_allowed(ent.path,meta,hidden,system):why='非表示・システム・保護フォルダ'
                                        if why:record_skip(c,rid,ent.path,why)
                                        else:entries.append((rid,ent.path,0))
                                    elif ent.is_file(follow_symlinks=False):
                                        ext=Path(ent.name).suffix.lower();low=ent.name.lower()
                                        if selected(r,ext) and eligible(ent.path,raw_metadata(ent.path,ent.stat(follow_symlinks=False)),db.path,hidden,system):entries.append((rid,ent.path,1))
                                    if len(entries)>=1000:
                                        c.executemany('INSERT OR IGNORE INTO scan_tasks(root_id,path,kind) VALUES(?,?,?)',entries);entries.clear()
                            c.executemany('INSERT OR IGNORE INTO scan_tasks(root_id,path,kind) VALUES(?,?,?)',entries)
                        else:
                            np=norm_path(path)
                            if scope is None:
                                pr=c.execute('SELECT id FROM files WHERE normalized_path=?',(np,)).fetchone()
                            else:
                                pr=c.execute('SELECT id,root_id,modified,size,parse_state FROM files WHERE normalized_path=?',(np,)).fetchone()
                            if pr is None or (scope is not None and pr['root_id']==rid):
                                meta=validate_file(root,path,EXCLUDED_DIR,r['include_subfolders'],directory_policy=directory_policy);st=os.stat(path,follow_symlinks=False)
                                ext=Path(path).suffix.lower()
                                if not selected(r,ext) or not eligible(path,meta,db.path,hidden,system):
                                    c.execute('DELETE FROM scan_tasks WHERE id=?',(tid,));c.execute('RELEASE item');cp.tick(rid);continue
                                state=parse_state(path,ext,r,groups)
                                # Explicit rescans also repair text decoded by earlier versions.
                                if pr is None or (
                                    (not state and ext in TEXT_EXT)
                                    or needs_refresh(pr,path,st,state)
                                ):
                                    x,ps=('',state) if state else extract(path,ext,maxb,opener=meter.open)
                                    if ps=='解析失敗':raise OSError('本文解析失敗（既存データ保護）')
                                    after=os.stat(path)
                                    if (after.st_mtime,after.st_size)!=(st.st_mtime,st.st_size):raise OSError('読込中にファイル変更')
                                    xs=norm_text(x);n=os.path.basename(path)
                                    if maxchars and len(xs)>maxchars:xs=xs[:maxchars];ps+='／文字数上限'
                                    fid=folder_id(c,os.path.dirname(path),path,n);xs=pack_body(xs,compress)
                                    c.execute('''INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,modified,size,name_search,last_seen_scan,content_search,parse_state) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(normalized_path) DO UPDATE SET root_id=excluded.root_id,filename=excluded.filename,folder_id=excluded.folder_id,extension=excluded.extension,modified=excluded.modified,size=excluded.size,name_search=excluded.name_search,last_seen_scan=excluded.last_seen_scan,content_search=excluded.content_search,parse_state=excluded.parse_state,access_state='利用可能' ''',(rid,n,fid,np,ext,st.st_mtime,st.st_size,norm_text(n),token,xs,ps))
                                    if pr is not None:
                                        c.execute('DELETE FROM missing_observations WHERE file_id=?',(pr['id'],))
                            c.execute('UPDATE scan_sessions SET checked=checked+1 WHERE root_id=?',(rid,));total+=1
                        c.execute('DELETE FROM scan_tasks WHERE id=?',(tid,));c.execute('RELEASE item')
                    except ScanCancelled:
                        c.execute('ROLLBACK TO item');c.execute('RELEASE item')
                        reason='中断・保存';break
                    except Exception as ex:
                        if not local_failure(ex):raise
                        c.execute('ROLLBACK TO item');c.execute('RELEASE item')
                        # A missing root or network-related error keeps the task pending.
                        if not os.path.isdir(root) or getattr(ex,'winerror',None) in {53,64,67,121,1231,1232}:
                            reason='接続切断・保存';break
                        log(c,rid,path,ex);c.execute('DELETE FROM scan_tasks WHERE id=?',(tid,));cp.tick()
                        if task['kind']==1:total+=1
                    else:cp.tick(rid)
                    if time.monotonic()-last_report>=1 or (task['kind']==1 and total and total%100==0):progress(c,rid);last_report=time.monotonic()
                cp.flush()
                if reason!='完了':
                    c.execute('UPDATE scan_sessions SET resumed=1 WHERE root_id=?',(rid,));c.commit()
                    if reason=='接続切断・保存':
                        c.execute("UPDATE search_roots SET connection_state='未接続' WHERE id=?",(rid,));c.commit();offline=True;reason='完了';continue
                    break
    except Exception:
        reason='異常終了／再開可能';raise
    finally:
        if reason=='完了' and offline:reason='接続不可ルート保留・保存'
        try:
            with db.connect() as c:c.execute('UPDATE scan_history SET finished_at=?,status=?,checked_files=?,error_count=?,duration_seconds=? WHERE id=?',(datetime.now().isoformat(timespec='seconds'),reason,total,err,time.monotonic()-start,h))
        except Exception:
            if reason!='異常終了／再開可能':raise
    # Compaction is a separate manual operation.
    result=('d',total,err,not reason.startswith('完了'),time.monotonic()-start,'新規登録：'+reason,meter.bytes)
    emit(result);return result

# Independent maintenance cursors. Each cycle has a fixed upper file ID, so
# newly registered files cannot make a cycle run forever.
MODES={'discover':'新規登録','delta':'差分更新','exist':'存在確認','auto':'まとめて更新'}
def init_maintenance(c):
    c.executescript('''CREATE TABLE IF NOT EXISTS maintenance_cursor(mode TEXT PRIMARY KEY, last_id INTEGER NOT NULL, upper_id INTEGER NOT NULL, started_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS maintenance_status(mode TEXT PRIMARY KEY, last_run TEXT, status TEXT, checked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS root_activity(root_id INTEGER REFERENCES search_roots(id) ON DELETE CASCADE,mode TEXT NOT NULL,last_processed TEXT,last_completed TEXT,PRIMARY KEY(root_id,mode));
CREATE TABLE IF NOT EXISTS maintenance_root_cycle(mode TEXT,root_id INTEGER REFERENCES search_roots(id) ON DELETE CASCADE,failed INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(mode,root_id));
CREATE TABLE IF NOT EXISTS missing_observations(file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE, first_seen REAL NOT NULL);
''')

def mode_status(db):
    with db.connect() as c:
        n=c.execute('SELECT count(*) FROM scan_sessions').fetchone()[0]
        h=c.execute('SELECT started_at FROM scan_history ORDER BY id DESC LIMIT 1').fetchone()
        result=[f'新規登録：未完了ルート {n}'+(' / '+h[0][:16] if h else '')]
        for mode in ('delta','exist'):
            cur=c.execute('SELECT last_id,upper_id FROM maintenance_cursor WHERE mode=?',(mode,)).fetchone()
            status=c.execute('SELECT last_run,status FROM maintenance_status WHERE mode=?',(mode,)).fetchone()
            result.append(MODES[mode]+('：再開待ち ID %s/%s'%tuple(cur) if cur else '：待機')+(' / '+status[0][:16]+' '+status[1] if status else ''))
        m=c.execute('SELECT count(*) FROM missing_observations').fetchone()[0]
        return ' | '.join(result)+f' | 削除確認待ち {m}件'

def confirmed_missing(root,path):
    """Only explicit absence from a readable ancestor directory is evidence.
    Permission/network errors propagate and never count as missing."""
    root=os.path.abspath(root);path=os.path.abspath(path)
    if os.path.normcase(os.path.commonpath([root,path]))!=os.path.normcase(root) or path==root:return False
    # Walk upward to a readable ancestor. Missing root is not evidence.
    child=path
    while child!=root:
        parent=os.path.dirname(child)
        try:
            with os.scandir(parent) as entries:
                absent=not any(os.path.normcase(e.name)==os.path.normcase(os.path.basename(child)) for e in entries)
            # Check root separately, even if a descendant was accessible.
            with os.scandir(root) as entries:next(entries,None)
            return absent
        except FileNotFoundError:
            if parent==root:return False
            child=parent
    return False

def run_maintenance(db,stop,pause,emit,mode,*,minutes=60,maxfiles=0,mbps=2,missing_age=86400):
    from .FileSearch_v1_9 import norm_text,extract,pack_body,EXCLUDED_DIR
    hidden,system,groups=options(db);directory_policy=lambda p,st:dir_allowed(p,st,hidden,system)
    if mode not in ('delta','exist'):raise ValueError(mode)
    context(mode=mode,stage='準備');check_space(db.path)
    start=time.monotonic();deadline=start+minutes*60 if minutes else float('inf')
    db.refresh_drive_types();auto=db.get('scan_auto_local','1')=='1';meter=ReadMeter(mbps,stop=stop);total=err=0;reason='完了';stamp=datetime.now().isoformat(timespec='seconds');label=MODES[mode]
    maxb=db.geti('max_content_mb',100)*1024*1024;maxchars=db.geti('max_content_chars',0);compress=db.get('compress_body','1')=='1'
    with db.connect() as c:
        c.execute('PRAGMA synchronous=FULL')
        fresh=c.execute('INSERT OR IGNORE INTO maintenance_cursor SELECT ?,0,coalesce(max(id),0),? FROM files',(mode,stamp)).rowcount
        if fresh:
            c.execute('DELETE FROM maintenance_root_cycle WHERE mode=?',(mode,))
            c.execute('INSERT INTO maintenance_root_cycle(mode,root_id) SELECT ?,id FROM search_roots WHERE enabled=1 AND EXISTS(SELECT 1 FROM files WHERE root_id=search_roots.id)',(mode,))
        c.commit()
        cursor=c.execute('SELECT * FROM maintenance_cursor WHERE mode=?',(mode,)).fetchone();last,upper=cursor['last_id'],cursor['upper_id']
        roots={r['id']:r for r in db.roots() if r['enabled']};offline=set();verified=set();last_report=0;batch=[];cp=Checkpoint(c,mode)
        while True:
            if pause.is_set():
                cp.flush();emit(('s',label+'：一時停止中（保存済み）'))
            while pause.is_set() and not stop.is_set() and time.monotonic()<deadline:stop.wait(.2)
            if stop.is_set():reason='中断・保存';break
            if time.monotonic()>=deadline:reason='時間上限・保存';break
            if maxfiles and total>=maxfiles:reason='件数上限・保存';break
            if not batch:
                batch=list(c.execute('''SELECT f.id,f.root_id,f.modified,f.size,f.extension,f.parse_state,d.prefix||f.filename AS path FROM files f JOIN folders d ON d.id=f.folder_id WHERE f.id>? AND f.id<=? ORDER BY f.id LIMIT 256''',(last,upper)))
                if not batch:
                    cp.flush();now=datetime.now().isoformat(timespec='seconds')
                    c.execute("INSERT INTO root_activity(root_id,mode,last_completed) SELECT root_id,mode,? FROM maintenance_root_cycle WHERE mode=? AND failed=0 AND root_id IN (SELECT id FROM search_roots WHERE enabled=1) ON CONFLICT(root_id,mode) DO UPDATE SET last_completed=excluded.last_completed",(now,mode))
                    c.execute('DELETE FROM maintenance_root_cycle WHERE mode=?',(mode,));c.execute('DELETE FROM maintenance_cursor WHERE mode=?',(mode,));c.commit();break
            f=batch.pop(0);fid=f['id'];rid=f['root_id'];r=roots.get(rid);path=f['path'];last=fid
            success=False
            if r and rid not in offline:
                context(mode=mode,root=r['root_path'],path=path,processed=total,file_id=fid)
                if not c.in_transaction:check_space(db.path)
                begin_batch(c)
                c.execute('SAVEPOINT item')
                try:
                    if rid not in verified and not os.path.isdir(r['root_path']):
                        offline.add(rid);c.execute("UPDATE search_roots SET connection_state='未接続' WHERE id=?",(rid,))
                    else:
                        verified.add(rid)
                        try:st=os.stat(path)
                        except FileNotFoundError:
                            if not os.path.isdir(r['root_path']):raise OSError('ルート接続不可')
                            if mode=='exist' and confirmed_missing(r['root_path'],path):
                                now=time.time();old=c.execute('SELECT first_seen FROM missing_observations WHERE file_id=?',(fid,)).fetchone()
                                if old and now-old[0]>=missing_age:
                                    # Recheck immediately before deleting; original file is never touched.
                                    try:os.stat(path)
                                    except FileNotFoundError:
                                        if confirmed_missing(r['root_path'],path):c.execute('DELETE FROM files WHERE id=?',(fid,))
                                else:c.execute('INSERT OR IGNORE INTO missing_observations VALUES(?,?)',(fid,now))
                        else:
                            if not stat.S_ISREG(st.st_mode):raise OSError('通常ファイルではありません')
                            c.execute('DELETE FROM missing_observations WHERE file_id=?',(fid,))
                            desired=parse_state(path,f['extension'],r,groups)
                            if mode=='delta' and needs_refresh(f,path,st,desired):
                                # Keep cursor and data atomic within checkpoint.
                                meta=validate_file(r['root_path'],path,EXCLUDED_DIR,r['include_subfolders'],directory_policy=directory_policy)
                                if not selected(r,f['extension']) or not eligible(path,meta,db.path,hidden,system):raise ValueError('現在の登録設定の対象外です（既存情報は保持）')
                                meter.policy=(r['root_type'],r['speed_mode'],mbps,auto);text,ps=('',desired) if desired else extract(path,f['extension'],maxb,opener=meter.open)
                                if ps=='解析失敗':raise OSError('本文解析失敗（旧データ保持）')
                                after=os.stat(path)
                                if (after.st_mtime,after.st_size)!=(st.st_mtime,st.st_size):raise OSError('読込中にファイル変更')
                                text=norm_text(text)
                                if maxchars and len(text)>maxchars:text=text[:maxchars];ps+='／文字数上限'
                                c.execute('UPDATE files SET modified=?,size=?,content_search=?,parse_state=?,access_state=? WHERE id=?',(st.st_mtime,st.st_size,pack_body(text,compress),ps,'利用可能',fid))
                            c.execute("UPDATE search_roots SET connection_state='正常' WHERE id=? AND connection_state<>'正常'",(rid,))
                        success=True
                    c.execute('RELEASE item')
                except ScanCancelled:
                    c.execute('ROLLBACK TO item');c.execute('RELEASE item')
                    reason='中断・保存';break
                except Exception as ex:
                    if not local_failure(ex):raise
                    c.execute('ROLLBACK TO item');c.execute('RELEASE item');err+=1
                    record_error(c,rid,path,ex)
                    if not os.path.isdir(r['root_path']) or getattr(ex,'winerror',None) in {53,64,67,121,1231,1232}:
                        offline.add(rid);c.execute("UPDATE search_roots SET connection_state='未接続' WHERE id=?",(rid,))
            if not success:c.execute('UPDATE maintenance_root_cycle SET failed=1 WHERE mode=? AND root_id=?',(mode,rid))
            c.execute('UPDATE maintenance_cursor SET last_id=? WHERE mode=?',(last,mode));cp.tick(rid if success else None);total+=1
            if time.monotonic()-last_report>=1:
                emit(('s',f'{label}：今回 {total:,}件 / ID {last:,}/{upper:,} / 読込 {meter.bytes/1e6:.1f}MB'));last_report=time.monotonic()
        cp.flush()
        if offline:reason+='（接続不可ルートは次周期で再確認）'
        c.execute('INSERT INTO maintenance_status VALUES(?,?,?,?) ON CONFLICT(mode) DO UPDATE SET last_run=excluded.last_run,status=excluded.status,checked=excluded.checked',(mode,stamp,reason,total));c.commit()
    result=('d',total,err,not reason.startswith('完了'),time.monotonic()-start,label+'：'+reason,meter.bytes);emit(result);return result

def run_modes(db,stop,pause,emit,mode,*,minutes=60,maxfiles=0,mbps=2):
    if mode=='discover':return run_scan(db,stop,pause,emit,minutes=minutes,maxfiles=maxfiles,mbps=mbps)
    if mode in ('delta','exist'):return run_maintenance(db,stop,pause,emit,mode,minutes=minutes,maxfiles=maxfiles,mbps=mbps)
    # Each phase gets its own budget; never let maintenance starve discovery.
    results=[]
    for m in ('delta','exist','discover'):
        if stop.is_set():break
        budget=db.geti('scan_'+m+'_minutes',{'delta':15,'exist':5,'discover':40}[m]);cap=db.geti('scan_'+m+'_maxfiles',0)
        if budget==0:continue
        fn=run_scan if m=='discover' else run_maintenance
        args=() if m=='discover' else (m,)
        def relay(e):
            if e[0]!='d':emit(e)
        results.append(fn(db,stop,pause,relay,*args,minutes=budget,maxfiles=cap,mbps=mbps))
    result=('d',sum(x[1] for x in results),sum(x[2] for x in results),stop.is_set() or any(x[3] for x in results),sum(x[4] for x in results),'まとめて更新：'+' / '.join(x[5] for x in results) if results else 'まとめて更新：処理なし',sum(x[6] for x in results));emit(result);return result

def retry_file(db, stop, emit, rid, path, *, mbps=2):
    """Explicit retry of one logged file; never deletes an existing index on failure."""
    from .FileSearch_v1_9 import norm_path,norm_text,extract,folder_id,pack_body,EXCLUDED_DIR
    context(mode='retry',root_id=rid,path=path,processed=0)
    start=time.monotonic();check_space(db.path);db.refresh_drive_types();meter=ReadMeter(mbps,stop=stop)
    roots={r['id']:r for r in db.roots() if r['enabled']};r=roots.get(rid)
    if not r:raise ValueError('対象ルートが無効または削除されています')
    root=norm_path(r['root_path']);np=norm_path(path)
    if os.path.commonpath([root,np])!=root or np==root:raise ValueError('対象ルート外のパスです')
    if not r['include_subfolders'] and norm_path(os.path.dirname(path))!=root:raise ValueError('サブフォルダは対象外です')
    ext=Path(path).suffix.lower();name=os.path.basename(path)
    hidden,system,groups=options(db);directory_policy=lambda p,st:dir_allowed(p,st,hidden,system)
    if not selected(r,ext) or protected(path,db.path):raise ValueError('登録対象外のファイルです')
    meter.policy=(r['root_type'],r['speed_mode'],mbps,db.get('scan_auto_local','1')=='1')
    error=None
    try:
        meta=validate_file(r['root_path'],path,EXCLUDED_DIR,r['include_subfolders'],directory_policy=directory_policy);st=os.stat(path,follow_symlinks=False)
        if not eligible(path,meta,db.path,hidden,system):raise ValueError('登録対象外のファイルです')
        if not stat.S_ISREG(st.st_mode):raise ValueError('通常ファイルではありません')
        desired=parse_state(path,ext,r,groups);text,ps=('',desired) if desired else extract(path,ext,db.geti('max_content_mb',100)*1024**2,opener=meter.open)
        if ps=='解析失敗':raise OSError('本文解析失敗')
        after=os.stat(path)
        if (after.st_size,after.st_mtime)!=(st.st_size,st.st_mtime):raise OSError('読込中にファイル変更')
        text=norm_text(text);cap=db.geti('max_content_chars',0)
        if cap and len(text)>cap:text=text[:cap];ps+='／文字数上限'
        body=pack_body(text,db.get('compress_body','1')=='1')
        if stop.is_set():emit(('d',0,0,True,time.monotonic()-start,'個別再処理：中断',meter.bytes));return
        with db.connect() as c:
            begin_batch(c)
            existing=c.execute('SELECT id,root_id FROM files WHERE normalized_path=?',(np,)).fetchone()
            if existing and existing['root_id']!=rid:raise ValueError('別ルートで登録済みです')
            fid=folder_id(c,os.path.dirname(path),path,name)
            c.execute('''INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,modified,size,name_search,content_search,parse_state) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(normalized_path) DO UPDATE SET modified=excluded.modified,size=excluded.size,content_search=excluded.content_search,parse_state=excluded.parse_state,access_state='利用可能' ''',(rid,name,fid,np,ext,st.st_mtime,st.st_size,norm_text(name),body,ps))
            if existing:c.execute('DELETE FROM missing_observations WHERE file_id=?',(existing['id'],))
    except ScanCancelled:
        emit(('d',0,0,True,time.monotonic()-start,'個別再処理：中断',meter.bytes));return
    except Exception as ex:
        if not local_failure(ex):raise
        error=ex
        with db.connect() as c:record_error(c,rid,path,ex);prune_errors(c)
    emit(('d',0 if error else 1,1 if error else 0,False,time.monotonic()-start,'個別再処理：'+('失敗（旧データ保持）' if error else '完了'),meter.bytes))


def retry_history(db,stop,pause,emit,*,minutes=60,maxfiles=0,mbps=2):
    """Recover historical parser failures, deduplicate and skip recovered rows."""
    from .FileSearch_v1_9 import norm_path,EXCLUDED_DIR
    start=time.monotonic();total=errors=read=0;seen=set();reason='完了'
    roots={r['id']:r for r in db.roots() if r['enabled']}
    with db.connect() as c:
        records=c.execute("SELECT root_id,file_path,error_text FROM scan_errors ORDER BY id DESC").fetchall()
    for r in records:
        rid,path=r['root_id'],r['file_path']
        if not path or rid not in roots:continue
        if not any(x in r['error_text'] for x in ('ParseError','ParseLimit','UnidentifiedImageError','BadZipFile','DependencyError','DecompressionBomb')):continue
        np=norm_path(path)
        if np in seen:continue
        seen.add(np)
        with db.connect() as c:
            old=c.execute('SELECT parse_state FROM files WHERE normalized_path=?',(np,)).fetchone()
        if old and old[0]!='解析失敗':continue
        while pause.is_set() and not stop.is_set():
            emit(('s','一時停止中（保存済み）'));time.sleep(.2)
        if stop.is_set() or (minutes and time.monotonic()-start>=minutes*60) or (maxfiles and total>=maxfiles):reason='中断';break
        results=[]
        try:retry_file(db,stop,results.append,rid,path,mbps=mbps)
        except ValueError:continue # obsolete root/path configuration
        if results:
            e=results[-1];read+=e[6]
            if e[3]:reason='中断';break
            total+=1;errors+=e[2]
        emit(('s',f'過去エラー再登録：{total:,}件 / エラー {errors:,}件'))
    emit(('d',total,errors,reason!='完了',time.monotonic()-start,'過去エラー再登録：'+reason,read))
