import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import generator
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
        with patch.multiple(parity, BASE=self.base, step=5, files_x_folder=2):
            for number in range(20):
                self.assertIs(parity.is_even(number), number % 2 == 0)

    def test_interrupted_write(self):
        task = next(generator.missing_modules(self.base, 1, 5, 2))
        with patch.object(generator.os, "replace", side_effect=OSError):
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
        self.assertIs(parity._lookup(path, 0, 0), True)
        with self.assertRaises(ValueError):
            parity._lookup(path, 0, 1)
        self.assertEqual(list(self.base.iterdir()), [path])
