import unittest,tempfile,threading
from pathlib import Path
from filesearch_explorer.preview_core import positive_terms,excerpts,load_preview
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.registration import run_scan
class PreviewTests(unittest.TestCase):
    def test_terms(self):
        self.assertEqual(positive_terms('704 "耐久 試験" ext:xlsx -noise name:foo path:bar root:xx'),['704','耐久 試験'])
    def test_literal_and_cap(self):
        hits,n=excerpts('a+b '*600,['a+b'],5);self.assertEqual(n,600);self.assertEqual(len(hits),5);self.assertEqual(hits[0][2],'a+b')
    def test_offline_db_preview(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'root';root.mkdir();p=root/'test.txt';p.write_text('耐久試験 704 '*300,encoding='utf8');db=Database(Path(d)/'db');db.add_root(str(root));db.set({'auto_backup':'0','compress_body':'1'});run_scan(db,threading.Event(),threading.Event(),lambda e:None,minutes=0,mbps=0);
            with db.connect() as c:self.assertEqual(c.execute('SELECT typeof(content_search) FROM files').fetchone()[0],'blob')
            p.unlink();r=load_preview(db,str(p),'704');self.assertEqual(r['count'],300);self.assertEqual(r['snippets'][0][2],'704');self.assertIsNone(load_preview(db,str(root/'missing.txt'),'704'));self.assertEqual(db.integrity(),'ok');db.toggle(db.roots()[0]['id']);self.assertIsNone(load_preview(db,str(p),'704'));db.toggle(db.roots()[0]['id']);self.assertEqual(load_preview(db,str(p),'704')['count'],300)
    def test_no_positive(self):
        self.assertEqual(excerpts('abc',positive_terms('ext:txt -abc')),([],0))
