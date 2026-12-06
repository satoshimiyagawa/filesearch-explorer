import unittest,tempfile
from pathlib import Path
from scripts.release_tools import manifest,verify_manifest,validate_lock
class RC1Tests(unittest.TestCase):
    def test_verify_changed_added_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=p/'a';f.write_bytes(b'a');manifest(p);verify_manifest(p)
            for change,restore in [(lambda:f.write_bytes(b'b'),lambda:f.write_bytes(b'a')),(lambda:(p/'b').touch(),lambda:(p/'b').unlink()),(lambda:f.unlink(),lambda:f.write_bytes(b'a'))]:
                change()
                with self.assertRaises(ValueError):verify_manifest(p)
                restore()
            verify_manifest(p)
    def test_lock_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'lock';names=['pyside6','pypdf','pillow','defusedxml','cryptography','pyinstaller','pip-audit','regex'];good=''.join(f'{n}==1.2.3 --hash=sha256:'+ 'a'*64+'\n' for n in names);p.write_text(good);self.assertEqual(len(validate_lock(p)),64)
            for bad in [good+'--extra-index-url https://example.com\n',good+good,good.replace('regex==','other==')]:
                p.write_text(bad)
                with self.assertRaises(ValueError):validate_lock(p)
