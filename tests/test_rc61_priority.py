import codecs
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from filesearch_explorer.FileSearch_v1_9 import Database, read_text
from filesearch_explorer.registration import run_scan


class PriorityFixTests(unittest.TestCase):
    def test_text_encoding(self):
        expected = '見積書'
        for data in (
            expected.encode('cp932'),
            expected.encode('utf-8'),
            expected.encode('utf-8-sig'),
            codecs.BOM_UTF16_LE + expected.encode('utf-16-le'),
            codecs.BOM_UTF16_BE + expected.encode('utf-16-be'),
        ):
            with self.subTest(data=data):
                self.assertEqual(read_text('a.txt', 1024, lambda *_: io.BytesIO(data)),
                                 (expected, '解析済み'))
        self.assertEqual(read_text('a.txt', 1024, lambda *_: io.BytesIO(b'A\x00B')),
                         ('', 'バイナリ・本文未解析'))

    def test_scoped_rescan_repairs_body_and_preserves_other_files(self):
        with TemporaryDirectory() as temporary:
            parent = Path(temporary)
            root = parent / 'source'
            selected = root / 'selected'
            selected.mkdir(parents=True)
            affected = selected / 'affected.txt'
            changed = selected / 'changed.txt'
            outside = root / 'outside.txt'
            affected.write_bytes('見積書'.encode('cp932'))
            changed.write_text('oldmarker', encoding='utf-8')
            outside.write_text('outsidemarker', encoding='utf-8')
            original = affected.read_bytes()
            db = Database(parent / 'index.db')
            db.add_root(str(root))
            rid = db.roots()[0]['id']

            def scan(**kwargs):
                return run_scan(db, Event(), Event(), lambda _: None, minutes=0, **kwargs)

            real_reader = read_text

            def previous_decoder(path, maxb, opener):
                if Path(path) == affected:
                    return original.decode('utf-16'), '解析済み'
                return real_reader(path, maxb, opener)

            with patch('filesearch_explorer.FileSearch_v1_9.read_text', side_effect=previous_decoder):
                scan()
            self.assertEqual(db.search('見積書', with_total=True)[1], 0)
            changed.write_text('replacementmarker', encoding='utf-8')
            outside.write_text('outsidechangedmarker', encoding='utf-8')
            scan()
            self.assertEqual(db.search('oldmarker', with_total=True)[1], 1)

            scan(scope=(rid, str(selected)), maxfiles=1)
            db = Database(db.path)
            scan(scope=(rid, str(selected)))
            for query, count in (
                ('見積書', 1), ('replacementmarker', 1), ('oldmarker', 0),
                ('outsidemarker', 1), ('outsidechangedmarker', 0),
            ):
                self.assertEqual(db.search(query, with_total=True)[1], count, query)
            self.assertEqual(affected.read_bytes(), original)
            self.assertEqual(db.integrity(), 'ok')

            changed.write_text('unreadablemarker', encoding='utf-8')
            with patch('filesearch_explorer.FileSearch_v1_9.extract', return_value=('', '解析失敗')):
                result = scan(scope=(rid, str(selected)))
            self.assertEqual(result[2], 2)
            self.assertEqual(db.search('replacementmarker', with_total=True)[1], 1)
