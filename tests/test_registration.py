import os, tempfile, threading, time, unittest, subprocess, sys, zipfile
from pathlib import Path
from unittest.mock import patch
from filesearch_explorer.FileSearch_v1_9 import Database, extract, read_image, read_pdf, read_ooxml
from filesearch_explorer.registration import run_scan, pending, ReadMeter, scan_lock, run_maintenance

class RegistrationTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.p=Path(self.temp.name);self.root=self.p/'root';self.root.mkdir();self.db=Database(self.p/'db.sqlite');self.db.add_root(str(self.root));self.db.set({'compress_body':'1'});self.stop=threading.Event();self.pause=threading.Event();self.events=[]
    def tearDown(self):self.temp.cleanup()
    def file(self,i,root=None):
        p=(root or self.root)/f'{i:03}.txt';p.write_text('704 測量機 '+('評価データ '*200),encoding='utf-8');return p
    def runscan(self,**kw):
        opts=dict(minutes=0,maxfiles=0,mbps=0);opts.update(kw);self.stop.clear();self.pause.clear();run_scan(self.db,self.stop,self.pause,self.events.append,**opts)
    def count(self):return self.db.search('704',1000,with_total=True)[1]
    def test_resume_reopen_and_search(self):
        sub=self.root/'sub';sub.mkdir();other=self.p/'other';other.mkdir();self.db.add_root(str(other))
        for i in range(13):self.file(i,sub if i%2 else self.root)
        for i in range(4):self.file(i,other)
        self.runscan(maxfiles=3);self.assertEqual(self.count(),3);self.assertEqual(pending(self.db),2)
        self.db=Database(self.db.path);self.runscan(maxfiles=4);self.assertEqual(self.count(),7)
        self.runscan(maxfiles=6);self.assertEqual(self.count(),13)
        self.runscan(maxfiles=2);self.assertEqual(self.count(),15)
        self.runscan();self.assertEqual(self.count(),17);self.assertEqual(pending(self.db),0);self.assertEqual(self.db.integrity(),'ok')
        with self.db.connect() as c:
            c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)");self.assertEqual(c.execute('SELECT count(*) FROM files WHERE typeof(content_search)=\'blob\'').fetchone()[0],17)
    def test_delete_only_full_scan(self):
        for i in range(5):self.file(i)
        self.runscan();self.assertEqual(self.count(),5);(self.root/'004.txt').unlink();self.runscan(maxfiles=1);self.assertEqual(self.count(),5)
        self.runscan();self.assertEqual(self.count(),5);self.assertEqual(pending(self.db),0)
        self.runscan();self.assertEqual(self.count(),5)
        for _ in range(2):run_maintenance(self.db,self.stop,self.pause,self.events.append,'exist',minutes=0,mbps=0,missing_age=0)
        self.assertEqual(self.count(),4)
    def test_disconnect_and_restart(self):
        for i in range(6):self.file(i)
        self.runscan(maxfiles=2);self.assertEqual(self.count(),2)
        offline=self.p/'offline';self.root.rename(offline);self.runscan();self.assertEqual(self.count(),2);self.assertEqual(pending(self.db),1)
        offline.rename(self.root);self.runscan();self.assertEqual(self.count(),6)
    def test_offline_other_root(self):
        other=self.p/'other';other.mkdir();self.db.add_root(str(other));self.file(1,other);self.file(1)
        offline=self.p/'offline';self.root.rename(offline);self.runscan();self.assertEqual(self.count(),1);self.assertEqual(pending(self.db),1)
        offline.rename(self.root);self.runscan();self.assertEqual(self.count(),2);self.assertEqual(pending(self.db),0)
    def test_read_rate(self):
        p=self.root/'large.txt';p.write_bytes(b'x'*200000);m=ReadMeter(2);t=time.monotonic()
        with m.open(p) as f:self.assertEqual(len(f.read()),200000)
        self.assertGreaterEqual(time.monotonic()-t,.09);self.assertEqual(m.bytes,200000)
    def test_pause_and_stop(self):
        for i in range(5):self.file(i)
        self.pause.set();t=threading.Thread(target=run_scan,args=(self.db,self.stop,self.pause,self.events.append),kwargs={'minutes':0,'mbps':0});t.start();time.sleep(.3);self.assertEqual(self.count(),0);self.pause.clear();t.join(5);self.assertFalse(t.is_alive());self.assertEqual(self.count(),5)
        self.stop.set();run_scan(self.db,self.stop,self.pause,self.events.append,minutes=0,mbps=0);self.assertEqual(self.count(),5)
    def test_abrupt_exit(self):
        for i in range(8):self.file(i)
        code='''import os,sys,threading\nfrom filesearch_explorer.FileSearch_v1_9 import Database\nfrom filesearch_explorer.registration import run_scan\ndb=Database(sys.argv[1])\n# Simulate an abrupt exit after the first file has been committed and next extraction starts.\nfrom filesearch_explorer import FileSearch_v1_9 as f\norig=f.extract\nn=[0]\ndef ex(*a,**k):\n n[0]+=1\n if n[0]==2:os._exit(77)\n return orig(*a,**k)\nf.extract=ex\nrun_scan(db,threading.Event(),threading.Event(),lambda e:None,minutes=0,mbps=0)'''
        p=subprocess.run([sys.executable,'-c',code,str(self.db.path)]);self.assertEqual(p.returncode,77);self.assertEqual(self.count(),0);self.db=Database(self.db.path);self.runscan();self.assertEqual(self.count(),8);self.assertEqual(self.db.integrity(),'ok')
    def test_read_meter(self):
        p=self.file(1);m=ReadMeter(0);text,state=extract(str(p),'.txt',100000,opener=m.open);self.assertIn('704',text);self.assertEqual(m.bytes,p.stat().st_size)
        # OOXML stream and image metadata, no OCR.
        x=self.root/'sample.docx'
        with zipfile.ZipFile(x,'w') as z:z.writestr('word/document.xml','<doc>704</doc>')
        self.assertEqual(extract(str(x),'.docx',100000,opener=m.open)[0],'704')
        from PIL import Image
        pic=self.root/'sample.png';Image.new('RGB',(10,20)).save(pic);self.assertIn('width 10',extract(str(pic),'.png',100000,opener=m.open)[0])
        from pypdf import PdfWriter
        pdf=self.root/'sample.pdf';w=PdfWriter();w.add_blank_page(width=100,height=100);w.write(pdf);self.assertIn('本文なし',extract(str(pdf),'.pdf',100000,opener=m.open)[1])
    def test_timer(self):
        for i in range(3):self.file(i)
        self.runscan(minutes=.00001);self.assertLess(self.count(),3);self.runscan();self.assertEqual(self.count(),3)
    def test_lock(self):
        with scan_lock(self.db.path):
            with self.assertRaises(OSError):
                with scan_lock(self.db.path):pass

if __name__=='__main__':unittest.main(verbosity=2)
