from __future__ import annotations
from contextlib import contextmanager
import io, csv, tempfile
from error_support import ParseError, ParseLimit, ResourceError, context, fatal_log, friendly, describe, check_space
from drive_policy import classify, effective_rate, LABELS, LOCAL, NETWORK, CLOUD, UNKNOWN
from registration import init_queue, init_maintenance, pending, run_modes, mode_status, MODES, scan_lock, retry_file, retry_history, run_scan
import os, sys, re, zlib, queue, shutil, sqlite3, subprocess, threading, time, unicodedata, zipfile
import xml.etree.ElementTree as ET
from defusedxml.ElementTree import fromstring as safe_xml
from defusedxml.common import DefusedXmlException
from datetime import datetime
from pathlib import Path
APP_VERSION='1.18.0'; APP_TITLE=f'FileSearch v{APP_VERSION}'; DB_NAME='FileSearch_v1_9.db'
from file_types import TEXT_EXT, GROUPS, DEFAULT_PARSE, PARSE_GROUPS, group, secret, MODE_STATE, SECRET_STATE
OOXML_EXT={'.docx','.docm','.xlsx','.xlsm','.pptx','.pptm'}
IMAGE_EXT={'.jpg','.jpeg','.png','.bmp','.gif','.tif','.tiff','.webp','.heic'}; PDF_EXT={'.pdf'}
TARGET_EXT=TEXT_EXT|OOXML_EXT|IMAGE_EXT|PDF_EXT|{'.xls','.doc','.ppt'}
CAD_EXT={'.prt','.asm','.drw','.dwg','.dxf','.step','.stp','.iges','.igs','.x_t','.x_b','.par','.psm','.sldprt','.sldasm','.catpart','.catproduct','.ipt','.iam','.3dm','.f3d','.jt','.ifc','.dgn'}
EXCLUDED_DIR={'appdata','temp','onedrivetemp','microsoftedgebackups','.vscode','.vs','.git','node_modules','__pycache__'}
EXCLUDED_NAMES={'desktop.ini','thumbs.db'}; EXCLUDED_SUFFIX={'.tmp','.temp','.bak','.lock','.laccdb'}
def norm_text(v): return ' '.join(unicodedata.normalize('NFKC',str(v)).lower().split())
def norm_path(v): return os.path.normcase(os.path.normpath(os.path.abspath(v)))
def pack_body(text,enabled=False):
    if not text:return text
    raw=text.encode('utf-8')
    if len(raw)>MAX_BODY_BYTES:raise ParseLimit('DB本文の安全上限256 MiB超過')
    if not enabled:return text
    packed=zlib.compress(raw,3)
    return packed if len(packed)+16<len(raw) else text

MAX_BODY_BYTES=256*1024**2

def unpack_body(value):
    if not isinstance(value,bytes):return value
    decoder=zlib.decompressobj()
    raw=decoder.decompress(value,MAX_BODY_BYTES+1)
    if len(raw)>MAX_BODY_BYTES or decoder.unconsumed_tail:
        raise ValueError('DB本文の展開安全上限超過（256 MiB）')
    if not decoder.eof or decoder.unused_data:
        raise ValueError('DB本文の圧縮データが不正です')
    return raw.decode('utf-8')

def folder_id(c,parent,full,name):
    if not full.endswith(name):raise ValueError('Invalid filename/path pair')
    prefix=full[:-len(name)] if name else full
    c.execute('INSERT OR IGNORE INTO folders(parent_path,prefix) VALUES(?,?)',(parent,prefix))
    return c.execute('SELECT id FROM folders WHERE parent_path=? AND prefix=?',(parent,prefix)).fetchone()[0]

def is_cloud_placeholder(path):
    from scan_policy import placeholder, raw_metadata
    try:return placeholder(raw_metadata(path,os.stat(path,follow_symlinks=False)))
    except OSError:
        if os.name=='nt':raise
        return False
def xml_text(blob):
    r=safe_xml(blob, forbid_dtd=True, forbid_entities=True, forbid_external=True);return ' '.join(e.text.strip() for e in r.iter() if e.text and e.text.strip())
def read_text(path,maxb,opener=open):
    with opener(path,'rb') as f:d=f.read(maxb+1)
    if len(d)>maxb:return '','サイズ上限により本文未解析'
    if b'\0' in d[:4096] and not d.startswith((b'\xff\xfe',b'\xfe\xff')):return '','バイナリ・本文未解析'
    for enc in ('utf-8-sig','utf-16','cp932'):
        try:return d.decode(enc),'解析済み'
        except UnicodeDecodeError:pass
    return '','文字コード判定失敗'
