"""Compatibility, provenance and bundled-asset checks for reporting layout."""
import datetime as dt
import hashlib
import http.client
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

import campaign_report
import daily_report
from serve_reports import ReportServer

ROOT = Path(__file__).resolve().parents[1]
REPORTING = (
    "campaign_report", "daily_report", "experimental_session", "report_assets",
    "report_html", "report_index", "report_refinement", "report_suggestions",
    "report_v3", "report_writer_health", "review", "serve_reports", "update_reports",
)
MONITORING = ("status", "live_telemetry")
CLI = (
    ("reporting", "campaign_report"), ("reporting", "daily_report"),
    ("reporting", "review"), ("reporting", "serve_reports"),
    ("reporting", "update_reports"), ("monitoring", "status"),
    ("monitoring", "live_telemetry"),
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReportingLayoutTests(unittest.TestCase):
    def test_legacy_and_package_imports_share_implementation(self):
        for package, names in (("reporting", REPORTING), ("monitoring", MONITORING)):
            for name in names:
                with self.subTest(module=name):
                    current = importlib.import_module(f"meteor_graves.{package}.{name}")
                    self.assertIs(importlib.import_module(name), current)
                    self.assertEqual(Path(current.__file__).resolve(),
                                     ROOT / "meteor_graves" / package / f"{name}.py")

    def test_cli_help_legacy_and_module_forms(self):
        with tempfile.TemporaryDirectory() as foreign_cwd:
            for package, name in CLI:
                with self.subTest(module=name):
                    old = subprocess.run(
                        [sys.executable, "-B", str(ROOT / f"{name}.py"), "--help"],
                        cwd=foreign_cwd, capture_output=True, text=True, timeout=60,
                    )
                    new = subprocess.run(
                        [sys.executable, "-B", "-m", f"meteor_graves.{package}.{name}", "--help"],
                        cwd=ROOT, capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(old.returncode, 0, old.stderr)
                    self.assertEqual(new.returncode, 0, new.stderr)
                    self.assertIn("usage:", old.stdout.lower())
                    self.assertEqual(old.stdout, new.stdout)
                    self.assertEqual(old.stderr, new.stderr)

    def test_daily_report_provenance_hashes_actual_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            result = daily_report.build_report(directory, dt.date(2026, 12, 21))
        actual = result["provenance"]["analysis_source_sha256"]
        base = ROOT / "meteor_graves" / "reporting"
        expected = {name: digest(base / name) for name in
                    ("daily_report.py", "report_writer_health.py", "experimental_session.py")}
        expected["observation.py"] = campaign_report.FROZEN["observation.py"]
        self.assertEqual(actual, expected)
        for name in expected:
            self.assertNotEqual(actual[name], digest(ROOT / name))

    def test_monitor_endpoint_serves_bundled_html(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # The HTML endpoint is opt-in. It need not read the telemetry
            # sample when serving the static HTML.
            with ReportServer(("127.0.0.1", 0), root, root / "telemetry.json") as server:
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    try:
                        conn.request("GET", "/live.html")
                        response = conn.getresponse()
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        self.assertEqual(response.read(),
                                         (ROOT / "meteor_graves/reporting/live_status.html").read_bytes())
                    finally:
                        conn.close()
                finally:
                    server.shutdown()
                    thread.join(timeout=5)

    def test_telemetry_import_without_third_party_packages(self):
        # The sampler's existing standard-library-only dependency boundary
        # must not be changed by importing the new packages.
        result = subprocess.run(
            [sys.executable, "-B", "-S", "-c",
             "import meteor_graves.monitoring.live_telemetry as current; "
             "import live_telemetry; assert current is live_telemetry"],
            cwd=ROOT, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_module_first_in_fresh_process(self):
        pairs = tuple(("reporting", name) for name in REPORTING) + tuple(
            ("monitoring", name) for name in MONITORING)
        code = f"""
import importlib
for package, name in reversed({pairs!r}):
    current = importlib.import_module(f'meteor_graves.{{package}}.{{name}}')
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
