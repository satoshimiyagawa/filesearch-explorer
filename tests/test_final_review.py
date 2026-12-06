import tempfile, unittest
from pathlib import Path
from scripts.release_tools import manifest
from scripts.inspect_candidate import inspect
class FinalReview(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'Qt6Core.dll').write_bytes(b'test');(p/'private.db').write_bytes(b'test');manifest(p)
            r=inspect(p);self.assertEqual(r['qt_review_candidates'],['Qt6Core.dll']);self.assertEqual(r['possible_private_or_review_files'],['private.db']);self.assertTrue(r['manual_review_required'])
            (p/'Qt6Core.dll').write_bytes(b'changed')
            with self.assertRaises(ValueError):inspect(p)
