import tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
from FileSearch_v1_9 import Database

class DefaultsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name); self.home=self.base/'別ユーザー';self.home.mkdir()
        self.db=Database(self.base/'test.db')
    def seed(self):
        with patch('FileSearch_v1_9.Path.home',return_value=self.home), patch.dict(os.environ,{'OneDrive':str(self.base/'cloud'),'OneDriveCommercial':str(self.base/'company')}): self.db.defaults()
    def test_only_current_profile(self):
        self.seed(); self.seed(); rows=self.db.roots(); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['root_path'],str(self.home))
    def test_existing_preserved(self):
        self.db.add_root(str(self.base/'existing')); self.seed(); self.assertEqual(len(self.db.roots()),1); self.assertEqual(self.db.roots()[0]['root_path'],str(self.base/'existing'))
    def test_deleted_not_restored(self):
        self.seed()
        with self.db.connect() as c:c.execute('DELETE FROM search_roots')
        self.seed(); self.assertEqual(len(self.db.roots()),0)
    def test_invalid_profile_not_initialized(self):
        with patch('FileSearch_v1_9.Path.home',return_value=self.base/'missing'):
            with self.assertRaises(RuntimeError):self.db.defaults()
        self.assertIsNone(self.db.get('default_roots_initialized')); self.seed(); self.assertEqual(len(self.db.roots()),1)
