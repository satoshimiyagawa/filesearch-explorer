"""Check that a portable build starts and can open a local index."""
import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import time

from filesearch_explorer.FileSearch_v1_9 import DB_NAME


def inspect(db):
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as connection:
        assert connection.execute('PRAGMA quick_check').fetchone() == ('ok',)
        return tuple(connection.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
                     for table in ('search_roots', 'files'))


def smoke(executable, existing=None):
    with TemporaryDirectory(prefix='filesearch-frozen-') as temporary:
        work = Path(temporary)
        distribution = work / 'portable'
        shutil.copytree(executable.parent, distribution)
        db = distribution / DB_NAME
        expected = (0, 0)
        assert not db.exists(), 'The build contains an index'
        if existing is not None:
            with closing(sqlite3.connect(existing.as_uri() + '?mode=ro', uri=True)) as source:
                with closing(sqlite3.connect(db)) as copy:
                    source.backup(copy)
            expected = inspect(db)
        with subprocess.Popen([str(distribution / executable.name), '--portable-db'],
                              cwd=work, creationflags=subprocess.CREATE_NO_WINDOW) as process:
            try:
                deadline = time.monotonic() + 20
                while not (distribution / (DB_NAME + '.explorer.lock')).exists() or not db.exists():
                    if process.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError('Portable app did not start')
                    time.sleep(.1)
                time.sleep(1)
                if process.poll() is not None:
                    raise RuntimeError('Portable app exited during startup')
                assert inspect(db) == expected, 'Index row counts changed'
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)
        print(f'Portable DB: {expected[0]} roots, {expected[1]} files, quick_check ok')


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('executable', type=lambda value: Path(value).resolve(strict=True))
    args.add_argument('--existing-db', type=lambda value: Path(value).resolve(strict=True))
    args = args.parse_args()
    smoke(args.executable, args.existing_db)
