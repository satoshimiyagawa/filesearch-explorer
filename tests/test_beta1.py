"""Crash recovery using synthetic data only; no user DB or original files touched."""
import subprocess, sys, tempfile, unittest
from pathlib import Path
from filesearch_explorer.FileSearch_v1_9 import Database

class RecoveryTests(unittest.TestCase):
    def test_wal_recovery_and_fts(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); root=p/'root'; root.mkdir(); db=Database(p/'test.db'); db.add_root(str(root))
            code='''import os,sys
from filesearch_explorer.FileSearch_v1_9 import Database,folder_id,norm_path,pack_body
from pathlib import Path
p=Path(sys.argv[1]); db=Database(p/'test.db')
with db.connect() as c:
    fid=folder_id(c,str(p/'root'),str(p/'root'/'one.txt'),'one.txt')
    def insert(n,body):
        c.execute('INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,name_search,content_search) VALUES(1,?,?,?,?,?,?)',(n,fid,norm_path(p/'root'/n),'.txt',n,pack_body(body,True)))
    insert('one.txt','committed704'); c.commit()
    insert('two.txt','uncommitted999'); os._exit(73)
'''
            r=subprocess.run([sys.executable,'-c',code,str(p)],timeout=30)
            self.assertEqual(r.returncode,73)
            db=Database(db.path)
            self.assertEqual(db.integrity(),'ok')
            self.assertEqual(db.search('704',with_total=True)[1],1)
            self.assertEqual(db.search('999',with_total=True)[1],0)
            with db.connect() as c:
                c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
                self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
            backup=Database(db.backup())
            self.assertEqual(backup.search('704',with_total=True)[1],1)
            self.assertEqual(backup.integrity(),'ok')