def read_ooxml(path,ext,maxb,opener=open):
    if os.path.getsize(path)>maxb:return '','サイズ上限により本文未解析'
    parts=[]
    with opener(path,'rb') as stream:
        signature=stream.read(8)
    if signature==bytes.fromhex('D0CF11E0A1B11AE1'):return '', '解析制限：Office複合文書（暗号化等）'
    if not signature.startswith(b'PK'):return '', '解析制限：Office内部形式不一致'
    with opener(path,'rb') as stream, zipfile.ZipFile(stream) as z:
        ns=z.namelist()
        if ext in {'.docx','.docm'}:wanted=[n for n in ns if n=='word/document.xml' or n.startswith(('word/header','word/footer','word/comments'))]
        elif ext in {'.xlsx','.xlsm'}:wanted=[n for n in ns if n in {'xl/sharedStrings.xml','xl/workbook.xml'} or (n.startswith('xl/worksheets/sheet') and n.endswith('.xml')) or n.startswith('xl/comments')]
        else:wanted=[n for n in ns if n.endswith('.xml') and n.startswith(('ppt/slides/slide','ppt/notesSlides/notesSlide'))]
        limit=128*1024**2
        infos=[z.getinfo(n) for n in wanted]
        if sum(i.file_size for i in infos)>limit:raise ParseLimit('Office XML展開上限128 MiB超過')
        remaining=limit
        for info in infos:
            with z.open(info) as member:
                blob=member.read(remaining+1)
                if len(blob)>remaining:raise ParseLimit('Office XML展開上限超過')
                remaining-=len(blob)
            t=xml_text(blob);parts.append(t) if t else None
    return ' '.join(parts),('解析済み' if parts else '本文なし／未解析')
def read_pdf(path,maxb,opener=open):
    try:
        from pypdf import PdfReader
    except ImportError:return '','PDFライブラリ未導入'
    if os.path.getsize(path)>maxb:return '','サイズ上限により本文未解析'
    with opener(path,'rb') as stream:data=stream.read(maxb+1)
    if len(data)>maxb:return '','サイズ上限により本文未解析'
    r=PdfReader(io.BytesIO(data),strict=False)
    if r.is_encrypted:
        try:
            if not r.decrypt(''):return '','暗号化PDF・本文未解析'
        except MemoryError:raise
        except Exception as exc:
            if type(exc).__name__=='DependencyError':return '', '解析制限：PDF依存ライブラリ不足'
            return '','暗号化PDF・本文未解析'
    p=[];chars=0
    for page in r.pages:
        t=page.extract_text() or ''
        chars+=len(t)
        if chars>16_000_000:raise ParseLimit('PDF抽出文字数安全上限1600万文字超過')
        if t.strip():p.append(t.strip())
    return ' '.join(p),('解析済み' if p else 'PDF本文なし／未解析')
def read_image(path,opener=open):
    try:
        from PIL import Image, ExifTags
    except ImportError:return '','画像ライブラリ未導入'
    with opener(path,'rb') as stream, Image.open(stream) as im:
        p=[f'width {im.width}',f'height {im.height}',f'format {im.format or ""}',f'mode {im.mode or ""}']
        try:
            ex=im.getexif()
            if ex and ExifTags:
                for k,v in ex.items():
                    if not isinstance(v,bytes) and len(str(v))<=1000:p.append(f'{ExifTags.TAGS.get(k,k)} {v}')
        except MemoryError:raise
        except Exception:pass
    return ' '.join(p),'メタデータ解析済み'
