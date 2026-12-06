import unittest, tempfile, threading
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.registration import run_scan,run_maintenance
class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=Path(self.tmp.name);self.root=p/'root';self.root.mkdir();self.db=Database(p/'db');self.db.add_root(str(self.root));self.stop=threading.Event();self.pause=threading.Event()
        for i in range(5):(self.root/f'{i}.txt').write_text('original 704')
    def tearDown(self):self.tmp.cleanup()
    def scan(self,**kw):return run_scan(self.db,self.stop,self.pause,lambda e:None,minutes=0,mbps=0,**kw)
    def activity(self,mode):
        with self.db.connect() as c:return c.execute('SELECT * FROM root_activity WHERE mode=?',(mode,)).fetchone()
    def test_partial_and_complete(self):
        self.scan(maxfiles=2);r=self.activity('discover');self.assertTrue(r['last_processed']);self.assertIsNone(r['last_completed']);self.scan();self.assertTrue(self.activity('discover')['last_completed'])
        run_maintenance(self.db,self.stop,self.pause,lambda e:None,'delta',minutes=0,mbps=0,maxfiles=2);self.assertIsNone(self.activity('delta')['last_completed'])
        run_maintenance(self.db,self.stop,self.pause,lambda e:None,'delta',minutes=0,mbps=0);self.assertTrue(self.activity('delta')['last_completed'])
    def test_error_keeps_prior_items(self):
        from filesearch_explorer import FileSearch_v1_9 as app
        original=app.extract;n=[0]
        def extract(*args,**kw):
            n[0]+=1
            if n[0]==3:raise OSError('test error')
            return original(*args,**kw)
        with patch.object(app,'extract',extract):self.scan()
        self.assertEqual(self.db.search('704',with_total=True)[1],4);self.assertIsNone(self.activity('discover')['last_completed']);self.assertEqual(self.db.integrity(),'ok')
        self.scan();self.assertEqual(self.db.search('704',with_total=True)[1],5)
    def test_delta_error_preserves_batch(self):
        self.scan()
        for p in self.root.iterdir():p.write_text('changed 888 longer')
        from filesearch_explorer import FileSearch_v1_9 as app
        orig=app.extract;n=[0]
        def extract(*args,**kw):
            n[0]+=1
            if n[0]==3:raise OSError('test error')
            return orig(*args,**kw)
        with patch.object(app,'extract',extract):run_maintenance(self.db,self.stop,self.pause,lambda e:None,'delta',minutes=0,mbps=0)
        self.assertEqual(self.db.search('888',with_total=True)[1],4);self.assertIsNone(self.activity('delta')['last_completed'])
        with self.db.connect() as c:c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
if __name__=='__main__':unittest.main()
