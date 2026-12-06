import os,tempfile,unittest
from pathlib import Path
from filesearch_explorer.security_policy import open_policy,safe_csv
from filesearch_explorer.scan_policy import validate_file
from filesearch_explorer.FileSearch_v1_9 import xml_text,extract
import zipfile
class SecurityTests(unittest.TestCase):
    def test_open(self):
        for p in ('a.exe','a.lnk','a.url','a.bat','a.pdf.exe','a.pdf ','a.pdf:stream','a.unknown'):
            self.assertEqual(open_policy(p),'block',p)
        self.assertEqual(open_policy(r'C:\data\a.PDF'),'document')
        self.assertEqual(open_policy(r'C:\data\a.xlsm'),'confirm')
    def test_csv(self):
        for s in ('=1',' +1','-2','@A1','\tfoo','\nfoo'):
            self.assertEqual(safe_csv(s),"'"+s)
        self.assertEqual(safe_csv('normal'),'normal')
    def test_xml(self):
        self.assertEqual(xml_text(b'<a>normal</a>'),'normal')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'evil.docx'
            with zipfile.ZipFile(p,'w') as z:z.writestr('word/document.xml','<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x>&e;</x>')
            self.assertIn('解析制限',extract(str(p),'.docx',10000)[1])
    def test_links(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'root';root.mkdir();outside=Path(d)/'outside';outside.mkdir();(outside/'secret.txt').write_text('secret');(root/'normal.txt').write_text('ok')
            validate_file(str(root),str(root/'normal.txt'),set())
            with self.assertRaises(ValueError):validate_file(str(root),str(outside/'secret.txt'),set())
            try:(root/'link').symlink_to(outside,target_is_directory=True);(root/'file.txt').symlink_to(outside/'secret.txt')
            except OSError:self.skipTest('symlink privilege unavailable')
            for p in (root/'link'/'secret.txt',root/'file.txt'):
                with self.assertRaises(ValueError):validate_file(str(root),str(p),set())
