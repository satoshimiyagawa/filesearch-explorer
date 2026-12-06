import unittest,tempfile,threading,time,ast
from pathlib import Path
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.explorer_core import IndexController
from filesearch_explorer.registration import run_scan

class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name);self.root=self.p/'root';self.root.mkdir();self.file=self.root/'sample.txt';self.file.write_text('needle 704',encoding='utf8');self.db=Database(self.p/'db.sqlite');self.db.add_root(str(self.root));self.rid=self.db.roots()[0]['id'];self.db.set({'auto_backup':'0','scan_mbps':'0','scan_minutes':'0'});self.ctrl=IndexController(self.db)
    def run_mode(self,m):
        self.assertTrue(self.ctrl.start(m));self.ctrl.worker.join(15);self.assertFalse(self.ctrl.busy);events=[]
        while not self.ctrl.events.empty():events.append(self.ctrl.events.get_nowait())
        self.assertFalse(any(e[0]=='f' for e in events),events);return events
    def test_delete_only_db(self):
        self.run_mode('discover');self.assertEqual(self.db.search('704',with_total=True)[1],1)
        with self.db.connect() as c:c.execute("INSERT INTO scan_errors(root_id,file_path,error_text,occurred_at) VALUES(?,?,?,?)",(self.rid,str(self.file),'error','now'))
        self.run_mode(('delete_root',self.rid));self.assertEqual(len(self.db.roots()),0);self.assertEqual(self.db.search('704',with_total=True)[1],0);self.assertEqual(self.db.error_count(),0);self.assertEqual(self.file.read_text(),'needle 704');self.assertEqual(self.db.integrity(),'ok')
    def test_toggle_preserves_data(self):
        self.run_mode('discover');self.ctrl.mutate(lambda:self.db.toggle(self.rid));self.assertEqual(self.db.search('704',with_total=True)[1],0);self.ctrl.mutate(lambda:self.db.toggle(self.rid));self.assertEqual(self.db.search('704',with_total=True)[1],1)
    def test_rescan(self):
        self.run_mode('discover');child=self.root/'child';child.mkdir();(child/'new.txt').write_text('new 704');self.run_mode(('rescan',self.rid,str(child)));self.assertEqual(self.db.search('704',with_total=True)[1],2)
    def test_retry_and_diagnostics(self):
        self.run_mode(('retry',self.rid,str(self.file)));self.assertEqual(self.db.search('704',with_total=True)[1],1);events=self.run_mode('diagnostics');self.assertTrue(any(e[0]=='diagnostics' and e[2]=='ok' for e in events));self.run_mode('backup');self.assertTrue((self.p/'FileSearch_v1_9_backup.db').exists());self.run_mode('compact');self.assertEqual(self.db.integrity(),'ok')
    def test_busy_lock(self):
        self.ctrl.worker=threading.Thread(target=lambda:time.sleep(.15));self.ctrl.worker.start()
        try:
            with self.assertRaises(RuntimeError):self.ctrl.mutate(lambda:self.db.toggle(self.rid))
        finally:self.ctrl.worker.join()
        self.assertEqual(self.db.roots()[0]['enabled'],1)
    def test_browser_no_transfer_imports(self):
        src=(Path(__file__).resolve().parents[1] / 'src/filesearch_explorer/explorer.py').read_text(encoding='utf-8');ast.parse(src);self.assertNotIn('shell_menu.show',src);self.assertNotIn('copy_files',src);self.assertIn('setReadOnly(True)',src);self.assertIn('NoDragDrop',src)
