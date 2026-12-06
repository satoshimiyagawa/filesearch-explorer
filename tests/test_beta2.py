"""Regression tests for process startup cost; no user files accessed."""
import subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class StartupTests(unittest.TestCase):
    def check(self, code):
        subprocess.run([sys.executable, '-c', code], cwd=ROOT, check=True, timeout=30)

    def test_parser_engine_import_is_lightweight(self):
        self.check("import sys; before=set(sys.modules); from filesearch_explorer import FileSearch_v1_9; assert not any(n.startswith(('pypdf','PIL','PySide6')) for n in set(sys.modules)-before)")

    def test_spawn_launcher_does_not_load_gui(self):
        self.check("import sys, runpy; runpy.run_module('filesearch_explorer.launcher', run_name='__mp_main__'); assert 'filesearch_explorer.explorer' not in sys.modules; assert 'PySide6' not in sys.modules")

    def test_entrypoint_used_by_build_and_run(self):
        self.assertIn('launcher.py', (ROOT/'scripts/build_Explorer_EXE.py').read_text())
        self.assertIn('-m filesearch_explorer.launcher', (ROOT/'run_Explorer.bat').read_text())
