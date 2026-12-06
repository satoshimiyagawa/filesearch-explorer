import unittest,tempfile,os,threading
from pathlib import Path
from filesearch_explorer.explorer_core import TabState, IndexController
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.registration import run_scan
class Tests(unittest.TestCase):
 def test_tabs(self):
  pa,pb,pc,pd=(os.path.abspath(x) for x in ('a','b','c','d'))
  a=TabState(pa);b=TabState(pb);a.navigate(pc);a.query='704';self.assertEqual(b.folder,pb);self.assertEqual(b.query,'');self.assertEqual(a.step(-1),pa);self.assertEqual(a.step(1),pc);a.step(-1);a.navigate(pd);self.assertEqual(a.step(1),pd)
 def test_scope(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);root=p/'root';root.mkdir();a=root/'A';a.mkdir();b=root/'AB';b.mkdir();c=a/'child';c.mkdir()
   for d in (a,b,c):(d/'704.txt').write_text('704',encoding='utf8')
   db=Database(p/'db');db.add_root(str(root));db.set({'auto_backup':'0'});run_scan(db,threading.Event(),threading.Event(),lambda e:None,minutes=0,mbps=0)
   self.assertEqual(db.search('704',with_total=True)[1],3);self.assertEqual(db.search('704',filters={'folder_scope':str(a)},with_total=True)[1],2);self.assertEqual(db.search('704',filters={'folder_scope':str(a),'recursive':False},with_total=True)[1],1)
 def test_worker(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);root=p/'root';root.mkdir();(root/'704.txt').write_text('704');db=Database(p/'db');db.add_root(str(root));db.set({'auto_backup':'0','scan_mbps':'0'});c=IndexController(db);self.assertTrue(c.start('discover'));c.worker.join(15);self.assertFalse(c.busy);self.assertEqual(db.search('704',with_total=True)[1],1);self.assertEqual(db.integrity(),'ok')
if __name__=='__main__':unittest.main()
