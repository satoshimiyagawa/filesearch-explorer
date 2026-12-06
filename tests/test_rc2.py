import unittest, tempfile, subprocess
from pathlib import Path
from unittest.mock import patch
from scripts import release_tools as tools
from scripts import release_driver as driver

class RC2Tests(unittest.TestCase):
    def test_version_specific_lock(self):
        self.assertEqual(len({tools.lock_name((3,n)) for n in range(12,16)}),4)
        with self.assertRaises(ValueError): tools.lock_name((3,11))
    def test_target_header(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/tools.lock_name((3,15))
            names=['pyside6','pypdf','pillow','defusedxml','cryptography','pyinstaller','pip-audit','regex']
            rows=''.join(f'{n}==1.2.3 --hash=sha256:'+ 'a'*64+'\n' for n in names)
            p.write_text(tools.lock_header((3,15))+'\n'+rows)
            self.assertEqual(len(tools.validate_lock(p,(3,15))),64)
            with self.assertRaises(ValueError): tools.validate_lock(p,(3,12))
            p.write_text(tools.lock_header((3,12))+'\n'+rows)
            with self.assertRaises(ValueError): tools.validate_lock(p,(3,15))
    def test_resolver_failure_stops(self):
        with tempfile.TemporaryDirectory() as d, patch.object(tools,'target'), patch.object(tools,'LOCK',Path(d)/'missing'), patch.object(tools,'resolve',side_effect=subprocess.CalledProcessError(1,'pip')), patch.object(driver,'run') as run:
            with self.assertRaises(subprocess.CalledProcessError): driver.prepare()
            run.assert_not_called()
    def test_no_approval_without_lock(self):
        with tempfile.TemporaryDirectory() as d, patch.object(tools,'target'), patch.object(tools,'LOCK',Path(d)/'missing'), patch.object(tools,'resolve') as resolve, patch.object(driver,'run') as run:
            with self.assertRaises(ValueError): driver.prepare(True)
            resolve.assert_not_called();run.assert_not_called()
