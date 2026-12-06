import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from filesearch_explorer import drive_policy as d
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.registration import ReadMeter

class DriveTests(unittest.TestCase):
    def check(self,path,typ=3,attrs=0,resolved=None):
        with patch.object(d.os,'name','nt'),patch.object(d,'drive_type',return_value=typ),patch.object(d.os,'lstat',return_value=SimpleNamespace(st_file_attributes=attrs)),patch.object(d.os.path,'realpath',return_value=resolved or path):
            return d.classify(path)
    def test_local(self):
        self.assertEqual(self.check('C:/data'),d.LOCAL)
        self.assertEqual(self.check('D:/data'),d.LOCAL)
    def test_remote(self):
        self.assertEqual(self.check('S:/data',4),d.NETWORK)
        self.assertEqual(self.check(r'\\server\share\data'),d.NETWORK)
        self.assertEqual(self.check(r'\\?\UNC\server\share'),d.NETWORK)
    def test_unknown(self):
        self.assertEqual(self.check('X:/data',0),d.UNKNOWN)
        self.assertEqual(self.check('X:/data',1),d.UNKNOWN)
    def test_cloud(self):
        self.assertEqual(self.check('C:/Users/OneDrive - Company/data'),d.CLOUD)
        self.assertEqual(self.check('C:/data',attrs=0x400000),d.CLOUD)
    def test_junction(self):
        self.assertEqual(self.check('C:/link',attrs=0x400,resolved=r'\\server\share'),d.NETWORK)
        self.assertEqual(self.check('C:/link',attrs=0x400,resolved='D:/data'),d.UNKNOWN)
    def test_policy(self):
        for k in (d.NETWORK,d.CLOUD,d.UNKNOWN):self.assertEqual(d.effective_rate(k,'auto',2),2)
        self.assertEqual(d.effective_rate(d.LOCAL,'auto',2),0)
        self.assertEqual(d.effective_rate(d.LOCAL,'auto',2,False),2)
        self.assertEqual(d.effective_rate(d.LOCAL,'limited',2),2)
        self.assertEqual(d.effective_rate(d.NETWORK,'unlimited',2),0)
    def test_nested_file(self):
        with patch.object(d,'classify',return_value=d.CLOUD):self.assertEqual(d.file_rate('C:/data/a',d.LOCAL,'auto',2),2)
    def test_meter(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.txt';p.write_bytes(b'123')
            m=ReadMeter(2);m.policy=(d.LOCAL,'auto',2,True)
            with patch.object(d,'classify',return_value=d.LOCAL):
                with m.open(p) as f:self.assertEqual(f.read(),b'123')
            self.assertEqual(m.rate,0);self.assertEqual(m.bytes,3)
            m.policy=(d.NETWORK,'auto',2,True)
            with m.open(p) as f:self.assertEqual(f.read(),b'123')
            self.assertEqual(m.rate,2_000_000);self.assertEqual(m.bytes,6)
    def test_db_upgrade_and_refresh(self):
        with tempfile.TemporaryDirectory() as t:
            db=Database(Path(t)/'db');db.add_root(t);r=db.roots()[0];db.set_root_speed(r['id'],'limited')
            with patch('filesearch_explorer.FileSearch_v1_9.classify',return_value=d.NETWORK):db.refresh_drive_types()
            r=db.roots()[0];self.assertEqual(r['root_type'],d.NETWORK);self.assertEqual(r['speed_mode'],'limited')
if __name__=='__main__':unittest.main()
