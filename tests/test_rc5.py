"""All-file registration and policy regression tests using synthetic files only."""
import os, stat, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.file_types import GROUPS, EXT_GROUP, DEFAULT_PARSE, group, eligible, secret, MODE_STATE, SECRET_STATE
from filesearch_explorer.registration import run_scan, run_maintenance, retry_file
from filesearch_explorer.preview_core import load_preview

class AllFileIndex(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name);self.root=self.base/'fixtures';self.root.mkdir();self.db=Database(self.base/'index.db');self.db.add_root(str(self.root));self.rid=self.db.roots()[0]['id'];self.stop=threading.Event();self.pause=threading.Event()
    def write(self,name,body='needleunique'):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8');return p
    def scan(self,**kw):run_scan(self.db,self.stop,self.pause,lambda _:None,minutes=0,mbps=0,**kw)
    def delta(self):run_maintenance(self.db,self.stop,self.pause,lambda _:None,'delta',minutes=0,mbps=0)
    def hits(self,q='',**f):return self.db.search(q,filters=f,with_total=True)[1]
    def rows(self):
        with self.db.connect() as c:return dict(c.execute('SELECT filename,parse_state FROM files'))
    def assert_fts(self):
        with self.db.connect() as c:c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
    def test_all_files_and_filters(self):
        names=['a.step','a.stl','a.zip','a.exe','a.dll','a.mp4','a.mp3','a.unknown','README','a.py','a.json','a.ps1','a.ini']
        for n in names:self.write(n)
        self.scan();self.assertEqual(set(self.rows()),set(names));self.assertEqual(self.hits('needleunique'),3)
        for kind in ('CAD・CAM','3Dモデル','圧縮','プログラム','システム','動画','音声','開発言語','データ','スクリプト','設定'):self.assertEqual(self.hits(type=kind),1,kind)
        self.assertEqual(self.db.search('',filters={'type':'CAD・CAM'})[0]['match'],'条件一致');self.assertEqual(self.hits(type='その他'),2);self.assertEqual(self.hits(type='拡張子なし'),1)
        self.assertEqual(self.hits(extension='.STEP'),1);self.assertEqual(self.hits('.*',regex=True,extension='step'),1)
        self.assertEqual(self.hits('^$',regex=True,match='本文'),0);self.assertEqual(self.hits('name:a.step'),1);self.assertEqual(sum(v[0] for v in self.db.type_summary().values()),len(names));self.assert_fts()
    def test_binary_and_metadata_never_parse(self):
        for n in ('a.step','a.zip','a.exe','a.sys','a.mp4','a.mp3','noext','a.unknown'):self.write(n)
        with patch('filesearch_explorer.FileSearch_v1_9.extract',side_effect=AssertionError('binary parse forbidden')):self.scan()
        self.db.set_root_mode(self.rid,'metadata');p=self.write('a.py');self.write('a.pdf');self.write('a.xlsx')
        with patch('filesearch_explorer.FileSearch_v1_9.extract',side_effect=AssertionError('metadata parse forbidden')):
            self.scan();p.write_text('updated body');self.delta();retry_file(self.db,self.stop,lambda _:None,self.rid,str(p),mbps=0)
        self.assertEqual(len(self.rows()),11);self.assertEqual(self.hits('needleunique'),0);self.assertEqual(load_preview(self.db,str(p))['opening'],'');self.assert_fts()

    def test_filter_only_pages_keep_total_and_legacy_blank_extensions(self):
        for name in ('a.dll', 'b.dll', 'README', 'LICENSE'):
            self.write(name)
        self.scan()
        with self.db.connect() as c:
            c.execute("UPDATE files SET extension=NULL WHERE filename='README'")
        for extension, expected in (('.DLL', ['a.dll', 'b.dll']), ('', ['LICENSE', 'README'])):
            filters = {'extension': extension, 'sort': 'ファイル名'}
            for offset in range(3):
                rows, total = self.db.search('', 1, offset, filters, with_total=True)
                self.assertEqual(total, 2)
                self.assertEqual([row['filename'] for row in rows], expected[offset:offset+1])
                self.assertTrue(all(row['match'] == '条件一致' for row in rows))

    def test_modified_paging_preserves_ties_totals_and_scope(self):
        for name in ('sub/a.dll', 'sub/b.dll', 'sub/c.dll', 'sub/d.txt', 'outside.dll'):
            self.write(name)
        self.scan()
        with self.db.connect() as c:
            c.execute("UPDATE files SET modified=1")
            c.execute("UPDATE files SET modified=2 WHERE filename='c.dll'")
            expected = [row[0] for row in c.execute(
                "SELECT filename FROM files WHERE filename IN ('a.dll','b.dll','c.dll') "
                "ORDER BY modified DESC, id"
            )]
        filters = {'extension': 'dll', 'sort': '更新日時',
                   'folder_scope': str(self.root / 'sub'), 'recursive': False}
        for offset in (0, 1, 3):
            rows, total = self.db.search('', 2, offset, filters, with_total=True)
            self.assertEqual(total, 3)
            self.assertEqual([row['filename'] for row in rows], expected[offset:offset+2])
            self.assertEqual([tuple(row) for row in rows],
                             [tuple(row) for row in self.db.search('', 2, offset, filters)])
    def test_policy_reenable_without_mtime_change(self):
        p=self.write('a.py');self.scan();self.assertEqual(self.hits('needleunique'),1)
        self.db.set_root_mode(self.rid,'metadata');self.assertEqual(self.hits('needleunique'),0);self.assertEqual(load_preview(self.db,str(p))['opening'],'');self.assertEqual(self.rows()['a.py'],MODE_STATE)
        self.db.set_root_mode(self.rid,'full');self.delta();self.assertEqual(self.hits('needleunique'),1)
        self.db.set_index_options(False,False,DEFAULT_PARSE-{'開発言語'});self.assertEqual(self.hits('needleunique'),0)
        self.db.set_index_options(False,False,DEFAULT_PARSE);self.delta();self.assertEqual(self.hits('needleunique'),1);self.assert_fts()
    def test_selected_and_discovery_resume(self):
        for n in ('x.step','x.zip','x.py','noext'):self.write(n)
        self.scan(maxfiles=1);self.db.set_root_mode(self.rid,'selected',{'CAD・CAM','その他'});self.scan();self.assertEqual(set(self.rows()),{'x.step','noext'})
        self.db.set_root_mode(self.rid,'full');self.scan();self.assertEqual(len(self.rows()),4);self.assert_fts()
    def test_hidden_and_secret(self):
        self.write('.env','secretmarker');self.write('credentials.json','secretmarker');self.write('password.txt','secretmarker');self.write('private.key','secretmarker');self.write('.hidden/sub.py','hiddenneedle');self.write('temp.tmp','tempneedle');self.scan()
        self.assertNotIn('.env',self.rows());self.assertNotIn('sub.py',self.rows());self.assertEqual(self.hits('secretmarker'),0)
        self.db.set_index_options(True,False,DEFAULT_PARSE|{'設定'});self.scan();self.assertEqual(self.rows()['.env'],SECRET_STATE);self.assertEqual(self.rows()['credentials.json'],SECRET_STATE);self.assertEqual(self.hits('secretmarker'),0);self.assertEqual(self.hits('hiddenneedle'),1);self.assertNotIn('temp.tmp',self.rows());self.assert_fts()
    def test_self_db_excluded(self):
        db=Database(self.root/'index.db');db.add_root(str(self.root));(self.root/'index.db.scanlock').write_text('x');(self.root/'FileSearch_v1_9_backup.db').write_text('x');(self.root/'ordinary.sqlite').write_text('x');self.write('normal.txt')
        run_scan(db,self.stop,self.pause,lambda _:None,minutes=0,mbps=0)
        with db.connect() as c:self.assertEqual({r[0] for r in c.execute('SELECT filename FROM files')},{'ordinary.sqlite','normal.txt'})
    def test_additive_migration(self):
        self.write('existing.txt');self.scan()
        with self.db.connect() as c:
            c.execute('ALTER TABLE search_roots DROP COLUMN index_mode');c.execute('ALTER TABLE search_roots DROP COLUMN index_groups');c.execute("DELETE FROM app_settings WHERE key='all_file_index_v1'")
            c.execute("INSERT INTO scan_sessions(root_id,token) VALUES(?,?)",(self.rid,'old'))
            c.execute("INSERT INTO scan_tasks(root_id,path,kind) VALUES(?,?,?)",(self.rid,str(self.root/'existing.txt'),1))
        self.db=Database(self.db.path);self.assertEqual(self.db.roots()[0]['index_mode'],'full');
        with self.db.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM scan_tasks').fetchone()[0],0)
        self.assertEqual(self.hits('needleunique'),1);self.write('new.cad');self.scan();self.assertEqual(len(self.rows()),2);self.assert_fts()
    def test_system_and_reparse_flags(self):
        path=self.root/'x.sys'
        for flags,h,s,expected in [(0,False,False,True),(4,False,False,False),(4,False,True,True),(2,False,True,False),(6,True,True,True),(0x400,True,True,False)]:
            self.assertEqual(eligible(path,SimpleNamespace(st_mode=stat.S_IFREG,st_file_attributes=flags,st_reparse_tag=0xa000000c),self.db.path,h,s),expected)
        self.assertEqual(sum(map(len,GROUPS.values())),len(EXT_GROUP));self.assertEqual(group('.ASM'),'CAD・CAM');self.assertEqual(group('.ts'),'開発言語')
        if os.name=='nt':
            import ctypes
            from ctypes import wintypes
            set_attrs=ctypes.WinDLL('kernel32',use_last_error=True).SetFileAttributesW;set_attrs.argtypes=[wintypes.LPCWSTR,wintypes.DWORD];set_attrs.restype=wintypes.BOOL
            sysfile=self.write('system.dll');hiddenfile=self.write('hidden.dll')
            try:
                self.assertTrue(set_attrs(str(sysfile),4));self.assertTrue(set_attrs(str(hiddenfile),2));self.scan();self.assertEqual(self.rows(),{})
                self.db.set_index_options(False,True,DEFAULT_PARSE);self.scan();self.assertEqual(set(self.rows()),{'system.dll'})
                self.db.set_index_options(True,True,DEFAULT_PARSE);self.scan();self.assertEqual(set(self.rows()),{'system.dll','hidden.dll'})
            finally:
                set_attrs(str(sysfile),128);set_attrs(str(hiddenfile),128)
