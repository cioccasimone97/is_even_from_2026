import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import generator
from is_even_from_2026.archive import audit, lookup
from is_even_from_2026.inventory import Inventory
from is_even_from_2026.layout import Layout
from is_even_from_2026.writer import generate
import is_even_from_2026 as parity


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_round_trip_and_resume(self):
        tasks = list(generator.missing_modules(self.base, 4, 5, 2))
        for index in (0, 2, 3):
            generator.write_module(tasks[index])
        missing = list(generator.missing_modules(self.base, 2, 5, 2))
        self.assertEqual([task[0] for task in missing], [5, 20])
        generator.write_module(missing[0])
        with patch.object(parity, "DEFAULT", Layout(self.base, 5, 2)):
            for number in range(20):
                self.assertIs(parity.is_even(number), number % 2 == 0)

    def test_interrupted_write(self):
        task = next(generator.missing_modules(self.base, 1, 5, 2))
        with patch("is_even_from_2026.writer.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                generator.write_module(task)
        self.assertEqual(list(task[2].iterdir()), [])
        self.assertEqual(next(generator.missing_modules(self.base, 1, 5, 2)), task)

    def test_legacy_zip_is_data(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as inner:
            inner.writestr("0.py", "raise RuntimeError('must never execute')\n"
                           "def is_even(number: int) -> bool:\n"
                           "    if number == 0: return True\n"
                           "    if number == 1: return False or True\n")
        path = self.base / "0.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as outer:
            outer.writestr("0.zip", data.getvalue())
        with path.open("rb") as stream:
            self.assertIs(lookup(stream, 0, 0), True)
            with self.assertRaises(ValueError):
                lookup(stream, 0, 1)
        with self.assertRaises(ValueError):
            audit(path, 2)
        self.assertEqual(list(self.base.iterdir()), [path])

    def test_signed_inputs_and_missing_archive(self):
        generator.write_module((0, 5, self.base / "0"))
        with patch.object(parity, "DEFAULT", Layout(self.base, 5, 2)):
            self.assertIs(parity.is_even(-2), True)
            self.assertIs(parity.is_even(-3), False)
            with self.assertRaises(TypeError):
                parity.is_even("2")
            with self.assertRaises(FileNotFoundError):
                parity.is_even(5)
            data = (self.base / "0/0.zip").read_bytes()
            (self.base / "0/0.zip").unlink()
            with patch.object(parity, "urlopen", return_value=io.BytesIO(data)) as get:
                self.assertIs(parity.is_even(-3, fetch=True), False)
                self.assertIs(parity.is_even(2, fetch=True), True)
                self.assertIs(parity.is_even(2, fetch=True), True)
                self.assertGreater(parity.cache_info().hits, 0)
                get.assert_called_once()
            self.assertFalse((self.base / "0/0.zip").exists())
            parity.clear_cache()
            with patch.object(parity, "urlopen", return_value=io.BytesIO(b"bad")):
                with self.assertRaises(zipfile.BadZipFile):
                    parity.is_even(0, fetch=True)

    def test_inventory_and_manual_audit(self):
        layout = Layout(self.base, 5, 2)
        tasks = Inventory.scan(layout).missing(4)
        self.assertEqual(list(generate(tasks, 1)), [0, 5, 10, 15])
        layout.canonical(1).unlink()
        moved = self.base / "0/10.zip"
        layout.canonical(2).rename(moved)
        inventory = Inventory.scan(layout)
        self.assertEqual(inventory.holes, 1)
        self.assertEqual(inventory.alternate_locations(), {2: "0"})
        self.assertEqual(inventory.path(2), moved)
        audit(moved, 5)
        with patch("is_even_from_2026.layout.locations", return_value={"2": "0"}):
            self.assertEqual(layout.resolve(2), moved)
            generator.write_module((10, 5, self.base / "1"))
            self.assertEqual(layout.resolve(2), layout.canonical(2))
        self.assertEqual(Inventory.scan(layout).duplicates, 1)

    def test_dry_run_never_publishes(self):
        empty = Inventory(Layout(self.base, 5, 2))
        with patch("generator.exclusive"), patch("generator.check_checkout"), patch("generator.Inventory.scan", return_value=empty):
            with patch("generator.publish") as publish, patch("generator.generate") as generate_mock:
                generator.generate_progressive_modules(True, count=1, dry_run=True)
                generator.generate_progressive_modules(True, gaps_only=True)
                publish.assert_not_called()
                generate_mock.assert_not_called()
        self.assertEqual(list(self.base.iterdir()), [])

    def test_empty_archive_is_missing(self):
        layout = Layout(self.base, 5, 2)
        layout.canonical(0).parent.mkdir()
        layout.canonical(0).touch()
        self.assertEqual(next(Inventory.scan(layout).missing(1))[0], 0)

    def test_split_search(self):
        from is_even_from_2026.archive import search
        with patch("is_even_from_2026.archive.CHUNK", 7):
            data = b"# if number == 12: return False\n    if number == 12: return True"
            self.assertTrue(search(io.BytesIO(data), 12))

    def test_bad_parity_and_bool(self):
        from is_even_from_2026.archive import search
        with self.assertRaises(TypeError):
            parity.is_even(True)
        with self.assertRaises(ValueError):
            search(io.BytesIO(b"if number == 2: return False"), 2)

    def test_batch(self):
        layout = Layout(self.base, 5, 2)
        list(generate(Inventory.scan(layout).missing(2), 1))
        with patch.object(parity, "DEFAULT", layout):
            self.assertEqual(parity.is_even_many([5, -2, 0, 5, 4]), [False, True, True, False, True])
            self.assertEqual(parity.is_even_many([]), [])

    def test_v3_boundary_and_tail(self):
        layout = Layout(self.base, 10003, 2)
        generator.write_module((0, layout.width, self.base / "0"))
        audit(layout.canonical(0), layout.width)
        with patch.object(parity, "DEFAULT", layout):
            self.assertTrue(parity.is_even(10000))
            self.assertEqual(parity.is_even_many([9999, 10000, 10002]), [False, True, True])

    def test_inventory_detects_corrupt_nonempty_file(self):
        layout = Layout(self.base, 5, 2)
        path = layout.canonical(0)
        path.parent.mkdir()
        path.write_bytes(b"bad")
        bad = list(Inventory.scan(layout).invalid())
        self.assertEqual([item[0] for item in bad], [path])
        self.assertEqual(path.read_bytes(), b"bad")

    def test_index_and_manifest(self):
        from is_even_from_2026.layout import compact
        layout = Layout(self.base, 5, 2)
        list(generate(Inventory.scan(layout).missing(4), 1))
        first = Inventory.scan(layout, indexed=True)
        self.assertEqual(first.folders, Inventory.scan(layout, indexed=True).folders)
        self.assertEqual(compact({3: "1", 4: "1", 6: "2"}),
                         {"ranges": [[3, 4, "1"], [6, 6, "2"]]})

    def test_cache_control(self):
        self.addCleanup(parity.configure_cache, parity.cache_info().max_bytes)
        parity.configure_cache(0)
        layout = Layout(self.base, 5, 2)
        generator.write_module((0, 5, self.base / "0"))
        with patch.object(parity, "DEFAULT", layout):
            self.assertTrue(parity.is_even(2))
            self.assertEqual(parity.cache_info().entries, 0)
            parity.configure_cache(4096)
            self.assertTrue(parity.is_even(2))
            self.assertTrue(parity.is_even(2))
            self.assertEqual(parity.cache_info().hits, 1)
            layout.canonical(0).write_bytes(b"bad")
            with self.assertRaises(zipfile.BadZipFile):
                parity.is_even(2)

    def test_transient_remote_error(self):
        layout = Layout(self.base, 5, 2)
        generator.write_module((0, 5, self.base / "0"))
        data = layout.canonical(0).read_bytes()
        layout.canonical(0).unlink()
        with patch.object(parity, "DEFAULT", layout), patch("time.sleep"):
            with patch.object(parity, "urlopen", side_effect=[TimeoutError(), io.BytesIO(data)]) as get:
                self.assertTrue(parity.is_even(0, fetch=True))
                self.assertEqual(get.call_count, 2)

    def test_v3_only(self):
        from convert_v3 import is_v3
        from is_even_from_2026.archive import lookup_many
        generator.write_module((0, 10001, self.base))
        path = self.base / "0.zip"
        self.assertTrue(is_v3(path))
        with path.open("rb") as stream:
            self.assertEqual(lookup_many(stream, 0, [9999, 10000]),
                             {9999: False, 10000: True})

    def test_preview_never_converts(self):
        import convert_v3
        inventory = Inventory(Layout(self.base), {0: "0"})
        with patch("sys.argv", ["convert_v3.py"]), patch.object(
            Inventory, "scan", return_value=inventory
        ), patch.object(convert_v3, "convert") as convert, patch("convert_v3.check_checkout"):
            convert_v3.main()
            convert.assert_not_called()

    def test_reject_legacy_options(self):
        for version in (1, 2):
            with self.assertRaises(ValueError):
                generator.write_module((0, 8, self.base, version))
        self.assertFalse((self.base / "0.zip").exists())
