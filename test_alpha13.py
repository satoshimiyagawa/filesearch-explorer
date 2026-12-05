import os,tempfile,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from parser_isolation import run_parser
from registration import ReadMeter
from error_support import ParseError
from db_storage import select_db_path,prepare_storage
from FileSearch_v1_9 import DB_NAME,Database,extract
from drive_policy import LOCAL,NETWORK,CLOUD,UNKNOWN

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
            with patch('db_storage.classify',return_value=k):
                with self.assertRaisesRegex(ValueError,'ネットワーク'):prepare_storage(p)
        with patch('db_storage.classify',return_value=UNKNOWN):self.assertTrue(prepare_storage(p))
        with patch('db_storage.classify',return_value=LOCAL):self.assertFalse(prepare_storage(p))
    def test_orphan_wal(self):
        p=self.portable/DB_NAME;Path(str(p)+'-wal').touch();self.assertEqual(select_db_path(self.portable,self.private),p)
        with patch('db_storage.classify',return_value=LOCAL):
            with self.assertRaisesRegex(ValueError,'DB本体'):prepare_storage(p)
    def test_link_refusal(self):
        p=self.portable/DB_NAME;target=self.base/'outside';target.write_bytes(b'unchanged')
        try:os.link(target,p)
        except OSError:self.skipTest('hardlinks unavailable')
        with patch('db_storage.classify',return_value=LOCAL):
            with self.assertRaisesRegex(ValueError,'リンク'):prepare_storage(p)
        self.assertEqual(target.read_bytes(),b'unchanged')
