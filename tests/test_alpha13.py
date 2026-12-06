import os,tempfile,time,unittest,zipfile
from threading import Event, Timer
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer.parser_isolation import run_parser
from filesearch_explorer.registration import ReadMeter, run_maintenance, run_scan
from filesearch_explorer.error_support import ParseError, ScanCancelled
from filesearch_explorer.db_storage import select_db_path,prepare_storage
from filesearch_explorer.FileSearch_v1_9 import DB_NAME,Database,extract
from filesearch_explorer.drive_policy import LOCAL,NETWORK,CLOUD,UNKNOWN

# Top-level fixture workers are spawn-safe on Windows.
def stalled(conn,*args):
    conn.recv_bytes(8);time.sleep(30)
def crashed(conn,*args):
    conn.recv_bytes(8);os._exit(7)
def malformed(conn,*args):
    conn.recv_bytes(8);conn.send_bytes(b'not json');conn.close()

class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name);self.file=self.base/'test.docx'
        with zipfile.ZipFile(self.file,'w') as z:z.writestr('word/document.xml','<x>隔離解析 704</x>')
    def test_success_and_read_meter(self):
        m=ReadMeter(0);self.assertEqual(extract(self.file,'.docx',100000,opener=m.open),('隔離解析 704','解析済み'));self.assertGreater(m.bytes,0)
    def test_timeout(self):
        with self.assertRaisesRegex(ParseError,'タイムアウト'):run_parser(self.file,'.docx',100000,ReadMeter(0),timeout=.3,worker=stalled)
    def test_stop_while_waiting_for_parser(self):
        stop = Event()
        timer = Timer(.5, stop.set)
        started = time.monotonic()
        timer.start()
        try:
            with self.assertRaises(ScanCancelled):
                run_parser(self.file, '.docx', 100000, ReadMeter(0, stop=stop),
                           timeout=10, worker=stalled)
        finally:
            timer.cancel()
            timer.join()
        self.assertLess(time.monotonic() - started, 5)

    def test_scan_and_delta_resume_cancelled_file(self):
        root = self.base / 'root'
        root.mkdir()
        path = root / self.file.name
        self.file.rename(path)
        db = Database(self.base / DB_NAME)
        db.add_root(str(root))
        stop, pause = Event(), Event()
        def ignore(_event):
            pass
        def cancel(*_args, **_kwargs):
            stop.set()
            raise ScanCancelled
        def scan():
            return run_scan(db, stop, pause, ignore, minutes=0)
        def delta():
            return run_maintenance(db, stop, pause, ignore, 'delta', minutes=0)

        with patch('filesearch_explorer.parser_isolation.run_parser', side_effect=cancel):
            self.assertEqual(scan()[1:4], (0, 0, True))
        stop.clear()
        self.assertEqual(scan()[1:4], (1, 0, False))
        self.assertEqual(db.search('704', with_total=True)[1], 1)

        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('word/document.xml', '<x>after-cancel 705</x>')
        with patch('filesearch_explorer.parser_isolation.run_parser', side_effect=cancel):
            self.assertEqual(delta()[1:4], (0, 0, True))
        self.assertEqual(db.search('704', with_total=True)[1], 1)
        stop.clear()
        self.assertEqual(delta()[1:4], (1, 0, False))
        self.assertEqual(db.search('705', with_total=True)[1], 1)
        self.assertEqual(db.search('704', with_total=True)[1], 0)
    def test_crash(self):
        with self.assertRaisesRegex(ParseError,'応答せず'):run_parser(self.file,'.docx',100000,ReadMeter(0),timeout=10,worker=crashed)
    def test_invalid_reply(self):
        with self.assertRaisesRegex(ParseError,'応答が不正'):run_parser(self.file,'.docx',100000,ReadMeter(0),timeout=10,worker=malformed)
    def test_rate_preserved(self):
        m=ReadMeter(.001);start=time.monotonic();extract(self.file,'.docx',100000,opener=m.open);self.assertGreaterEqual(time.monotonic()-start,m.bytes/1000-.02)

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name);self.portable=self.base/'portable';self.portable.mkdir();self.private=self.base/'private';self.private.mkdir()
    def test_selection_and_compatibility(self):
        self.assertEqual(select_db_path(self.portable,self.private),self.private/DB_NAME)
        self.assertEqual(select_db_path(self.portable,self.private,'portable'),self.portable/DB_NAME)
        db=Database(self.portable/DB_NAME);db.set({'test':'preserved'})
        p=select_db_path(self.portable,self.private);self.assertEqual(p,self.portable/DB_NAME);self.assertEqual(Database(p).get('test'),'preserved')
        self.assertEqual(select_db_path(self.portable,self.private,'private'),self.private/DB_NAME)
    def test_network_cloud_and_unknown(self):
        p=self.private/DB_NAME
        for k in (NETWORK,CLOUD):
            with patch('filesearch_explorer.db_storage.classify',return_value=k):
                with self.assertRaisesRegex(ValueError,'ネットワーク'):prepare_storage(p)
        with patch('filesearch_explorer.db_storage.classify',return_value=UNKNOWN):self.assertTrue(prepare_storage(p))
        with patch('filesearch_explorer.db_storage.classify',return_value=LOCAL):self.assertFalse(prepare_storage(p))
    def test_orphan_wal(self):
        p=self.portable/DB_NAME;Path(str(p)+'-wal').touch();self.assertEqual(select_db_path(self.portable,self.private),p)
        with patch('filesearch_explorer.db_storage.classify',return_value=LOCAL):
            with self.assertRaisesRegex(ValueError,'DB本体'):prepare_storage(p)
    def test_link_refusal(self):
        p=self.portable/DB_NAME;target=self.base/'outside';target.write_bytes(b'unchanged')
        try:os.link(target,p)
        except OSError:self.skipTest('hardlinks unavailable')
        with patch('filesearch_explorer.db_storage.classify',return_value=LOCAL):
            with self.assertRaisesRegex(ValueError,'リンク'):prepare_storage(p)
        self.assertEqual(target.read_bytes(),b'unchanged')
