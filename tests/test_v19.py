import tempfile,sys,time,sqlite3,unittest
from pathlib import Path
from filesearch_explorer.FileSearch_v1_9 import Database,folder_id,pack_body,norm_text
from scripts.migrate_db import migrate
from contextlib import contextmanager
class Old:
 def __init__(self,path):
  self.path=path
  with self.connect() as c:
   c.executescript("""CREATE TABLE search_roots(id INTEGER PRIMARY KEY,display_name TEXT,root_path TEXT,normalized_path TEXT,root_type TEXT,enabled INTEGER DEFAULT 1,include_subfolders INTEGER DEFAULT 1,connection_state TEXT,last_scan TEXT);
CREATE TABLE files(id INTEGER PRIMARY KEY,root_id INTEGER,filename TEXT,parent_path TEXT,full_path TEXT,normalized_path TEXT,extension TEXT,modified REAL,size INTEGER,name_search TEXT,path_search TEXT,access_state TEXT DEFAULT '利用可能',last_seen_scan TEXT,content_text TEXT DEFAULT '',content_search TEXT DEFAULT '',parse_state TEXT DEFAULT '未解析');""")
 @contextmanager
 def connect(self):
  c=sqlite3.connect(self.path)
  try:
   with c:yield c
  finally:c.close()
class Test(unittest.TestCase):
 def test_all(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);old=Old(p/'old.db')
   with old.connect() as c:
    c.execute("INSERT INTO search_roots(id,display_name,root_path,normalized_path,root_type,connection_state) VALUES(1,'Test','C:/測量','C:/測量','local','正常')")
    for i in range(430):
     name=f'file_{i}.txt';parent='C:/測量/評価';full=parent+'/'+name;body=('測量機 DEMO 100% abc_def 日本語 704 '+('長い文章の検証 '*100)) if i%2==0 else 'その他';c.execute('INSERT INTO files(root_id,filename,parent_path,full_path,normalized_path,extension,modified,size,name_search,path_search,content_search) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(1,name,parent,full,full,'.txt',1700000000+i,100,norm_text(name),norm_text(full),norm_text(body)))
   for compress in (False,True):
    target=p/f'new{compress}.db';migrate(p/'old.db',target,compress);db=Database(target)
    with db.connect() as c:
     self.assertEqual(c.execute('SELECT count(*) FROM folders').fetchone()[0],1)
     self.assertEqual(c.execute('SELECT count(*) FROM files').fetchone()[0],430)
    for q in ['704','測','測量','測量機','DEMO','"測量機 DEMO"','name:file_2','path:"C:/測量/評価"','100%','abc_def','ext:txt','-DEMO','DEMO 日本語']:
     rows,total=db.search(q,1000,with_total=True);print(q,total);self.assertEqual(total, {'704':215,'測':430,'測量':430,'測量機':215,'DEMO':215,'"測量機 DEMO"':215,'name:file_2':111,'path:"C:/測量/評価"':430,'100%':215,'abc_def':215,'ext:txt':430,'-DEMO':215,'DEMO 日本語':215}[q])
    self.assertEqual(db.search('704',200,filters={'match':'本文'},with_total=True)[1],215)
    self.assertEqual(db.search('704',200,filters={'match':'ファイル名'},with_total=True)[1],0)
    self.assertEqual(db.search('704',200,offset=1000,with_total=True),( [],215))
    rows,total=db.search('ext:txt',200,0,with_total=True);self.assertEqual(total,430);rows2,total=db.search('ext:txt',200,200,with_total=True);self.assertFalse(set(r['id'] for r in rows)&set(r['id'] for r in rows2))
    self.assertEqual(db.search('DEMO',1000,filters={'match':'本文'},with_total=True)[1],215)
    self.assertEqual(db.search('DEMO',1000,filters={'from':1700000400},with_total=True)[1],15)
    with db.connect() as c:
     c.execute('UPDATE files SET content_search=? WHERE id=1',(pack_body('新しい情報',compress),));c.execute('DELETE FROM files WHERE id=3');c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
    self.assertEqual(db.search('新しい情報',1000,with_total=True)[1],1)
    self.assertEqual(db.search('DEMO',1000,with_total=True)[1],213)
    db.compact();self.assertEqual(db.integrity(),'ok')
if __name__=='__main__':unittest.main()
