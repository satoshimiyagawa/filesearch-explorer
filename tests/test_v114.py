import tempfile, unittest
from pathlib import Path
from filesearch_explorer.FileSearch_v1_9 import Database, folder_id, norm_text
from filesearch_explorer.search_presentation import icon_key
from filesearch_explorer.drive_policy import LOCAL, NETWORK, CLOUD, UNKNOWN
class SearchFilters(unittest.TestCase):
    def test_filters(self):
        with tempfile.TemporaryDirectory() as td:
            db=Database(Path(td)/'test.db')
            with db.connect() as c:
                for i,kind in enumerate((LOCAL,NETWORK,CLOUD,UNKNOWN,LOCAL),1):
                    parent=f'/root{i}'
                    c.execute('INSERT INTO search_roots(id,display_name,root_path,normalized_path,root_type,enabled) VALUES(?,?,?,?,?,?)',(i,f'root{i}',parent,parent,kind,int(i!=5)))
                    for ext in ('xlsx','xlsm','bin'):
                        name=f'704.{ext}';full=parent+'/'+name;fid=folder_id(c,parent,full,name)
                        c.execute('INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,modified,size,name_search,content_search) VALUES(?,?,?,?,?,?,?,?,?)',(i,name,fid,full,'.'+ext,1,10,norm_text(name),'704'))
            def count(**filters):return db.search('704',filters=filters,with_total=True)[1]
            self.assertEqual(count(),12)
            self.assertEqual(count(type='XLSM'),4)
            self.assertEqual(count(type='その他'),4)
            self.assertEqual(count(root_type=LOCAL,type='XLSM'),1)
            self.assertEqual(count(root_type=NETWORK),3)
            self.assertEqual(count(root_type=CLOUD),3)
            self.assertEqual(count(root_type=UNKNOWN),3)
            self.assertEqual(count(root_id=2),3)
            self.assertEqual(count(root_id=5),0)
            self.assertEqual(count(root='root2'),3)
    def test_icons(self):
        for ext in ('XLSX','XLSM','.xlsm','xlsm'):
            self.assertEqual(icon_key(ext),'excel')
if __name__=='__main__':unittest.main()
