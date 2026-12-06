"""Benchmark mixed metadata and compressed text using a disposable synthetic DB."""
import argparse
import json
import platform
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

from filesearch_explorer.FileSearch_v1_9 import Database, folder_id, norm_path, norm_text, pack_body
from filesearch_explorer.preview_core import load_preview
from filesearch_explorer.regex_search import RegexError


def measure(size, samples):
    with tempfile.TemporaryDirectory(prefix='fs-mixed-') as directory:
        base = Path(directory)
        root = base / 'synthetic'
        root.mkdir()
        db = Database(base / 'index.db')
        db.add_root(str(root))
        started = time.perf_counter()

        with db.connect() as connection:
            folders = [root / f'project_{index:03d}' for index in range(100)]
            ids = [folder_id(connection, str(folder), str(folder / 'fixture'), 'fixture')
                   for folder in folders]

            def rows():
                for index in range(size):
                    has_body = index % 20 == 0
                    extension = '.txt' if has_body else '.dll'
                    name = f'sample_{index:07d}{extension}'
                    folder = index % len(folders)
                    body = ''
                    if has_body:
                        text = (f'合成文書、測量報告、部品番号 FSX-{index:07d}。'
                                + '検証用の日本語本文と synthetic document content。' * 24)
                        body = pack_body(norm_text(text), True)
                    yield (name, ids[folder], norm_path(folders[folder] / name),
                           extension, index, len(body), norm_text(name), body)

            connection.executemany(
                'INSERT INTO files(root_id, filename, folder_id, normalized_path, extension, '
                'modified, size, name_search, content_search) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)',
                rows(),
            )
        seed_seconds = time.perf_counter() - started
        with db.connect() as connection:
            connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            count, packed, body_bytes = connection.execute(
                "SELECT count(*), sum(typeof(content_search)='blob'), sum(length(content_search)) FROM files"
            ).fetchone()
        body_count = (size + 19) // 20
        assert count == size and packed == body_count

        def timed_search(query, filters, expected, offset=0):
            durations = []
            try:
                for _ in range(samples):
                    started = time.perf_counter()
                    page, total = db.search(query, limit=200, offset=offset, filters=filters, with_total=True)
                    durations.append(round((time.perf_counter() - started) * 1000, 2))
                    assert total == expected
                    assert len(page) == min(200, max(0, expected - offset))
            except RegexError as error:
                return {'status': 'regex_error', 'message': str(error), 'samples_ms': durations}
            return {'status': 'ok', 'total': expected, 'offset': offset,
                    'median_ms': statistics.median(durations), 'samples_ms': durations}

        results = {
            'body_phrase': timed_search('測量報告', {'match': '本文'}, body_count),
            'single_body': timed_search('fsx-0000000', {'match': '本文'}, 1),
            'body_regex_txt': timed_search(r'fsx-\d{7}', {'regex': True, 'extension': 'txt'}, body_count),
            'body_regex_all': timed_search(r'fsx-\d{7}', {'regex': True}, body_count),
            'dll_first_page': timed_search('', {'extension': 'dll', 'sort': '更新日時'}, size - body_count),
            'dll_deep_page': timed_search('', {'extension': 'dll', 'sort': '更新日時'},
                                          size - body_count, (size - body_count) // 2),
        }
        started = time.perf_counter()
        preview = load_preview(db, folders[0] / 'sample_0000000.txt', '測量報告')
        preview_ms = round((time.perf_counter() - started) * 1000, 2)
        assert preview['count'] == 1 and 'fsx-0000000' in preview['opening']
        with db.connect() as connection:
            connection.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
        return {'platform': platform.system(), 'python': platform.python_version(),
                'sqlite': sqlite3.sqlite_version, 'rows': size, 'compressed_rows': packed,
                'stored_body_bytes': body_bytes, 'db_bytes': db.path.stat().st_size,
                'seed_seconds': round(seed_seconds, 3), 'search': results,
                'preview_ms': preview_ms, 'fts_integrity': 'ok', 'integrity': db.integrity()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rows', type=int, default=1_000_000)
    parser.add_argument('--samples', type=int, default=3)
    options = parser.parse_args()
    if not 20 <= options.rows <= 1_000_000 or not 1 <= options.samples <= 5:
        parser.error('rows must be 20..1000000 and samples 1..5')
    print(json.dumps(measure(options.rows, options.samples), ensure_ascii=False, indent=2))
