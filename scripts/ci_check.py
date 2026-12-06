"""Strict GUI-enabled regression runner for Windows CI and release preparation."""
import os
import unittest
import sys
from pathlib import Path


def main():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    import PySide6.QtWidgets  # missing Qt must fail CI, not skip GUI tests
    root = Path(__file__).resolve().parents[1]
    suite = unittest.defaultTestLoader.discover(str(root / 'tests'), pattern='test_*.py', top_level_dir=str(root))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    gui_skips = [(str(test), reason) for test, reason in result.skipped
                 if 'PySide6' in reason or 'GUI' in reason]
    if gui_skips:
        print('Required GUI tests skipped:', gui_skips, file=sys.stderr)
    return 0 if result.wasSuccessful() and not gui_skips else 1

if __name__ == '__main__':
    raise SystemExit(main())
