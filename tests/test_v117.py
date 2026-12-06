import tempfile, threading, unittest, sqlite3
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer import FileSearch_v1_9 as app
from filesearch_explorer.registration import run_scan, run_maintenance, retry_history
from filesearch_explorer.error_support import record_error, ParseLimit

class FallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name);self.root=self.p/'root';self.root.mkdir();self.db=app.Database(self.p/'db');self.db.add_root(str(self.root));self.stop=threading.Event();self.pause=threading.Event()
    def tearDown(self):self.tmp.cleanup()
    def scan(self):return run_scan(self.db,self.stop,self.pause,lambda e:None,minutes=0,mbps=0)
    def test_formats(self):
        for name,data in [('a.heic',b'bad'),('b.bmp',b'bad'),('c.xlsx',b'bad'),('d.xlsm',bytes.fromhex('D0CF11E0A1B11AE1'))]: (self.root/name).write_bytes(data)
        self.scan()
        with self.db.connect() as c:
            rows=c.execute('select filename,parse_state from files order by filename').fetchall()
        self.assertEqual(len(rows),4);self.assertEqual(self.db.error_count(),0);self.assertIn('複合文書',rows[-1][1]);self.assertEqual(self.db.search('name:b.bmp',100,with_total=True)[1],1)
    def test_limit_and_io(self):
        pdf=self.root/'x.pdf';pdf.write_bytes(b'%PDF-1.4')
        with patch.object(app,'read_pdf',side_effect=ParseLimit('limit')):self.assertIn('解析制限',app.extract(str(pdf),'.pdf',100)[1])
        p=self.root/'x.bmp';p.write_bytes(b'x')
        with patch.object(app,'read_image',side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):app.extract(str(p),'.bmp',100)
    def test_recovery(self):
        p=self.root/'old.heic';p.write_bytes(b'abc');rid=self.db.roots()[0]['id']
        with self.db.connect() as c:
            for i in range(2):record_error(c,rid,str(p),app.ParseError('old'))
        events=[];retry_history(self.db,self.stop,self.pause,events.append,minutes=0,mbps=0);self.assertEqual(events[-1][1],1);self.assertEqual(self.db.search('name:old.heic',100,with_total=True)[1],1)
        retry_history(self.db,self.stop,self.pause,events.append,minutes=0,mbps=0);self.assertEqual(events[-1][1],0);self.assertEqual(self.db.error_count(),2);self.assertEqual(self.db.integrity(),'ok')
    def test_no_repeat(self):
        (self.root/'old.heic').write_bytes(b'x');self.scan()
        with patch.object(app,'extract',side_effect=AssertionError('unchanged must not be parsed')):run_maintenance(self.db,self.stop,self.pause,lambda e:None,'delta',minutes=0,mbps=0)
        self.assertEqual(self.db.error_count(),0)
    def test_pdf_aes(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        p=self.root/'aes.pdf';w=PdfWriter();page=w.add_blank_page(width=200,height=200)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):w._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 10 100 Td (AES test 704) Tj ET');page[NameObject('/Contents')]=w._add_object(stream)
        w.encrypt('',owner_password='owner',algorithm='AES-256');w.write(p)
        text,state=app.extract(p,'.pdf',1000000);self.assertIn('704',text);self.assertEqual(state,'解析済み')
