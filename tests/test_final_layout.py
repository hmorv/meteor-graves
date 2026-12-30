"""Verify the final layout, packaging manifest and standalone clock guard."""
import importlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FinalLayoutTests(unittest.TestCase):
    def test_station_log_alias_and_format(self):
        canonical = importlib.import_module("meteor_graves.station_log")
        self.assertIs(importlib.import_module("station_log"), canonical)
        self.assertEqual(canonical.utc(0), "1970-01-01T00:00:00.000Z")

    def test_package_first_log_import_without_third_party_dependencies(self):
        code = ("from meteor_graves import station_log as canonical; "
                "import station_log; assert canonical is station_log")
        result = subprocess.run(
            [sys.executable, "-B", "-S", "-c", code], cwd=ROOT,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_clock_guard_is_standalone(self):
        with tempfile.TemporaryDirectory() as foreign_cwd:
            guard = Path(foreign_cwd) / "wait_for_clock_sync.py"
            shutil.copyfile(ROOT / guard.name, guard)
            for args, expected in ((["--help"], 0), (["--timeout", "0"], 2)):
                with self.subTest(args=args):
                    result = subprocess.run(
                        [sys.executable, "-B", "-I", "-S", str(guard), *args],
                        cwd=foreign_cwd, capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)

    def test_distribution_declares_legacy_modules_and_report_html(self):
        with (ROOT / "pyproject.toml").open("rb") as source:
            cfg = tomllib.load(source)["tool"]["setuptools"]
        package_files = (
            list((ROOT / "meteor_graves").rglob("*.py"))
            + list((ROOT / "tools").glob("*.py"))
        )
        expected = {p.stem for p in package_files if p.name != "__init__.py"}
        expected.remove("contracts")
        expected.update(("acquisition", "detector", "wait_for_clock_sync"))
        self.assertEqual(set(cfg["py-modules"]), expected)
        for name in expected:
            self.assertTrue((ROOT / f"{name}.py").is_file(), name)
        self.assertEqual(set(cfg["packages"]["find"]["include"]),
                         {"meteor_graves", "meteor_graves.*", "tools"})
        self.assertFalse(cfg["include-package-data"])
        self.assertEqual(cfg["package-data"], {
            "meteor_graves.reporting": ["live_status.html"],
        })
        self.assertTrue((ROOT / "meteor_graves/reporting/live_status.html").is_file())


if __name__ == "__main__":
    unittest.main()
