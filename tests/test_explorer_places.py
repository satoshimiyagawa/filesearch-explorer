import unittest,tempfile
from pathlib import Path
from filesearch_explorer.explorer_places import Favorites,defaults
class PlacesTests(unittest.TestCase):
    def test_save_reload_remove(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'prefs.json';f=Favorites(p);f.add(d);f.add(d);self.assertEqual(Favorites(p).items,[d]);f.remove(d);self.assertEqual(Favorites(p).items,[])
    def test_defaults(self):
        self.assertTrue(any(n=='デスクトップ' for n,p in defaults()))
    def test_relative(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):Favorites(Path(d)/'f.json').add('relative')
if __name__=='__main__':unittest.main()
