import os, tempfile, threading, unittest, time
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.registration import run_scan,run_maintenance,run_modes,pending
class SplitTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);self.root=self.p/'root';self.root.mkdir();self.db=Database(self.p/'db');self.db.add_root(str(self.root));self.stop=threading.Event();self.pause=threading.Event();self.events=[]
 def tearDown(self):self.tmp.cleanup()
 def write(self,n,txt):
  p=self.root/f'{n}.txt';p.write_text(txt,encoding='utf-8');return p
 def runmode(self,mode,**kw):
  args=() if mode=='discover' else (mode,);fn=run_scan if mode=='discover' else run_maintenance
  opts=dict(minutes=0,mbps=0);opts.update(kw);return fn(self.db,self.stop,self.pause,self.events.append,*args,**opts)
 def count(self,q):return self.db.search(q,with_total=True)[1]
 def test_independent(self):
  for i in range(8):self.write(i,'OLD 704')
  self.runmode('discover',maxfiles=3);self.assertEqual(self.count('OLD'),3)
  with self.db.connect() as c:paths=[Path(r[0]) for r in c.execute('SELECT full_path FROM file_content')];before=list(c.execute('SELECT * FROM scan_tasks'))
  paths[0].write_text('NEW 888 change',encoding='utf-8')
  self.runmode('delta',maxfiles=1);self.db=Database(self.db.path);self.runmode('delta');self.assertEqual(self.count('NEW'),1)
  with self.db.connect() as c:self.assertEqual(before,list(c.execute('SELECT * FROM scan_tasks')))
  paths[1].unlink();self.runmode('exist',maxfiles=1,missing_age=0);self.runmode('exist',missing_age=0);self.assertEqual(self.count('OLD'),2)
  self.runmode('exist',missing_age=0);self.assertEqual(self.count('OLD'),1)
  self.runmode('discover');self.assertEqual(self.count('OLD'),6);self.assertEqual(self.count('NEW'),1)
  with self.db.connect() as c:c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
  self.assertEqual(self.db.integrity(),'ok')
 def test_discovery_does_not_extract_existing(self):
  p=self.write('a','original');self.runmode('discover');p.write_text('changed and longer');self.write('b','brand new')
  self.runmode('discover');self.assertEqual(self.count('original'),1);self.assertEqual(self.count('changed'),0);self.assertEqual(self.count('brand'),1)
  self.runmode('delta');self.assertEqual(self.count('changed'),1)
 def test_missing_guard(self):
  p=self.write('a','keep me');self.runmode('discover');p.unlink();self.runmode('exist');self.runmode('exist');self.assertEqual(self.count('keep'),1)
  self.root.rename(self.p/'offline');self.runmode('exist',missing_age=0);self.assertEqual(self.count('keep'),1)
  (self.p/'offline').rename(self.root);p.write_text('keep me');self.runmode('exist',missing_age=0)
  with self.db.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM missing_observations').fetchone()[0],0)
 def test_permission_guard(self):
  p=self.write('a','keep me');self.runmode('discover');p.unlink()
  with patch('filesearch_explorer.registration.confirmed_missing',side_effect=PermissionError('denied')):self.runmode('exist',missing_age=0);self.runmode('exist',missing_age=0)
  self.assertEqual(self.count('keep'),1)
 def test_auto(self):
  p=self.write('a','old data');self.runmode('discover');p.write_text('changed data long');self.write('b','brand new')
  self.db.set({'scan_delta_minutes':'1','scan_exist_minutes':'1','scan_discover_minutes':'1'})
  run_modes(self.db,self.stop,self.pause,self.events.append,'auto',mbps=0);self.assertEqual(self.count('changed'),1);self.assertEqual(self.count('brand'),1)
 def test_deleted_folder(self):
  sub=self.root/'sub';sub.mkdir();p=sub/'a.txt';p.write_text('removed folder');self.runmode('discover');p.unlink();sub.rmdir();self.runmode('exist',missing_age=0);self.runmode('exist',missing_age=0);self.assertEqual(self.count('removed'),0)
if __name__=='__main__':unittest.main(verbosity=2)