def extract(path,ext,maxb,opener=open,*,_isolated=False):
    if secret(path):return '', SECRET_STATE
    if is_cloud_placeholder(path):return '','オンライン専用・本文未解析'
    from registration import ReadMeter
    meter=getattr(opener,'__self__',None)
    if not _isolated and isinstance(meter,ReadMeter) and ext in (OOXML_EXT|PDF_EXT|IMAGE_EXT)-{'.heic'}:
        if os.path.getsize(path)>maxb:return '', 'サイズ上限により本文未解析'
        from parser_isolation import run_parser
        return run_parser(path,ext,maxb,meter)
    try:
        if ext in TEXT_EXT:return read_text(path,maxb,opener)
        if ext in OOXML_EXT:return read_ooxml(path,ext,maxb,opener)
        if ext in PDF_EXT:return read_pdf(path,maxb,opener)
        if ext=='.heic':return '', '基本情報のみ：HEIC'
        if ext in IMAGE_EXT:
            if os.path.getsize(path)>maxb:return '', 'サイズ上限により本文未解析'
            return read_image(path,opener)
        return '','基本情報のみ'
    except (MemoryError,sqlite3.Error,ResourceError):raise
    except OSError as exc:
        # Pillow's format errors are OSError subclasses; real I/O failures must propagate.
        if ext in IMAGE_EXT and (type(exc).__name__=='UnidentifiedImageError' or (type(exc) is OSError and exc.errno is None and getattr(exc,'winerror',None) is None and str(exc).lower().startswith(('cannot identify image','image file is truncated','broken data stream','unsupported bmp')))):
            return '', '解析制限：画像形式非対応または破損'
        raise
    except ParseLimit as exc:return '', '解析制限：'+str(exc)
    except Exception as exc:
        if isinstance(exc,zipfile.BadZipFile):return '', '解析制限：Office ZIP形式異常'
        if type(exc).__name__ in {'DecompressionBombError','DecompressionBombWarning'}:return '', '解析制限：画像画素数上限'
        if type(exc).__name__=='DependencyError':return '', '解析制限：PDF依存ライブラリ不足'
        if isinstance(exc,(ET.ParseError,DefusedXmlException,ParseError)) or type(exc).__module__.startswith('pypdf'):
            return '', '解析制限：'+type(exc).__name__
        raise ParseError(describe(exc)) from exc
