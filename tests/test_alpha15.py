import unittest
from scripts.release_tools import lock_text

class LockRequirements(unittest.TestCase):
    def test_regex_required(self):
        names = ['PySide6','pypdf','Pillow','defusedxml','cryptography','pyinstaller','pip-audit']
        def report(names):
            return {'install':[{'metadata':{'name':n,'version':'1.2.3'},'download_info':{'url':'https://files.pythonhosted.org/a.whl','archive_info':{'hashes':{'sha256':'a'*64}}}} for n in names]}
        with self.assertRaisesRegex(ValueError,'Incomplete resolution'):
            lock_text(report(names))
        self.assertIn('regex==1.2.3', lock_text(report(names+['regex'])))
