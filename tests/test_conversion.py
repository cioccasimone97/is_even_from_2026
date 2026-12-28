"""Exercise scheduling and reporting without converting any archives."""
import io
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import convert_v3 as migration


class MigrationTests(unittest.TestCase):
    def test_resume_skips_completed_files(self):
        with patch.object(migration, "is_v3", return_value=True), patch.object(
            migration, "audit"
        ) as audit, patch.object(migration, "write_module") as write:
            self.assertIsNone(migration.convert(Path("0.zip"), 100))
            audit.assert_not_called()
            write.assert_not_called()

    def test_corruption_does_not_stop_batch(self):
        def simulate(path, width):
            if path == "broken.zip":
                raise zipfile.BadZipFile("invalid")
            return {"done.zip": None, "small.zip": 1500000, "large.zip": -1000}[path]

        for workers in (1, 2):
            output = io.StringIO()
            with patch.object(migration, "convert", side_effect=simulate), patch.object(
                migration, "ProcessPoolExecutor",
                side_effect=lambda n, initializer: ThreadPoolExecutor(n)
            ), redirect_stderr(output):
                status = migration.run(["broken.zip", "done.zip", "small.zip", "large.zip"],
                                       4, 100, workers)
            self.assertEqual(status, 1)
            self.assertIn("broken.zip: BadZipFile", output.getvalue())
            self.assertIn("4/4 ETA 00:00:00 converted=2 skipped=1 failed=1 saved=1.499 MB",
                          output.getvalue())

    def test_eta_ignores_skips_when_estimating_throughput(self):
        stats = migration.Stats(skipped=5)
        self.assertIn("ETA --", stats.progress(10, 1))
        stats.record(0, None)
        self.assertIn("ETA 00:00:24", stats.progress(10, 6))

    def test_invalid_workers_rejected_before_inventory(self):
        with patch("sys.argv", ["convert_v3.py", "--workers", "0"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                migration.main()
        self.assertEqual(error.exception.code, 2)
