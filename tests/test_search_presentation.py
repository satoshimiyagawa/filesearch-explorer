import unittest, tempfile, threading
from pathlib import Path
from filesearch_explorer.search_presentation import MATCH_CHOICES, ICON_STYLES, icon_key
from filesearch_explorer.FileSearch_v1_9 import Database
from filesearch_explorer.registration import run_scan

class SearchPresentationTests(unittest.TestCase):
    def test_icon_groups(self):
        for exts,key in [(('xlsx','.XLSM','xls'),'excel'),(('docx','docm'),'word'),(('pptx','pptm'),'powerpoint'),(('pdf',),'pdf'),(('bmp','heic','jpg'),'image'),(('txt','log'),'text'),((None,'unknown'),'other')]:
            for ext in exts:self.assertEqual(icon_key(ext),key)
        self.assertEqual(len({v[0] for v in ICON_STYLES.values()}),len(ICON_STYLES));self.assertEqual(icon_key('csv'),'data')
    def test_match_filters(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);root=p/'root';root.mkdir();sub=root/'704-folder';sub.mkdir()
            (root/'704.txt').write_text('test');(sub/'path.txt').write_text('test');(root/'body.txt').write_text('704')
            db=Database(p/'db');db.add_root(str(root));run_scan(db,threading.Event(),threading.Event(),lambda e:None,minutes=0,mbps=0)
            for choice,total in zip(MATCH_CHOICES,(3,1,1,1,0,0)):
                rows,n=db.search('704',filters={'match':choice},with_total=True)
                self.assertEqual(n,total,choice)
                if choice!='すべて':self.assertTrue(all(r['match']==choice for r in rows))
            self.assertEqual(db.search('704',filters={'match':'本文','type':'PDF'},with_total=True)[1],0)

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication=None

@unittest.skipIf(QApplication is None,'PySide6 unavailable')
class SearchPresentationQtTests(unittest.TestCase):
    def test_icons_and_filter(self):
        import os
        from types import SimpleNamespace
        from unittest.mock import Mock
        from filesearch_explorer.explorer import Window
        from filesearch_explorer.explorer_places import Favorites
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            session=SimpleNamespace(favorites=Favorites(Path(d)/'favorites.json'),status='待機中',new_window=Mock(),show_manager=Mock())
            w=Window(session,d);t=w.current()
            try:
                self.assertEqual([t.match.itemData(i) for i in range(t.match.count())],list(MATCH_CHOICES))
                self.assertTrue(all(not x.isNull() for x in t.result_icons.values()))
                from filesearch_explorer.file_types import GROUPS
                self.assertTrue(set(GROUPS)<={t.kind.itemText(i) for i in range(t.kind.count())});self.assertTrue(t.ext_filter.isHidden());t.kind.setCurrentText('拡張子指定…');self.assertFalse(t.ext_filter.isHidden());t.ext_filter.setText('step');t.run_search=Mock();t.query.setText('sample');t.search();self.assertEqual(t.active[1]['extension'],'step');t.kind.setCurrentText('すべて')
                t.run_search=Mock();t.active=('704',{'type':'XLSM','match':'すべて'});t.page=3;t.match.setCurrentIndex(3)
                self.assertEqual(t.active,('704',{'type':'XLSM','match':'本文'}));self.assertEqual(t.page,0);t.run_search.assert_called_once()
            finally:t.dispose();w.deleteLater()
