import ast, unittest, queue
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import threading

# Execute the exact selection/request methods without Qt, with controlled view objects.
source=ast.parse((Path(__file__).resolve().parents[1] / 'src/filesearch_explorer/explorer.py').read_text(encoding='utf-8'))
cls=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='BrowserTab')
methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in ('selected_paths','preview_request','path_at')]
ns={'threading':threading,'load_preview':Mock(return_value={'filename':'a.txt'}),'Qt':SimpleNamespace(ItemDataRole=SimpleNamespace(UserRole=256))}
exec(compile(ast.Module(body=methods,type_ignores=[]),'<methods>','exec'),ns)
class PreviewSelectionTests(unittest.TestCase):
    def tab(self,search=False,paths=('a.txt',)):
        t=SimpleNamespace();t.fs=Mock();t.fs.filePath.side_effect=lambda ix:ix.path
        rows=[]
        for p in paths:
            ix=Mock();ix.path=p;ix.isValid.return_value=True;ix.siblingAtColumn.return_value.data.return_value=p;rows.append(ix)
        t.view=Mock();t.view.model.return_value=Mock() if search else t.fs;t.view.selectionModel.return_value.selectedRows.return_value=rows
        t.preview=Mock();t.preview.isHidden.return_value=False;t.preview_text=Mock();t.preview_busy=False;t.preview_serial=1;t.active=('needle',{}) if search else None;t.session=SimpleNamespace(db=object());t.preview_inbox=queue.Queue()
        for name in ('selected_paths','preview_request','path_at'):setattr(t,name,ns[name].__get__(t))
        return t
    def test_browse_and_search(self):
        for search in (False,True):
            t=self.tab(search);t.preview_request();self.assertEqual(t.preview_inbox.get(timeout=3),(1,{'filename':'a.txt'},None));ns['load_preview'].assert_called_with(t.session.db,'a.txt','needle' if search else '')
    def test_multiple_or_none(self):
        for paths in ((),('a','b')):
            t=self.tab(paths=paths);t.preview_request();self.assertFalse(t.preview_busy);self.assertTrue(t.preview_inbox.empty())
    def test_hidden(self):
        t=self.tab();t.preview.isHidden.return_value=True;t.preview_request();t.view.selectionModel.assert_not_called()
