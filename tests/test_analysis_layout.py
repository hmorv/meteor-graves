"""Preserve frozen code provenance and offline CLI compatibility."""
import datetime as dt
import hashlib
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import campaign_report
import daily_report

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "meteor_graves.analysis"
CLI = (
    "classify", "classify_context", "classify_combined", "classify_v2",
    "classify_v3", "diagnose_spectrum", "morphology_features",
    "morphology_components", "prepare_independent_v03_review",
)
MODULES = (*CLI, "morphology_ridge", "observation")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AnalysisLayoutTests(unittest.TestCase):
    def test_legacy_and_package_imports_share_implementation(self):
        for name in MODULES:
            with self.subTest(module=name):
                current = importlib.import_module(f"{PACKAGE}.{name}")
                self.assertIs(importlib.import_module(name), current)
                self.assertEqual(Path(current.__file__).resolve(),
                                 ROOT / "meteor_graves" / "analysis" / f"{name}.py")

    def test_frozen_hashes_and_campaign_guard_preserved(self):
        base = ROOT / "meteor_graves" / "analysis"
        actual = {name: digest(base / name) for name in campaign_report.FROZEN}
        self.assertEqual(actual, campaign_report.FROZEN)
        self.assertEqual(len(actual), 7)
        campaign_report.check_code()
        # A compatibility entry point must not pass for the frozen source.
        with patch.object(campaign_report.classify, "__file__", str(ROOT / "classify.py")):
            with self.assertRaisesRegex(ValueError, "Frozen classifier code differs"):
                campaign_report.check_code()

    def test_daily_report_provenance_hashes_actual_observation_helper(self):
        with tempfile.TemporaryDirectory() as directory:
            result = daily_report.build_report(directory, dt.date(2026, 12, 21))
        actual = result["provenance"]["analysis_source_sha256"]
        self.assertEqual(actual["observation.py"], campaign_report.FROZEN["observation.py"])
        self.assertNotEqual(actual["observation.py"], digest(ROOT / "observation.py"))

    def test_cli_help_legacy_and_module_forms(self):
        with tempfile.TemporaryDirectory() as foreign_cwd:
            for name in CLI:
                with self.subTest(module=name):
                    old = subprocess.run(
                        [sys.executable, "-B", str(ROOT / f"{name}.py"), "--help"],
                        cwd=foreign_cwd, capture_output=True, text=True, timeout=60,
                    )
                    new = subprocess.run(
                        [sys.executable, "-B", "-m", f"{PACKAGE}.{name}", "--help"],
                        cwd=ROOT, capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(old.returncode, 0, old.stderr)
                    self.assertEqual(new.returncode, 0, new.stderr)
                    self.assertIn("usage:", old.stdout.lower())
                    self.assertEqual(old.stdout, new.stdout)
                    self.assertEqual(old.stderr, new.stderr)

    def test_module_first_in_fresh_process(self):
        # The frozen modules retain absolute imports to preserve their bytes.
        # Test that loading a dependent canonical module first also resolves
        # through the root aliases without a second implementation.
        code = f"""
import importlib
for name in reversed({MODULES!r}):
    current = importlib.import_module(f'{PACKAGE}.{{name}}')
    legacy = importlib.import_module(name)
    assert current is legacy, name
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT,
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
