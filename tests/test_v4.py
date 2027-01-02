import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from is_even_from_2026 import ParityEngine
from is_even_from_2026.catalog import Catalog
from is_even_from_2026.layout import Layout
from is_even_from_2026.migration import migrate
from is_even_from_2026.writer import generate


class MigrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.layout = Layout(self.root / "numbers", 10000, 5)
        self.backup = self.root / "backup"
        list(generate(self.scan().old.missing(13), 1))

    def scan(self):
        return Catalog.scan(self.layout)

    def test_compressed_copy_matches_recompression(self):
        from is_even_from_2026.migration import _compressed_parts
        catalog = self.scan()
        def require_fast(sources):
            parts = _compressed_parts(sources)
            self.assertIsNotNone(parts)
            return parts
        with patch("is_even_from_2026.migration._compressed_parts", require_fast):
            migrate(catalog, self.backup, 1, 1)
        target = catalog.new.layout.canonical(0)
        fast = target.read_bytes()
        target.unlink()
        for i in range(5):
            p = self.layout.canonical(i)
            (self.backup / "0" / p.name).rename(p)
        with patch("is_even_from_2026.migration._compressed_parts", return_value=None):
            migrate(self.scan(), self.backup, 1, 1)
        self.assertEqual(fast, target.read_bytes())

    def test_bad_compressed_payload_never_published(self):
        import zipfile
        import zlib
        from is_even_from_2026.migration import _compressed_parts
        def corrupt(sources):
            parts = _compressed_parts(sources)
            first = bytearray(parts[0])
            first[100] ^= 0x80
            parts[0] = first
            return parts
        with patch("is_even_from_2026.migration._compressed_parts", corrupt):
            with self.assertRaises((ValueError, zipfile.BadZipFile, zlib.error)):
                migrate(self.scan(), self.backup, 1, 1)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.scan().new.layout.canonical(0).exists())
        self.assertEqual(len(self.scan().old.folders), 13)

    def test_threads_resume_and_tail(self):
        original = self.layout.canonical(0).read_bytes()
        migrate(self.scan(), self.backup, 2, dry_run=True)
        self.assertFalse(self.backup.exists())
        migrate(self.scan(), self.backup, 2)
        c = self.scan()
        self.assertEqual((c.units, c.holes, len(c.new.folders)), (13, 0, 2))
        self.assertEqual(list(c.migrations()), [])
        self.assertEqual((self.backup / "0/0.zip").read_bytes(), original)
        self.assertEqual([x[:2] for x in c.tasks(3)],
                         [(130000, 10000), (140000, 10000), (150000, 50000)])
        engine = ParityEngine(layout=self.layout)
        ns = [-49999, 50000, 99999, 100000, 129999, 50000]
        self.assertEqual(engine.is_even_many(ns), [n % 2 == 0 for n in ns])
        self.assertTrue(engine.is_odd(-49999))
        self.assertEqual(len(list(c.archives())), 5)

    def test_resume_after_partial_backup(self):
        rename = Path.rename
        def fail_second(path, dest):
            if path.name == "10000.zip":
                raise OSError("interrupted")
            return rename(path, dest)
        with patch.object(Path, "rename", fail_second), self.assertRaises(OSError):
            migrate(self.scan(), self.backup, 1, 1)
        self.assertTrue(ParityEngine(layout=self.layout).is_even(0))
        migrate(self.scan(), self.backup, 1, 1)
        self.assertEqual(len(list(self.backup.rglob("*.zip"))), 5)
        self.assertEqual(self.scan().units, 13)

    def test_corruption_stops_before_backup(self):
        self.layout.canonical(1).write_bytes(b"broken")
        from zipfile import BadZipFile
        with self.assertRaises(BadZipFile):
            migrate(self.scan(), self.backup, 1, 1)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.scan().new.layout.canonical(0).exists())
        self.assertEqual(len(self.scan().old.folders), 13)

    def test_remote_fallback(self):
        migrate(self.scan(), self.backup, 1, 1)
        path = self.scan().new.layout.canonical(0)
        data = path.read_bytes()
        path.unlink()
        def opener(url, timeout):
            if "/v4/" in url:
                return io.BytesIO(data)
            raise HTTPError(url, 404, "missing", {}, None)
        engine = ParityEngine(layout=self.layout, fetch=True, opener=opener)
        self.assertTrue(engine.is_even(40000))
        self.assertGreaterEqual(engine.cache_info().payload_bytes, len(data))

    def test_conflict(self):
        dest = self.backup / "0/0.zip"
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b"previous")
        with self.assertRaises(FileExistsError):
            migrate(self.scan(), self.backup, 1, 1)
        self.assertEqual(dest.read_bytes(), b"previous")
        self.assertTrue(self.layout.canonical(0).exists())

    def test_generation_checkpoint(self):
        from is_even_from_2026.session import plan
        state = self.root / "plan.json"
        tasks = plan(self.scan(), 3, False, state, False)
        list(generate(tasks[:1], 1))
        self.assertEqual(plan(self.scan(), 3, False, state, False), tasks[1:])

    def test_repair_keeps_original(self):
        from is_even_from_2026.session import verify_next
        p = self.layout.canonical(0)
        p.write_bytes(b"bad")
        verify_next(self.scan(), self.root)
        self.assertEqual((self.root / "damaged/0/0.zip").read_bytes(), b"bad")
        self.assertTrue(ParityEngine(layout=self.layout).is_even(9998))

    def test_index_recovers_and_tracks_truncation(self):
        index = self.layout.root / ".inventory.sqlite"
        index.write_bytes(b"broken index")
        self.assertEqual(self.scan().units, 13)
        self.layout.canonical(1).write_bytes(b"")
        self.assertEqual(self.scan().holes, 1)

    def test_persistent_download_cache(self):
        path = self.layout.canonical(0)
        payload = path.read_bytes()
        path.unlink()
        def opener(url, timeout):
            return io.BytesIO(payload)
        opts = dict(layout=self.layout, fetch=True, cache_dir=self.root / "cache")
        self.assertTrue(ParityEngine(opener=opener, **opts).is_even(0))
        def unexpected(*args, **kwargs):
            self.fail("Unexpected network access")
        self.assertTrue(ParityEngine(opener=unexpected, **opts).is_even(2))

    def test_alignment_of_both_layouts(self):
        migrate(self.scan(), self.backup, 1, 1)
        c = self.scan()
        for path in (c.new.path(0), c.old.path(5)):
            misplaced = path.parent.parent / "9" / path.name
            misplaced.parent.mkdir()
            path.rename(misplaced)
        self.scan().align()
        self.assertTrue(c.new.path(0).exists())
        self.assertTrue(c.old.path(5).exists())
        self.assertEqual(self.scan().holes, 0)

    def test_promote_and_extend(self):
        from is_even_from_2026.finalize import finalize
        from is_even_from_2026.writer import extend_tail
        engine = ParityEngine(layout=self.layout)
        migrate(self.scan(), self.backup, 2)
        finalize(self.layout, self.backup)
        self.assertFalse((self.layout.root / "v4").exists())
        self.assertFalse(engine.is_even(129999))
        self.assertTrue(ParityEngine(layout=self.layout).is_even(40000))
        c = self.scan()
        self.assertEqual((c.units, c.holes, c.partial), (13, 0, 3))
        self.assertEqual(len(list(c.archives())), 3)
        from maintenance import report
        self.assertIn("First missing integer: 130,000", report(c, 0, 0))
        self.assertEqual(next(c.tasks(1))[0], 100000)
        self.assertEqual(list(c.tasks(1, True)), [])
        extend_tail(c.new.path(2), 30000, 50000)
        self.assertEqual(self.scan().units, 15)
        self.assertTrue(engine.is_even(149998))
        finalize(self.layout, self.backup)

    def test_resume_directory_promotion(self):
        from is_even_from_2026.finalize import finalize
        migrate(self.scan(), self.backup, 1)
        rename = Path.rename
        def fail_second(p, dest):
            if p == self.layout.root / "v4" / "1":
                raise OSError("interrupted")
            return rename(p, dest)
        with patch.object(Path, "rename", fail_second), self.assertRaises(OSError):
            finalize(self.layout, self.backup)
        finalize(self.layout, self.backup)
        self.assertEqual(self.scan().units, 13)
        self.assertFalse((self.layout.root / "v4").exists())

    def test_identical_existing_backup(self):
        dest = self.backup / "0/0.zip"
        dest.parent.mkdir(parents=True)
        data = self.layout.canonical(0).read_bytes()
        dest.write_bytes(data)
        migrate(self.scan(), self.backup, 1, 1)
        self.assertEqual(dest.read_bytes(), data)
        self.assertEqual(len(list(self.backup.rglob("0.zip"))), 2)

    def test_fast_audit_rejects_modified_literal(self):
        from is_even_from_2026.archive import _audit_lines, _template
        data = _template().replace(b"@", b"123")
        _audit_lines(io.BytesIO(data), "test", 1230000, 10000)
        with self.assertRaises(ValueError):
            _audit_lines(io.BytesIO(data.replace(b"True", b"Fals", 1)), "test", 1230000, 10000)
