import os, tempfile, unittest, time
from pathlib import Path
from types import SimpleNamespace
from filesearch_explorer.explorer_places import list_subfolders, Favorites

class DirectoryTests(unittest.TestCase):
    def test_immediate_only_and_sorted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'B').mkdir();(p/'a').mkdir();(p/'a'/'child').mkdir();(p/'file.txt').write_text('x')
            self.assertEqual(list_subfolders(d), [('a',str(p/'a')),('B',str(p/'B'))])
    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(OSError):list_subfolders(str(Path(d)/'missing'))
    def test_no_link_follow(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'target').mkdir()
            try:(p/'link').symlink_to(p/'target',target_is_directory=True)
            except OSError:self.skipTest('symlinks unavailable')
            self.assertEqual([name for name,_ in list_subfolders(d)],['target'])

try:
    from PySide6.QtWidgets import QApplication
    from filesearch_explorer.explorer import PlacesList, button
except ImportError:
    QApplication=None

@unittest.skipIf(QApplication is None,'PySide6 unavailable')
class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');cls.app=QApplication.instance() or QApplication([])
    def test_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'child').mkdir();(root/'child'/'nested').mkdir();f=Favorites(root/'favorites.json');f.add(d)
            nav=PlacesList(SimpleNamespace(session=SimpleNamespace(favorites=f),navigate=lambda p:None));self.assertEqual(nav.topLevelItemCount(),3)
            group=nav.groups['お気に入り'];node=group.child(0)
            def wait_for(item):
                deadline=time.monotonic()+5
                while item.data(0,nav.STATE)=='loading' and time.monotonic()<deadline:
                    self.app.processEvents();nav.poll_folders();time.sleep(.01)
                self.assertEqual(item.data(0,nav.STATE),'loaded')
            node.setExpanded(True);wait_for(node);child=node.child(0);self.assertEqual(child.text(0),'child');child.setExpanded(True);wait_for(child);self.assertEqual(child.child(0).text(0),'nested')
            group.setExpanded(False);group.setExpanded(True);self.assertTrue(node.isExpanded());self.assertTrue(child.isExpanded());node.setExpanded(False);node.setExpanded(True);self.assertTrue(child.isExpanded())
            f.remove(d);nav.refresh();self.assertEqual(group.childCount(),0);nav.close();nav.deleteLater()
    def test_small_buttons(self):
        b=button('◀',lambda:None);self.assertEqual((b.width(),b.height()),(24,24));b.deleteLater()
    def test_toolbar_menu(self):
        from filesearch_explorer.explorer import Window
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as d:
            session=SimpleNamespace(favorites=Favorites(Path(d)/'favorites.json'),status='待機中',new_window=Mock(),show_manager=Mock())
            w=Window(session,d)
            try:
                t=w.current();b=t.file_menu_button
                self.assertEqual((b.width(),b.height()),(24,24))
                self.assertIs(t.layout().itemAt(0).layout().itemAt(0).widget(),b)
                self.assertIs(b.menu(),w.file_menu)
                self.assertEqual(len(w.file_menu.actions()),11)
                self.assertTrue(all(a in w.actions() for a in w.file_menu.actions()))
                self.assertEqual(w.file_menu.actions()[1].shortcut().toString(),'Ctrl+T')
                w.file_menu.actions()[1].trigger();self.assertEqual(w.tabs.count(),2)
                self.assertIs(w.current().file_menu_button.menu(),w.file_menu)
                w.file_menu.actions()[-1].trigger();session.show_manager.assert_called_once()
            finally:
                for i in range(w.tabs.count()):w.tabs.widget(i).dispose()
                w.deleteLater()
