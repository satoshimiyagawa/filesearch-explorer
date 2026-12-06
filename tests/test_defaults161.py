import tempfile
import unittest
from pathlib import Path

from filesearch_explorer.FileSearch_v1_9 import DB_NAME, Database
from filesearch_explorer.db_storage import prepare_storage


class DefaultsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.path = self.base / DB_NAME

    def test_fresh_database_has_no_roots(self):
        self.assertEqual(Database(self.path).roots(), [])

    def test_existing_and_deleted_roots_keep_their_state(self):
        db = Database(self.path)
        root = str(self.base / 'existing')
        db.add_root(root)
        self.assertEqual(Database(self.path).roots()[0]['root_path'], root)
        with db.connect() as connection:
            connection.execute('DELETE FROM search_roots')
        self.assertEqual(Database(self.path).roots(), [])

    def test_legacy_database_has_recovery_instructions(self):
        legacy = self.base / 'FileSearch_v1_8.db'
        legacy.write_bytes(b'old data')
        with self.assertRaisesRegex(ValueError, 'FileSearchExplorer.exe --portable-db'):
            prepare_storage(self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(legacy.read_bytes(), b'old data')
        separate = self.base / 'new' / DB_NAME
        prepare_storage(separate)
        self.assertEqual(Database(separate).roots(), [])
