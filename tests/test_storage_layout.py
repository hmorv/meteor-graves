"""Compatibility checks for the archive storage implementation package."""
import importlib
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import detector

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "meteor_graves.storage"
MODULES = ("archive_writer", "async_archive", "archive_timing")


class StorageLayoutTests(unittest.TestCase):
    def test_legacy_and_package_imports_share_module_objects(self):
        for name in MODULES:
            with self.subTest(module=name):
                current = importlib.import_module(f"{PACKAGE}.{name}")
                legacy = importlib.import_module(name)
                self.assertIs(legacy, current)
                self.assertEqual(Path(current.__file__).resolve(),
                                 ROOT / "meteor_graves" / "storage" / f"{name}.py")

    def test_package_first_and_legacy_first_in_fresh_processes(self):
        for package_first in (True, False):
            with self.subTest(package_first=package_first):
                code = f"""
import importlib
for name in {MODULES!r}:
    paths = (f'{PACKAGE}.{{name}}', name)
    if not {package_first!r}:
        paths = paths[::-1]
    a, b = [importlib.import_module(path) for path in paths]
    assert a is b, name
"""
                result = subprocess.run(
                    [sys.executable, "-B", "-c", code], cwd=ROOT,
                    capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_detector_and_coordinator_share_storage_types(self):
        from meteor_graves.storage import archive_timing, archive_writer, async_archive
        self.assertIs(detector.ArchiveProfiler, archive_timing.ArchiveProfiler)
        self.assertIs(detector.stage, archive_timing.stage)
        self.assertIs(detector.AsyncArchive, async_archive.AsyncArchive)
        for name in ("ArchiveWriter", "PublishError", "WriterFull", "publish_npz"):
            with self.subTest(name=name):
                self.assertIs(getattr(async_archive, name),
                              getattr(archive_writer, name))

    def test_legacy_mock_patch_targets_canonical_implementation(self):
        from meteor_graves.storage import archive_writer, async_archive
        with patch("archive_writer.tempfile") as mock_tempfile:
            self.assertIs(archive_writer.tempfile, mock_tempfile)
        with patch("async_archive.publish_npz") as mock_publish:
            self.assertIs(async_archive.publish_npz, mock_publish)


if __name__ == "__main__":
    unittest.main()
