import unittest, zlib, tempfile, zipfile
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer import FileSearch_v1_9 as engine
from scripts.release_tools import lock_text, manifest
class ReleaseTests(unittest.TestCase):
    def test_bounded_unpack(self):
        with patch.object(engine,'MAX_BODY_BYTES',32):
            self.assertEqual(engine.unpack_body(zlib.compress(b'a'*32)),'a'*32)
            for data in (zlib.compress(b'a'*33),zlib.compress(b'a')[:-1],zlib.compress(b'a')+b'extra'):
                with self.assertRaises(ValueError):engine.unpack_body(data)
    def test_pack_cap(self):
        with patch.object(engine,'MAX_BODY_BYTES',32):
            with self.assertRaises(engine.ParseLimit):engine.pack_body('a'*33,True)
    def test_lock(self):
        names=['PySide6','pypdf','Pillow','defusedxml','cryptography','pyinstaller','pip-audit','regex']
        report={'install':[{'metadata':{'name':n,'version':'1.2.3'},'download_info':{'url':'https://files.pythonhosted.org/a.whl','archive_info':{'hashes':{'sha256':'a'*64}}}} for n in names]}
        self.assertIn('pyside6==1.2.3 --hash=sha256:',lock_text(report))
        report['install'][0]['download_info']['url']='https://example.com/a.whl'
        with self.assertRaises(ValueError):lock_text(report)
    def test_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'test.exe').write_bytes(b'abc');manifest(p)
            self.assertEqual((p/'SHA256SUMS.txt').read_text().strip(),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  test.exe')
    def test_image_input_cap(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.png';p.write_bytes(b'x'*100)
            self.assertIn('サイズ上限',engine.extract(str(p),'.png',10)[1])
