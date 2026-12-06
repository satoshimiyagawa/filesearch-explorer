import unittest,tempfile
from pathlib import Path
from scripts.acceptance_gate import template,blockers,IDS
from scripts.release_tools import manifest
class AcceptanceTest(unittest.TestCase):
    def test_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'app.exe').write_bytes(b'fixture');manifest(p)
            r=template(p);self.assertEqual(len(blockers(p,r)),len(IDS))
            for v in r['tests'].values():v.update(status='PASS',evidence='synthetic test evidence')
            self.assertEqual(blockers(p,r),[])
            r['tests']['W01']['evidence']=' ';self.assertIn('W01',blockers(p,r))
            r['manifest_sha256']='0'*64
            with self.assertRaises(ValueError):blockers(p,r)
    def test_changed_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'app.exe').write_bytes(b'a');manifest(p);r=template(p)
            (p/'app.exe').write_bytes(b'b')
            with self.assertRaises(ValueError):blockers(p,r)
