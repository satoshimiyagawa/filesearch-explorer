import os, stat, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from filesearch_explorer import FileSearch_v1_9 as app
from filesearch_explorer.scan_policy import cloud_tag,dir_reason,placeholder,within
from filesearch_explorer.registration import run_scan,run_maintenance
from scripts.audit_folder import audit

class CloudTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name);self.root=self.p/'OneDrive';self.root.mkdir();self.db=app.Database(self.p/'db.sqlite');self.db.add_root(str(self.root));self.stop=threading.Event();self.pause=threading.Event();self.events=[]
    def tearDown(self):self.tmp.cleanup()
    def scan(self,**kw):return run_scan(self.db,self.stop,self.pause,self.events.append,minutes=0,mbps=0,**kw)
    def test_tags(self):
        for i in range(16):
            tag=0x9000001a|(i<<12);self.assertTrue(cloud_tag(tag));self.assertIsNone(dir_reason(str(self.root/'a'),SimpleNamespace(st_mode=stat.S_IFDIR,st_reparse_tag=tag,st_file_attributes=0x400),set()))
        for tag in (0xa0000003,0xa000000c,0x80000000,0):
            self.assertIsNotNone(dir_reason(str(self.root/'a'),SimpleNamespace(st_mode=stat.S_IFDIR,st_reparse_tag=tag,st_file_attributes=0x400),set()))
    def test_cloud_temp_and_exclusion(self):
        (self.root/'Temp').mkdir();(self.root/'Temp'/'needle.txt').write_text('needle');(self.root/'.git').mkdir();(self.root/'.git'/'hidden.txt').write_text('hidden')
        self.scan()
        self.assertEqual(self.db.search('needle',100,with_total=True)[1],1)
        with self.db.connect() as c:self.assertEqual(c.execute('select count(*) from scan_skips').fetchone()[0],1)
    def test_link_loop(self):
        (self.root/'needle.txt').write_text('needle')
        link=self.root/'loop'
        if os.name=='nt':
            # Directory junctions do not require SeCreateSymbolicLinkPrivilege.
            import _winapi
            try:
                _winapi.CreateJunction(str(self.root), str(link))
            except PermissionError as error:
                if os.environ.get('GITHUB_ACTIONS') == 'true':
                    raise
                self.skipTest(f'This environment does not permit creating a junction: {error}')
        else:
            os.symlink(self.root,link,target_is_directory=True)
        try:
            self.scan()
            self.assertEqual(self.db.search('needle',100,with_total=True)[1],1)
            with self.db.connect() as c:self.assertEqual(c.execute('select count(*) from scan_skips').fetchone()[0],1)
        finally:
            if os.name=='nt':os.rmdir(link)
            else:link.unlink()
    def test_placeholder_and_hydration(self):
        p=self.root/'cloud.txt';p.write_text('hydrated needle')
        with patch.object(app,'is_cloud_placeholder',return_value=True):self.scan()
        with self.db.connect() as c:self.assertTrue(c.execute('select parse_state from files').fetchone()[0].startswith('オンライン専用'))
        self.assertEqual(self.db.search('hydrated',100,with_total=True)[1],0)
        run_maintenance(self.db,self.stop,self.pause,self.events.append,'delta',minutes=0,mbps=0)
        self.assertEqual(self.db.search('hydrated',100,with_total=True)[1],1)
    def test_scope(self):
        a=self.root/'a';a.mkdir();b=self.root/'b';b.mkdir();(a/'needle.txt').write_text('needle');(b/'outside.txt').write_text('outside');rid=self.db.roots()[0]['id']
        self.scan(scope=(rid,str(a)));self.assertEqual(self.db.search('needle',100,with_total=True)[1],1);self.assertEqual(self.db.search('outside',100,with_total=True)[1],0)
        with self.db.connect() as c:self.assertIsNone(c.execute('select last_scan from search_roots').fetchone()[0])
        self.scan();self.assertEqual(self.db.search('outside',100,with_total=True)[1],1)
    def test_audit(self):
        (self.root/'first.txt').write_text('one');self.scan();(self.root/'second.txt').write_text('two');out=self.p/'audit.csv';counts=audit(self.db.path,self.root,out)
        self.assertEqual(counts['登録済み'],1);self.assertEqual(counts['未登録'],1);self.assertIn('second.txt',out.read_text(encoding='utf-8-sig'))
    def test_placeholder_attributes(self):
        for flag in (0x1000,0x40000,0x400000):self.assertTrue(placeholder(SimpleNamespace(st_file_attributes=flag)))
        self.assertFalse(placeholder(SimpleNamespace(st_file_attributes=0x400)))
