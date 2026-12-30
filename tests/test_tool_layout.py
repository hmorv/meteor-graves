"""Compatibility and provenance checks for the engineering tool layout."""
import hashlib
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import stress_archive, stress_archive_realtime

ROOT = Path(__file__).resolve().parents[1]
TOOLS = (
    "audit_rtl_test", "diagnose_acquisition", "diagnose_rtlsdr",
    "stress_archive", "stress_archive_realtime", "validate_rtl_iq",
)


class ToolLayoutTests(unittest.TestCase):
    def test_legacy_and_package_imports_share_implementation(self):
        for name in TOOLS:
            with self.subTest(tool=name):
                current = importlib.import_module(f"tools.{name}")
                legacy = importlib.import_module(name)
                self.assertIs(legacy, current)
                self.assertEqual(Path(current.__file__).resolve(),
                                 ROOT / "tools" / f"{name}.py")

    def test_cli_help_legacy_and_module_forms(self):
        with tempfile.TemporaryDirectory() as foreign_cwd:
            for name in TOOLS:
                with self.subTest(tool=name):
                    # An absolute legacy path works even outside the checkout.
                    old = subprocess.run(
                        [sys.executable, "-B", str(ROOT / f"{name}.py"), "--help"],
                        cwd=foreign_cwd, capture_output=True, text=True, timeout=60,
                    )
                    new = subprocess.run(
                        [sys.executable, "-B", "-m", f"tools.{name}", "--help"],
                        cwd=ROOT, capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(old.returncode, 0, old.stderr)
                    self.assertEqual(new.returncode, 0, new.stderr)
                    self.assertIn("usage:", old.stdout.lower())
                    self.assertEqual(old.stdout, new.stdout)
                    self.assertEqual(old.stderr, new.stderr)

    def test_audit_error_exit_status_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / "missing")
            old = subprocess.run(
                [sys.executable, "-B", str(ROOT / "audit_rtl_test.py"), missing],
                cwd=directory, capture_output=True, text=True, timeout=60,
            )
            new = subprocess.run(
                [sys.executable, "-B", "-m", "tools.audit_rtl_test", missing],
                cwd=ROOT, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(old.returncode, 1)
            self.assertEqual(new.returncode, 1)
            self.assertEqual(old.stdout, new.stdout)
            self.assertEqual(old.stderr, new.stderr)
            self.assertIn("RTL test audit failed:", new.stderr)

    def test_stress_provenance_hashes_actual_sources(self):
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        expected = {
            "stress_archive.py": sha(ROOT / "tools" / "stress_archive.py"),
            "detector.py": sha(ROOT / "detector.py"),
            "async_archive.py": sha(ROOT / "meteor_graves" / "storage" / "async_archive.py"),
            "archive_writer.py": sha(ROOT / "meteor_graves" / "storage" / "archive_writer.py"),
        }
        self.assertEqual(stress_archive.source_hashes(), expected)
        self.assertNotEqual(expected["stress_archive.py"],
                            sha(ROOT / "stress_archive.py"))
        for name in ("async_archive.py", "archive_writer.py"):
            self.assertNotEqual(expected[name], sha(ROOT / name))
        expected["stress_archive_realtime.py"] = sha(
            ROOT / "tools" / "stress_archive_realtime.py")
        self.assertEqual(stress_archive_realtime.source_hashes(), expected)
        self.assertNotEqual(expected["stress_archive_realtime.py"],
                            sha(ROOT / "stress_archive_realtime.py"))


if __name__ == "__main__":
    unittest.main()
