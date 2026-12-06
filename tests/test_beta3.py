import tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer.FileSearch_v1_9 import Database
from scripts.release_tools import manifest, collect_notices
from importlib.metadata import PathDistribution

class Beta3Tests(unittest.TestCase):
    def test_backup_failure_preserves_previous(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); db=Database(p/'test.db');db.set({'test':'old'});b=db.backup();old=b.read_bytes();db.set({'test':'new'})
            with patch('filesearch_explorer.FileSearch_v1_9.os.replace',side_effect=OSError('test')):
                with self.assertRaises(OSError):db.backup()
            self.assertEqual(b.read_bytes(),old);self.assertFalse(list(p.glob('FileSearch_backup_*.tmp')))
            self.assertEqual(Database(db.backup()).get('test'),'new')
    def test_manifest_hardlink_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'a').write_text('a')
            try:os.link(p/'a',p/'b')
            except OSError:self.skipTest('hardlinks unavailable')
            with self.assertRaises(ValueError):manifest(p)
            self.assertFalse((p/'SHA256SUMS.txt').exists())
    def test_manifest_nested_same_name(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'sub').mkdir();(p/'sub'/'SHA256SUMS.txt').write_text('a');manifest(p)
            self.assertIn('sub/SHA256SUMS.txt',(p/'SHA256SUMS.txt').read_text())
    def test_manifest_link_preserves_previous(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'a').write_text('a');manifest(p);old=(p/'SHA256SUMS.txt').read_bytes()
            try:(p/'link').symlink_to(p/'a')
            except OSError:self.skipTest('symlinks unavailable')
            with self.assertRaises(ValueError):manifest(p)
            self.assertEqual((p/'SHA256SUMS.txt').read_bytes(),old)
    def test_notice_collection(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);info=p/'example-1.0.dist-info';info.mkdir();(info/'METADATA').write_text('Name: example\nVersion: 1.0\nLicense-Expression: MIT\n');(info/'LICENSE').write_text('test notice');(info/'RECORD').write_text('example-1.0.dist-info/LICENSE,,\n../LICENSE,,\n');out=p/'out'
            collect_notices(out,[PathDistribution(info)])
            self.assertEqual((out/'example-1.0'/'example-1.0.dist-info'/'LICENSE').read_text(),'test notice')
            self.assertIn('manual_review_required',(out/'NOTICE_INVENTORY.json').read_text())
