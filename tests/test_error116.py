import os, sqlite3, tempfile, threading, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer import FileSearch_v1_9 as app
from filesearch_explorer import error_support as es
from filesearch_explorer.registration import run_scan, run_maintenance, pending

class ErrorTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);self.root=self.p/'root';self.root.mkdir();self.db=app.Database(self.p/'db');self.db.add_root(str(self.root));self.stop=threading.Event();self.pause=threading.Event()
    def tearDown(self):self.tmp.cleanup()
    def scan(self):return run_scan(self.db,self.stop,self.pause,lambda e:None,minutes=0,mbps=0)
    def write(self,name,text='704'):
        p=self.root/name;p.write_text(text);return p
    def test_bad_office_continues(self):
        self.write('a.txt');self.write('b.xlsx','not zip');self.write('c.txt');self.scan()
        self.assertEqual(self.db.search('704',100,with_total=True)[1],2);self.assertEqual(self.db.error_count(),0);self.assertEqual(self.db.search('name:b.xlsx',100,with_total=True)[1],1);self.assertEqual(self.db.integrity(),'ok')
    def test_delta_keeps_old(self):
        p=self.write('a.txt');self.scan();p.write_text('new content');
        with patch.object(app,'extract',side_effect=es.ParseError('bad')):run_maintenance(self.db,self.stop,self.pause,lambda e:None,'delta',minutes=0,mbps=0)
        self.assertEqual(self.db.search('704',100,with_total=True)[1],1);self.assertEqual(self.db.error_count(),1)
    def test_fatal_keeps_pending(self):
        self.write('a.txt');self.write('b.txt')
        with patch.object(app,'extract',side_effect=MemoryError('simulated')):
            with self.assertRaises(MemoryError):self.scan()
        self.assertEqual(pending(self.db),1);self.scan();self.assertEqual(self.db.search('704',100,with_total=True)[1],2)
    def test_sql_error_not_skipped(self):
        self.write('a.txt')
        with patch.object(app,'extract',side_effect=sqlite3.OperationalError('disk I/O error')):
            with self.assertRaises(sqlite3.OperationalError):self.scan()
        self.assertEqual(pending(self.db),1);self.scan();self.assertEqual(self.db.search('704',100,with_total=True)[1],1)
    def test_limit(self):
        p=self.root/'a.docx'
        with zipfile.ZipFile(p,'w') as z:z.writestr('word/document.xml','<x>704</x>')
        with patch.object(zipfile.ZipFile,'getinfo',return_value=type('Info',(),{'file_size':129*1024**2})()):
            with self.assertRaises(es.ParseLimit):app.read_ooxml(p,'.docx',100000)
    def test_low_space(self):
        self.write('a.txt')
        with patch.object(es.shutil,'disk_usage',return_value=type('Usage',(),{'free':1})()):
            with self.assertRaises(es.ResourceError):self.scan()
        self.assertEqual(self.db.search('704',100,with_total=True)[1],0)
    def test_fatal_log(self):
        es.context(mode='discover',path='test.xlsx',processed=42)
        try:raise RuntimeError('simulated')
        except RuntimeError as e:p=es.fatal_log(self.db.path,e)
        text=Path(p).read_text();self.assertIn('test.xlsx',text);self.assertIn('Traceback',text);self.assertIn('42',text)
    def test_retention(self):
        with self.db.connect() as c:
            for i in range(12):es.record_error(c,1,str(i),ValueError('x'))
            with patch.object(es,'MAX_ERRORS',5):es.prune_errors(c)
        self.assertEqual(self.db.error_count(),5);self.assertEqual(self.db.errors()[0]['file_path'],'11')
    def test_network_resource_classification(self):
        import errno
        self.assertFalse(es.local_failure(OSError(errno.ENOSPC,'full')));self.assertTrue(es.local_failure(PermissionError('denied')));self.assertFalse(es.local_failure(MemoryError()))
    def test_retry_selected(self):
        from filesearch_explorer.registration import retry_file
        p=self.root/'a.xlsx';p.write_text('broken');self.scan();self.assertEqual(self.db.error_count(),0)
        with zipfile.ZipFile(p,'w') as z:z.writestr('xl/sharedStrings.xml','<x>704</x>')
        rid=self.db.roots()[0]['id'];retry_file(self.db,self.stop,lambda e:None,rid,str(p),mbps=0)
        self.assertEqual(self.db.search('704',100,with_total=True)[1],1);self.assertEqual(self.db.integrity(),'ok')
