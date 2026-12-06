import tempfile,unittest,threading
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer.FileSearch_v1_9 import Database,folder_id,norm_path,norm_text,pack_body
from filesearch_explorer.regex_search import RegexMatcher,RegexError
from filesearch_explorer.preview_core import load_preview
class RegexTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name)/'fixture123';self.base.mkdir();self.db=Database(self.base/'test.db');self.db.add_root(str(self.base));self.rid=self.db.roots()[0]['id']
  with self.db.connect() as c:
   for name,body in [('ABC-123.txt','報告書'),('other.txt','型番 xyz-456 と xyz-789 '+ '長文 '*500),('none.txt','無関係')]:
    path=str(self.base/name);fid=folder_id(c,str(self.base),path,name);c.execute('INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,name_search,content_search) VALUES(?,?,?,?,?,?,?)',(self.rid,name,fid,norm_path(path),'.txt',norm_text(name),pack_body(body,True)))
 def search(self,q,**f):return self.db.search(q,filters={'regex':True,**f},with_total=True)
 def test_search(self):
  # Keep random temporary-directory names from matching the fixture pattern.
  rows,n=self.search(r'[A-Z]{3}-\d{3}(?=\.txt$| |$)');self.assertEqual(n,2);self.assertEqual({r['match'] for r in rows},{'ファイル名','本文'})
 def test_filters(self):
  self.assertEqual(self.search(r'xyz-\d{3}',match='本文',type='TXT',folder_scope=str(self.base),recursive=False)[1],1);self.assertEqual(self.search(r'\d{3}',type='PDF')[1],0)
 def test_path_precedence(self):
  rows,n=self.search(r'\d{3}',match='パス');self.assertEqual(n,2);self.assertEqual({r['filename'] for r in rows},{'other.txt','none.txt'})
  self.assertEqual(self.search(r'\d{3}',match='本文')[1],0)
 def test_filename_and_path_filters_do_not_decode_body(self):
  with patch('filesearch_explorer.FileSearch_v1_9.unpack_body',side_effect=AssertionError('unexpected body decode')):
   rows,n=self.search(r'abc-123',match='ファイル名')
   self.assertEqual((n,rows[0]['filename']),(1,'ABC-123.txt'))
   self.assertEqual(rows[0]['path_search'],norm_text(rows[0]['full_path']))
   rows,n=self.search(r'fixture123',match='パス')
   self.assertEqual(n,3)
   self.assertTrue(all(row['match']=='パス' for row in rows))
   self.assertEqual(self.search(r'xyz-456',match='パス')[1],0)
 def test_preview(self):
  d=load_preview(self.db,str(self.base/'other.txt'),r'xyz-\d{3}',True);self.assertEqual(d['count'],2);self.assertEqual(d['snippets'][0][2],'xyz-456')
 def test_invalid(self):
  with self.assertRaises(RegexError):self.search('[')
 def test_disabled(self):
  self.db.toggle(self.rid);self.assertEqual(self.search('.*')[1],0)
 def test_timeout(self):
  with self.assertRaises(RegexError):RegexMatcher('(a+)+$').matches('a'*30000+'!')
 def test_cancel(self):
  e=threading.Event();e.set()
  for match in ('すべて','本文'):
   with self.assertRaisesRegex(RegexError,'中断'):
    self.db.search('abc',filters={'regex':True,'match':match},cancel=e)
 def test_paging(self):
  rows,n=self.db.search('.*',limit=1,offset=1,filters={'regex':True},with_total=True);self.assertEqual(n,3);self.assertEqual(len(rows),1)
 def test_preview_cap(self):
  s,n,c=RegexMatcher('a').excerpts('a'*11000);self.assertEqual((len(s),n,c),(500,10000,True))
