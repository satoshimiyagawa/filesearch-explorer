import tempfile,unittest
from pathlib import Path
from filesearch_explorer.explorer_core import add_search_root
from filesearch_explorer.FileSearch_v1_9 import Database

class RootTests(unittest.TestCase):
 def test_add_duplicate_covered_disabled(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);a=p/'a';a.mkdir();b=a/'b';b.mkdir();c=p/'ab';c.mkdir();db=Database(p/'db')
   self.assertEqual(add_search_root(db,a)[0],'added');self.assertEqual(add_search_root(db,a)[0],'exists');self.assertEqual(add_search_root(db,b)[0],'covered');self.assertEqual(add_search_root(db,c)[0],'added')
   db.toggle(db.roots()[0]['id']);self.assertEqual(add_search_root(db,a)[0],'disabled');self.assertEqual(len(db.roots()),2);self.assertEqual(db.search('anything',with_total=True)[1],0)
 def test_invalid(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);db=Database(p/'db');f=p/'file.txt';f.write_text('x')
   with self.assertRaises(ValueError):add_search_root(db,f)
   self.assertEqual(len(db.roots()),0)

try:
 from PySide6.QtWidgets import QApplication
 from filesearch_explorer.explorer import Window
except ImportError:
 QApplication=None

@unittest.skipIf(QApplication is None,'PySide6 unavailable')
class PanelTests(unittest.TestCase):
 def test_toggle_preserves_tree(self):
  import os
  from types import SimpleNamespace
  from filesearch_explorer.explorer_places import Favorites
  os.environ.setdefault('QT_QPA_PLATFORM','offscreen');app=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as d:
   session=SimpleNamespace(favorites=Favorites(Path(d)/'favorites.json'),status='待機中')
   w=Window(session,d);t=w.current();group=t.places.groups['標準フォルダ'];group.setExpanded(False)
   try:
    t.toggle_places();self.assertTrue(t.places.isHidden());self.assertEqual(t.panel_button.text(),'▶')
    t.toggle_places();self.assertFalse(t.places.isHidden());self.assertFalse(group.isExpanded());self.assertEqual(t.panel_button.text(),'◀')
   finally:t.dispose();w.deleteLater()