class Database:
    def __init__(self,path):self.path=Path(path);self.init()
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=30);c.row_factory=sqlite3.Row;c.create_function("norm",1,norm_text,deterministic=True);c.create_function("normpath",1,norm_path,deterministic=True);c.create_function("unpack_body",1,unpack_body,deterministic=True)
        for q in ('PRAGMA foreign_keys=ON','PRAGMA synchronous=NORMAL','PRAGMA temp_store=MEMORY','PRAGMA cache_size=-16384','PRAGMA busy_timeout=30000'):c.execute(q)
        try:
            with c: yield c
        finally: c.close()
    def init(self):
        with self.connect() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript('''CREATE TABLE IF NOT EXISTS search_roots(id INTEGER PRIMARY KEY,display_name TEXT NOT NULL,root_path TEXT NOT NULL,normalized_path TEXT NOT NULL UNIQUE,root_type TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,include_subfolders INTEGER NOT NULL DEFAULT 1,connection_state TEXT NOT NULL DEFAULT '未確認',last_scan TEXT);
CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY,parent_path TEXT NOT NULL,prefix TEXT NOT NULL,UNIQUE(parent_path,prefix));
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,root_id INTEGER NOT NULL REFERENCES search_roots(id) ON DELETE CASCADE,filename TEXT NOT NULL,folder_id INTEGER NOT NULL REFERENCES folders(id),normalized_path TEXT NOT NULL UNIQUE,extension TEXT,modified REAL,size INTEGER,name_search TEXT NOT NULL,access_state TEXT NOT NULL DEFAULT '利用可能',last_seen_scan TEXT,content_search BLOB NOT NULL DEFAULT '',parse_state TEXT NOT NULL DEFAULT '未解析');
CREATE INDEX IF NOT EXISTS idx_files_folder ON files(folder_id);CREATE INDEX IF NOT EXISTS idx_files_root ON files(root_id);CREATE INDEX IF NOT EXISTS idx_files_modified ON files(modified DESC);CREATE INDEX IF NOT EXISTS idx_files_extension ON files(extension);CREATE INDEX IF NOT EXISTS idx_files_state ON files(access_state);

CREATE TABLE IF NOT EXISTS app_settings(key TEXT PRIMARY KEY,value TEXT);CREATE TABLE IF NOT EXISTS scan_errors(id INTEGER PRIMARY KEY,root_id INTEGER,file_path TEXT,error_text TEXT,occurred_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scan_history(id INTEGER PRIMARY KEY,started_at TEXT NOT NULL,finished_at TEXT,status TEXT NOT NULL,checked_files INTEGER NOT NULL DEFAULT 0,error_count INTEGER NOT NULL DEFAULT 0,duration_seconds REAL NOT NULL DEFAULT 0);''')
            c.execute("CREATE VIEW IF NOT EXISTS file_content AS SELECT f.id,f.root_id,f.filename,d.parent_path,d.prefix||f.filename AS full_path,f.normalized_path,f.extension,f.modified,f.size,f.name_search,norm(d.prefix||f.filename) AS path_search,f.access_state,f.last_seen_scan,unpack_body(f.content_search) AS content_search,f.parse_state FROM files f JOIN folders d ON d.id=f.folder_id")
            try:
                c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS file_fts USING fts5(name_search,path_search,content_search,content='file_content',content_rowid='id',tokenize='trigram',detail=none,columnsize=0)")
                c.executescript("""CREATE TRIGGER IF NOT EXISTS fts_ai AFTER INSERT ON files BEGIN INSERT INTO file_fts(rowid,name_search,path_search,content_search) SELECT id,name_search,path_search,content_search FROM file_content WHERE id=new.id; END;
CREATE TRIGGER IF NOT EXISTS fts_ad AFTER DELETE ON files BEGIN INSERT INTO file_fts(file_fts,rowid,name_search,path_search,content_search) SELECT 'delete',old.id,old.name_search,norm(prefix||old.filename),unpack_body(old.content_search) FROM folders WHERE id=old.folder_id; END;
CREATE TRIGGER IF NOT EXISTS fts_au AFTER UPDATE OF name_search,filename,folder_id,content_search ON files WHEN old.name_search IS NOT new.name_search OR old.filename IS NOT new.filename OR old.folder_id IS NOT new.folder_id OR old.content_search IS NOT new.content_search BEGIN INSERT INTO file_fts(file_fts,rowid,name_search,path_search,content_search) SELECT 'delete',old.id,old.name_search,norm(prefix||old.filename),unpack_body(old.content_search) FROM folders WHERE id=old.folder_id; INSERT INTO file_fts(rowid,name_search,path_search,content_search) SELECT id,name_search,path_search,content_search FROM file_content WHERE id=new.id; END;""")
                self.fts=True
            except sqlite3.OperationalError:
                if c.execute("SELECT 1 FROM sqlite_master WHERE name='file_fts'").fetchone():raise
                self.fts=False
            if "index_mode" not in {r[1] for r in c.execute('PRAGMA table_info(search_roots)')}:c.execute("ALTER TABLE search_roots ADD COLUMN index_mode TEXT NOT NULL DEFAULT 'full'")
            if "index_groups" not in {r[1] for r in c.execute('PRAGMA table_info(search_roots)')}:c.execute("ALTER TABLE search_roots ADD COLUMN index_groups TEXT NOT NULL DEFAULT ''")
            if "speed_mode" not in {r[1] for r in c.execute("PRAGMA table_info(search_roots)")}:c.execute("ALTER TABLE search_roots ADD COLUMN speed_mode TEXT NOT NULL DEFAULT 'auto'")
            init_queue(c);init_maintenance(c)
            # Old discovery queues were built with the extension allowlist. Restart discovery once,
            # keeping all previously committed file records and delta/existence history.
            if not c.execute("SELECT 1 FROM app_settings WHERE key='all_file_index_v1'").fetchone():
                c.execute('DELETE FROM scan_sessions')
                c.execute("INSERT INTO app_settings VALUES('all_file_index_v1','1')")
    def get(self,k,d=None):
        with self.connect() as c:r=c.execute('SELECT value FROM app_settings WHERE key=?',(k,)).fetchone();return r['value'] if r else d
    def geti(self,k,d):
        try:return int(self.get(k,str(d)))
        except:return d
    def set(self,d):
        with self.connect() as c:c.executemany('INSERT INTO app_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',list(d.items()))
    def cleanup_stale_temp(self):
        temp=self.path.with_name('FileSearch_v1_9_backup.tmp')
        if temp.exists():
            try:temp.unlink()
            except OSError:pass
    def defaults(self):
        # Initialize once per DB, preserving manually configured or deleted roots.
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT 1 FROM app_settings WHERE key='default_roots_initialized'").fetchone():return
            if not c.execute('SELECT 1 FROM search_roots LIMIT 1').fetchone():
                user=str(Path.home())
                if not os.path.isabs(user) or not os.path.isdir(user):
                    raise RuntimeError('起動ユーザーのプロファイルフォルダを確認できません。')
                c.execute('INSERT INTO search_roots(display_name,root_path,normalized_path,root_type,connection_state) VALUES(?,?,?,?,?)',('ユーザーフォルダ',user,norm_path(user),classify(user),'正常'))
            c.execute("INSERT INTO app_settings(key,value) VALUES('default_roots_initialized','1')")
    def roots(self):
        with self.connect() as c:return c.execute('SELECT * FROM search_roots ORDER BY id').fetchall()
    def add_root(self,p):
        t=classify(p)
        with self.connect() as c:c.execute('INSERT INTO search_roots(display_name,root_path,normalized_path,root_type,connection_state) VALUES(?,?,?,?,?)',(Path(p).name or p,p,norm_path(p),t,'正常' if os.path.exists(p) else '未接続'))
    def refresh_drive_types(self):
        updates=[(classify(r["root_path"]),r["id"]) for r in self.roots()]
        with self.connect() as c:c.executemany("UPDATE search_roots SET root_type=? WHERE id=?",updates)
    def set_root_speed(self,i,mode):
        if mode not in LABELS:raise ValueError(mode)
        with self.connect() as c:c.execute("UPDATE search_roots SET speed_mode=? WHERE id=?",(mode,i))
    def set_root_mode(self,i,mode,groups=()):
        if mode not in ('full','metadata','selected'):raise ValueError(mode)
        groups=set(groups)
        if mode=='selected' and (not groups or not groups<=set(GROUPS)|{'その他'}):raise ValueError('分類を指定してください')
        with self.connect() as c:
            c.execute('UPDATE search_roots SET index_mode=?,index_groups=? WHERE id=?',(mode,','.join(sorted(groups)),i))
            # Remove text from the live index immediately; no secure erase of old pages/backups.
            self._apply_index_policy(c)
            c.execute('DELETE FROM scan_sessions WHERE root_id=?',(i,))
    def set_index_options(self,hidden,system,groups):
        groups=set(groups)
        if not groups<=set(PARSE_GROUPS):raise ValueError('本文分類が不正です')
        with self.connect() as c:
            c.executemany('INSERT INTO app_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', [('index_hidden',str(int(hidden))),('index_system',str(int(system))),('parse_groups',','.join(sorted(groups)))])
            self._apply_index_policy(c)
            c.execute('DELETE FROM scan_sessions')
    def _apply_index_policy(self,c):
        from file_types import policy_state,group
        row=c.execute("SELECT value FROM app_settings WHERE key='parse_groups'").fetchone();groups=set(row[0].split(',')) if row else DEFAULT_PARSE
        c.create_function('index_policy',3,lambda p,e,m:policy_state(p,e,m,groups),deterministic=True)
        c.create_function('type_group',1,group,deterministic=True)
        c.execute("DELETE FROM files WHERE root_id IN (SELECT id FROM search_roots WHERE index_mode='selected') AND instr(','||(SELECT index_groups FROM search_roots WHERE id=files.root_id)||',',','||type_group(extension)||',')=0")
        c.execute("""UPDATE files SET content_search='',parse_state=index_policy(normalized_path,extension,(SELECT index_mode FROM search_roots WHERE id=files.root_id)) WHERE index_policy(normalized_path,extension,(SELECT index_mode FROM search_roots WHERE id=files.root_id)) IS NOT NULL AND (content_search<>'' OR parse_state<>index_policy(normalized_path,extension,(SELECT index_mode FROM search_roots WHERE id=files.root_id)))""")
        # Start a fresh delta cycle so unchanged files can be parsed after re-enabling.
        c.execute("DELETE FROM maintenance_cursor WHERE mode='delta'")
    def type_summary(self):
        from collections import defaultdict
        result=defaultdict(lambda:[0,0])
        with self.connect() as c:
            for ext,count,body in c.execute('SELECT extension,count(*),sum(length(CAST(content_search AS BLOB))) FROM files GROUP BY extension'):
                r=result[group(ext)];r[0]+=count;r[1]+=body or 0
        return dict(result)
    def toggle(self,i):
        with self.connect() as c:c.execute('UPDATE search_roots SET enabled=1-enabled WHERE id=?',(i,))
    def delete(self,i):
        with self.connect() as c:c.execute('DELETE FROM search_roots WHERE id=?',(i,))
    def backup(self):
        b=self.path.with_name('FileSearch_v1_9_backup.db')
        # Exclusive, unpredictable temporary file; keep previous backup until success.
        fd,name=tempfile.mkstemp(prefix='FileSearch_backup_',suffix='.tmp',dir=self.path.parent)
        os.close(fd);tmp=Path(name)
        try:
            t=sqlite3.connect(tmp)
            try:
                with self.connect() as s:s.backup(t);t.commit()
            finally:t.close()
            os.replace(tmp,b);return b
        finally:
            if tmp.exists():tmp.unlink()

    def integrity(self):
        with self.connect() as c:return c.execute('PRAGMA quick_check').fetchone()[0]
    def error_count(self):
        with self.connect() as c:return c.execute('SELECT COUNT(*) FROM scan_errors').fetchone()[0]
    def errors(self):
        with self.connect() as c:return c.execute("SELECT e.*,COALESCE(r.display_name,'削除済みルート') root_name FROM scan_errors e LEFT JOIN search_roots r ON r.id=e.root_id ORDER BY e.id DESC LIMIT 300").fetchall()
    def search(self,q,limit=500,offset=0,filters=None,cancel=None,with_total=False):
        filters=filters or {}
        # Preserve backslashes in Windows paths and allow quoted field values.
        tok=[] if filters.get("regex") else re.findall(r'(?:[^\s"]|"[^"]*")+',q)
        pos=[];neg=[];ext=[];paths=[];names=[];roots=[];xroots=[]
        for raw in tok:
            v=norm_text(raw.replace('"',''))
            for prefix,dest in [('-root:',xroots),('root:',roots),('ext:',ext),('path:',paths),('name:',names),('-',neg)]:
                if v.startswith(prefix) and len(v)>len(prefix):
                    dest.append(v[len(prefix):].lstrip('.') if prefix=='ext:' else v[len(prefix):]);break
            else:
                if v:pos.append(v)
        cl=['r.enabled=1'];pa=[]
        # A three-digit ASCII token is an exact trigram in the union of indexed fields.
        # FTS is still checked below. Other terms retain exact substring verification.
        exact_numeric = self.fts and len(pos)==1 and re.fullmatch(r'[0-9]{3}',pos[0]) is not None
        for v in pos:
            if exact_numeric:continue
            cl.append('(instr(f.name_search,?)>0 OR instr(f.path_search,?)>0 OR instr(f.content_search,?)>0)');pa += [v]*3
        for v in neg:
            cl.append('NOT(instr(f.name_search,?)>0 OR instr(f.path_search,?)>0 OR instr(f.content_search,?)>0)');pa += [v]*3
        if ext:cl.append('f.extension IN ('+','.join('?'*len(ext))+')');pa += ['.'+v for v in ext]
        for values,field,negative in [(paths,'f.path_search',False),(names,'f.name_search',False),(roots,'norm(r.display_name)',False),(xroots,'norm(r.display_name)',True)]:
            for v in values:cl.append(f'instr({field},?)'+('=0' if negative else '>0'));pa.append(v)
        for v in pos+paths+names:
            if self.fts and len(v)>=3:
                # detail=none indexes the union of all columns, verify actual field above.
                tris=sorted(set(v[i:i+3] for i in range(len(v)-2)));cl.append('f.id IN (SELECT rowid FROM file_fts WHERE file_fts MATCH ?)');pa.append(' AND '.join('"'+t.replace('"','""')+'"' for t in tris[:24]))
        tv=filters.get('type','すべて');rv=filters.get('root','すべて');sv=filters.get('state','すべて');mv=filters.get('match','すべて')
        imgs=sorted(IMAGE_EXT)
        if tv=='その他':
            known=sorted(set().union(*GROUPS.values()));cl.append("coalesce(f.extension,'') NOT IN ("+','.join('?'*len(known))+')');pa+=known
        elif tv in GROUPS:
            values=sorted(GROUPS[tv]);cl.append('f.extension IN ('+','.join('?'*len(values))+')');pa+=values
        elif tv!='すべて':cl.append("coalesce(f.extension,'')=?");pa.append('' if tv=='拡張子なし' else '.'+tv.lower().lstrip('.'))
        extension_filter=filters.get('extension')
        extension=extension_filter.strip().lower().lstrip('.') if extension_filter is not None else ''
        if extension:
            cl.append('f.extension=?');pa.append('.'+extension)
        elif extension_filter is not None:
            cl.append("(f.extension IS NULL OR f.extension='')")
        if filters.get('folder_scope'):
            scope=norm_path(filters['folder_scope'])
            prefix=scope.rstrip(os.sep)+os.sep
            if filters.get('recursive',True):
                cl.append('substr(f.normalized_path,1,?)=?');pa.extend([len(prefix),prefix])
            else:
                cl.append('normpath(f.parent_path)=?');pa.append(scope)
        if filters.get('root_type') in (LOCAL,NETWORK,CLOUD,UNKNOWN):cl.append('r.root_type=?');pa.append(filters['root_type'])
        if filters.get('root_id') is not None:cl.append('r.id=?');pa.append(filters['root_id'])
        elif rv!='すべて':cl.append('r.display_name=?');pa.append(rv)
        if sv!='すべて':cl.append("(CASE WHEN r.connection_state!='正常' THEN 'オフライン' ELSE f.access_state END)=?");pa.append(sv)
        for key,op in [('from','>='),('to','<')]:
            if filters.get(key) is not None:cl.append('f.modified'+op+'?');pa.append(filters[key])
        if filters.get('regex'):
            from regex_search import RegexMatcher, RegexError
            matcher=RegexMatcher(q,cancel)
            # A row without a stored body cannot match a body-only filter.
            if mv in ('本文', '画像情報'):
                cl.append("f.content_search!='' AND f.content_search!=X''")
            base='SELECT f.id,f.filename,d.parent_path,d.prefix||f.filename AS full_path,f.modified,f.extension,f.access_state,f.name_search,r.display_name,r.connection_state,f.content_search FROM files f JOIN folders d ON d.id=f.folder_id JOIN search_roots r ON r.id=f.root_id WHERE '+' AND '.join(cl).replace('f.parent_path','d.parent_path')
            order={'関連度':'rank, modified DESC','更新日時':'modified DESC','ファイル名':'name_search','場所':'parent_path COLLATE NOCASE','種類':'extension','一致箇所':'match'}.get(filters.get('sort','関連度'),'rank, modified DESC')
            with self.connect() as c:
                matcher.budget()
                c.execute('PRAGMA temp_store=FILE')
                c.execute('BEGIN')
                c.execute('CREATE TEMP TABLE regex_hits(id,filename,parent_path,full_path,modified,extension,access_state,name_search,path_search,display_name,connection_state,match,rank)')
                batch=[]
                for r in c.execute(base,pa):
                    path_search=None
                    if matcher.matches(r['name_search']):
                        match,rank='ファイル名',0
                    elif mv=='ファイル名':
                        continue
                    else:
                        path_search=norm_text(r['full_path'])
                        if matcher.matches(path_search):
                            match,rank='パス',1
                        elif mv=='パス':
                            continue
                        elif r['content_search'] and matcher.matches(unpack_body(r['content_search'])):
                            match,rank=('画像情報' if r['extension'] in IMAGE_EXT else '本文'),2
                        else:
                            continue
                    if mv!='すべて' and mv!=match:
                        continue
                    if path_search is None:
                        path_search=norm_text(r['full_path'])
                    fields=tuple(r)
                    batch.append(fields[:8]+(path_search,)+fields[8:-1]+(match,rank))
                    if len(batch)>=500:
                        c.executemany('INSERT INTO regex_hits VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',batch);batch.clear()
                if batch:c.executemany('INSERT INTO regex_hits VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',batch)
                matcher.budget()
                total=c.execute('SELECT count(*) FROM regex_hits').fetchone()[0]
                rows=c.execute('SELECT * FROM regex_hits ORDER BY '+order+',id LIMIT ? OFFSET ?',(limit,offset)).fetchall()
                return (rows,total) if with_total else rows
        # All positive terms in a single field means a match in that field.
        def all_in(field,terms):return '('+' AND '.join('instr('+field+',?)>0' for _ in terms)+')' if terms else '0'
        nt=pos or names;pt=pos or paths
        match="CASE WHEN "+all_in('f.name_search',nt)+" THEN 'ファイル名' WHEN "+all_in('f.path_search',pt)+" THEN 'パス' WHEN "+('1' if exact_numeric else all_in('f.content_search',pos))+" THEN CASE WHEN f.extension IN ("+','.join("'"+x+"'" for x in imgs)+") THEN '画像情報' ELSE '本文' END ELSE '複合一致' END"
        if not q.strip():match="'条件一致'";nt=[];pt=[]
        rank=' '.join(pos)
        source=' FROM file_content f JOIN search_roots r ON r.id=f.root_id WHERE '+' AND '.join(cl)
        columns='f.id,f.filename,f.parent_path,f.full_path,f.modified,f.extension,f.access_state,f.name_search,f.path_search,r.display_name,r.connection_state,'+match+' AS match,CASE WHEN f.name_search=? THEN 0 WHEN instr(f.name_search,?)=1 THEN 1 ELSE 2 END AS rank'
        column_args=nt+pt+([] if exact_numeric else pos)+[rank,rank]
        args=column_args+pa
        outer='SELECT * FROM (SELECT '+columns+source+') AS results'
        if mv!='すべて':outer+=' WHERE match=?';args.append(mv)
        order={'関連度':'rank, modified DESC','更新日時':'modified DESC','ファイル名':'name_search','場所':'parent_path COLLATE NOCASE','種類':'extension','一致箇所':'match'}.get(filters.get('sort','関連度'),'rank, modified DESC')
        with self.connect() as c:
            # Materialized search results may be large; allow SQLite to spill to disk.
            c.execute('PRAGMA temp_store=FILE')
            c.create_function('norm',1,norm_text,deterministic=True)
            if cancel:c.set_progress_handler(lambda: int(cancel.is_set()),1000)
            c.execute('BEGIN')
            if extension and not q.strip() and mv=='すべて' and order=='modified DESC':
                # Page by ID and timestamp before expanding paths and the result columns.
                page_sql='WITH page AS MATERIALIZED (SELECT f.id'+source+' ORDER BY f.modified DESC, f.id LIMIT ? OFFSET ?) '
                page_sql+='SELECT '+columns+' FROM page CROSS JOIN file_content f ON f.id=page.id JOIN search_roots r ON r.id=f.root_id ORDER BY f.modified DESC, f.id'
                total=c.execute('SELECT count(*)'+source,pa).fetchone()[0] if with_total else None
                rows=c.execute(page_sql,pa+[limit,offset]+column_args).fetchall()
                return (rows,total) if with_total else rows
            if not with_total:
                return c.execute(outer+' ORDER BY '+order+', id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            if extension and not q.strip() and mv=='すべて':
                # Count and page share a read snapshot and can use the extension index.
                # Broad filters keep one materialized scan instead of reading twice.
                total=c.execute('SELECT count(*)'+source,pa).fetchone()[0]
                rows=c.execute(outer+' ORDER BY '+order+', id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
                return rows,total
            # One evaluation of the search, with a narrow materialized result set.
            # A separate count on the temporary table is cheap even for an empty page.
            c.execute('CREATE TEMP TABLE search_hits AS '+outer,args)
            total=c.execute('SELECT count(*) FROM search_hits').fetchone()[0]
            rows=c.execute('SELECT * FROM search_hits ORDER BY '+order+', id LIMIT ? OFFSET ?',[limit,offset]).fetchall()
            return rows,total
    def diagnostics(self):
        with self.connect() as c:
            files=c.execute('SELECT COUNT(*) FROM files').fetchone()[0];folders=c.execute('SELECT COUNT(*) FROM folders').fetchone()[0];free=c.execute('PRAGMA freelist_count').fetchone()[0]*c.execute('PRAGMA page_size').fetchone()[0];errors=c.execute('SELECT COUNT(*) FROM scan_errors').fetchone()[0];history=c.execute('SELECT * FROM scan_history ORDER BY id DESC LIMIT 1').fetchone()
        sizes={}
        for label,path in [('db',self.path),('wal',Path(str(self.path)+'-wal')),('shm',Path(str(self.path)+'-shm'))]:sizes[label]=path.stat().st_size if path.exists() else 0
        return {'files':files,'folders':folders,'free':free,'errors':errors,'history':history,'sizes':sizes}
    def optimize(self):
        with self.connect() as c:c.execute('DELETE FROM folders WHERE NOT EXISTS (SELECT 1 FROM files WHERE folder_id=folders.id)');c.commit();c.execute('PRAGMA optimize');c.execute('PRAGMA wal_checkpoint(PASSIVE)')
    def compact(self):
        with self.connect() as c:
            if self.fts:c.execute("INSERT INTO file_fts(file_fts) VALUES('optimize')")
            c.commit();c.execute('PRAGMA wal_checkpoint(TRUNCATE)');c.execute('VACUUM');c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
