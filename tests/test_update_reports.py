#!/usr/bin/env python3
"""Regression tests for staged report publication."""
import datetime as dt
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from observation import UTC
from serve_reports import ReportServer
from tests import test_report_features
from update_reports import current_snapshot, generation_lock, tree_size, update_reports


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        fixture = test_report_features.ReportAssetsTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.data = fixture.data
        self.output = fixture.output
        self.now = dt.datetime(2026, 12, 21, 12, tzinfo=UTC)

    def publish(self, **kwargs):
        options = {
            "now": self.now, "minimum_free_bytes": 0, "detector_data_dir": self.data,
            "detector_reserve_bytes": 0, "safety_margin_bytes": 1,
            "work_budget_bytes": 64 * 1024**2,
        }
        options.update(kwargs)
        return update_reports(self.data, self.output, **options)

    def test_publishes_complete_snapshot_status_and_preserves_input(self):
        before = test_report_features.snapshot(self.data)
        result, warnings = self.publish()
        self.assertEqual(current_snapshot(self.output), result)
        for day in ("2026-12-20", "2026-12-21"):
            for name in ("report.html", "summary.json", "events.csv", "hourly.csv"):
                self.assertTrue((result / day / name).is_file())
        self.assertTrue(warnings)
        self.assertFalse(any(".runtime:" in warning for warning in warnings))
        state = json.loads((result / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(state["report_generation"]["completed_utc"], self.now.isoformat())
        self.assertEqual(state["live_acquisition"]["status"], "not checked")
        self.assertEqual(state["live_acquisition"]["freshness"], "unknown")
        self.assertEqual(state["copied_session"]["latest_session"]["data_freshness"], "unknown")
        report = json.loads((result / "2026-12-21" / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual({s["session_id"] for s in report["sessions"]}, {"a", "b"})
        self.assertTrue(any("no spectral archives" in item for item in report["warnings"]))
        self.assertEqual(test_report_features.snapshot(self.data), before)

    def test_published_status_marks_old_health_stale(self):
        (self.data / "a" / "health.jsonl").write_text(
            '{"utc":"2026-12-21T11:00:00Z","type":"start"}\n', encoding="utf-8")
        result, _ = self.publish()
        state = json.loads((result / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(state["copied_session"]["latest_session"]["data_freshness"], "stale")
        self.assertEqual(state["live_acquisition"]["freshness"], "unknown")

    def test_failure_disk_space_and_lock_preserve_last_snapshot(self):
        previous, _ = self.publish()
        pointer = (self.output / "current.json").read_bytes()
        with patch("update_reports.build_report", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.publish()
        self.assertEqual((self.output / "current.json").read_bytes(), pointer)
        with patch("update_reports.shutil.disk_usage",
                   return_value=shutil._ntuple_diskusage(100, 100, 0)):
            with self.assertRaisesRegex(OSError, "Insufficient"):
                self.publish(detector_reserve_bytes=1)
        with generation_lock(self.output):
            with self.assertRaisesRegex(RuntimeError, "locked"):
                self.publish()
            child = subprocess.run(
                [sys.executable, "-c",
                 "from pathlib import Path; from update_reports import generation_lock; "
                 "import sys; lock=generation_lock(Path(sys.argv[1])); lock.__enter__()",
                 str(self.output)],
                capture_output=True, text=True, timeout=30, check=False,
            )
            self.assertNotEqual(child.returncode, 0)
            self.assertIn("lock", child.stderr.lower())
        self.assertEqual(current_snapshot(self.output), previous)
        self.assertFalse(any(p.name.startswith(".staging-")
                             for p in (self.output / "snapshots").iterdir()))

    def test_changed_input_aborts_without_publication(self):
        self.publish()
        pointer = (self.output / "current.json").read_bytes()
        from daily_report import build_report

        def changing(data, day, now=None):
            path = self.data / "a" / "health.jsonl"
            path.write_text('{"utc":"2026-12-21T12:00:00Z","type":"start"}\n', encoding="utf-8")
            return build_report(data, day, now)

        with patch("update_reports.build_report", side_effect=changing):
            with self.assertRaisesRegex(RuntimeError, "changed during"):
                self.publish()
        self.assertEqual((self.output / "current.json").read_bytes(), pointer)

    def test_new_archive_during_generation_aborts_publication(self):
        (self.data / "a" / "spectra").mkdir()
        previous, _ = self.publish()
        from update_reports import build_report as original
        archive = self.data / "a" / "spectra" / "S000002.npz"

        def acquire(data, day, now):
            report = original(data, day, now=now)
            archive.write_bytes(b"simulated concurrent archive")
            return report

        with patch("update_reports.build_report", side_effect=acquire):
            with self.assertRaisesRegex(RuntimeError, "inputs changed"):
                self.publish()
        self.assertEqual(current_snapshot(self.output), previous)
        self.assertEqual(archive.read_bytes(), b"simulated concurrent archive")

    def test_interruption_after_snapshot_rename_preserves_pointer(self):
        first, _ = self.publish()
        previous, _ = self.publish()
        from update_reports import atomic_bytes as original

        def fail_pointer(path, content):
            if Path(path).name == "current.json":
                raise OSError("simulated pointer interruption")
            return original(path, content)

        with patch("update_reports.atomic_bytes", side_effect=fail_pointer):
            with self.assertRaisesRegex(OSError, "pointer interruption"):
                self.publish()
        self.assertEqual(current_snapshot(self.output), previous)
        snapshots = list((self.output / "snapshots").glob("s-*"))
        self.assertEqual(len(snapshots), 3)
        orphan = next(path for path in snapshots if path not in (first, previous))
        for path in snapshots:
            os.utime(path, (self.now.timestamp()-100, self.now.timestamp()-100))
        latest, _ = self.publish(retain_previous=1, grace_seconds=0)
        self.assertTrue(first.exists())
        self.assertTrue(previous.exists())
        self.assertFalse(orphan.exists())
        self.assertEqual(current_snapshot(self.output), latest)

    def test_midnight_during_generation_keeps_previous_snapshot(self):
        previous, _ = self.publish()
        with patch("update_reports.utc_now", side_effect=[
                self.now.replace(hour=23, minute=59), self.now + dt.timedelta(days=1)]):
            with self.assertRaisesRegex(RuntimeError, "UTC day changed"):
                self.publish(now=None)
        self.assertEqual(current_snapshot(self.output), previous)

    def test_midnight_retains_previous_day_and_checks_spectrogram_cache(self):
        before = test_report_features.snapshot(self.data)
        first, _ = self.publish(with_spectrograms=True)
        self.assertTrue((first / "2026-12-21" / "spectrograms" / "a" / "E1.png").is_file())
        self.now += dt.timedelta(days=1)
        with patch("review.plot", side_effect=AssertionError("unchanged images should be reused")):
            second, warnings = self.publish(with_spectrograms=True)
        self.assertTrue((self.output / "archive" / "2026-12-20" / "report.html").is_file())
        self.assertFalse((second / "2026-12-20").exists())
        self.assertIn("../../archive/2026-12-20/report.html",
                      (second / "index.html").read_text(encoding="utf-8"))
        with ReportServer(("127.0.0.1", 0), self.output) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                for path, expected in (("/archive/2026-12-20/report.html", 200),
                                       ("/latest/2026-12-20/report.html", 302),
                                       ("/archive/2026-12-20/config.json", 404),
                                       ("/archive/../current.json", 404)):
                    connection.request("GET", path)
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected, path)
                    response.read()
                connection.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)
        self.assertTrue((second / "2026-12-22" / "report.html").is_file())
        self.assertTrue((second / "2026-12-21" / "spectrograms" / "b" / "E1.png").is_file())
        self.assertEqual(test_report_features.snapshot(self.data), before)
        (self.data / "a" / "events" / "E1.npz").unlink()
        third, warnings = self.publish(with_spectrograms=True)
        self.assertTrue(any("a/E1: spectrogram unavailable" in item for item in warnings))
        self.assertFalse((third / "2026-12-21" / "spectrograms" / "a" / "E1.png").exists())
        self.assertIn('"unavailable":["a/E1"]',
                      (third / "2026-12-21" / "report.html").read_text(encoding="utf-8"))
        self.assertTrue((first / "2026-12-21" / "spectrograms" / "a" / "E1.png").exists())

    def test_retention_preserves_current_previous_and_grace(self):
        first, _ = self.publish(retain_previous=1, grace_seconds=3600)
        second, _ = self.publish(retain_previous=1, grace_seconds=3600)
        third, _ = self.publish(retain_previous=1, grace_seconds=3600)
        for path, age in ((first, 7200), (second, 600), (third, 0)):
            os.utime(path, (self.now.timestamp()-age, self.now.timestamp()-age))
        fourth, _ = self.publish(retain_previous=1, grace_seconds=3600)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.assertTrue(third.exists())
        self.assertEqual(current_snapshot(self.output), fourth)

    def test_snapshot_limit_respects_grace_and_preserves_pointer(self):
        first, _ = self.publish(retain_previous=0, max_snapshots=2)
        second, _ = self.publish(retain_previous=0, max_snapshots=2)
        with self.assertRaisesRegex(OSError, "Snapshot limit"):
            self.publish(retain_previous=0, max_snapshots=2)
        self.assertTrue(first.exists())
        self.assertEqual(current_snapshot(self.output), second)

    def test_storage_policy_and_work_budget_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "verified effective"):
            update_reports(self.data, self.output, now=self.now)
        previous, _ = self.publish()
        with self.assertRaisesRegex(OSError, "budget"):
            self.publish(work_budget_bytes=1)
        self.assertEqual(current_snapshot(self.output), previous)
        with patch("update_reports.shutil.disk_usage",
                   return_value=shutil._ntuple_diskusage(1000, 100, 900)):
            with self.assertRaisesRegex(OSError, "Insufficient"):
                self.publish(detector_reserve_bytes=700, safety_margin_bytes=150,
                             work_budget_bytes=100)
        self.assertEqual(current_snapshot(self.output), previous)

    def test_total_budget_counts_archives_images_and_abandoned_staging(self):
        previous, _ = self.publish()
        archived_image = self.output / "archive" / "2026-01-01" / "spectrograms" / "session"
        archived_image.mkdir(parents=True)
        (archived_image / "event.png").write_bytes(b"image" * 100)
        abandoned = self.output / "snapshots" / ".staging-abandoned"
        abandoned.mkdir()
        (abandoned / "partial.tmp").write_bytes(b"partial" * 100)
        before = tree_size(self.output)
        with patch("update_reports.build_report") as build:
            with self.assertRaisesRegex(OSError, "Total report storage"):
                self.publish(total_budget_bytes=before - 1)
            build.assert_not_called()
        self.assertEqual(current_snapshot(self.output), previous)
        self.assertTrue((abandoned / "partial.tmp").exists())
        self.assertTrue((archived_image / "event.png").exists())
        with self.assertRaisesRegex(OSError, "Total report storage"):
            self.publish(total_budget_bytes=before + 1)
        self.assertEqual(current_snapshot(self.output), previous)

    def test_total_budget_exceeded_during_generation_cleans_stage(self):
        previous, _ = self.publish()
        from update_reports import write_report as original

        def growing(report, data, stage, *args):
            result = original(report, data, stage, *args)
            (stage / "large.tmp").write_bytes(b"x" * 100_000)
            return result

        with patch("update_reports.write_report", side_effect=growing):
            with self.assertRaisesRegex(OSError, "Total report storage"):
                self.publish(total_budget_bytes=tree_size(self.output) + 60_000)
        self.assertEqual(current_snapshot(self.output), previous)
        self.assertFalse(any(path.name.startswith(".staging-")
                             for path in (self.output / "snapshots").iterdir()))

    def test_historical_revision_cli(self):
        command = [
            sys.executable, "update_reports.py", "--data-dir", str(self.data),
            "--output-dir", str(self.output), "--detector-data-dir", str(self.data),
            "--detector-reserve-gib", "0", "--safety-margin-mib", "1",
            "--work-budget-mib", "64", "--total-budget-mib", "64",
            "--min-free-mib", "0", "--regenerate-date",
        ]
        result = subprocess.run(command + ["2000-01-01"], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(".runtime:", result.stderr)
        revisions = list((self.output / "revisions").iterdir())
        self.assertEqual(len(revisions), 1)
        self.assertIn(str(revisions[0]), result.stdout)
        self.assertTrue((revisions[0] / "2000-01-01" / "report.html").is_file())
        result = subprocess.run(command + ["2000-1-01"], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=60, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(list((self.output / "revisions").iterdir())), 1)

    def test_historical_revision_is_separate_and_preserves_provenance(self):
        self.publish()
        self.now += dt.timedelta(days=2)
        current, _ = self.publish()
        archived = self.output / "archive" / "2026-12-21" / "summary.json"
        original = archived.read_bytes()
        pointer = (self.output / "current.json").read_bytes()
        shutil.copytree(self.data / "a", self.data / "late")
        before = test_report_features.snapshot(self.data)
        revision, _ = self.publish(historical_date=dt.date(2026, 12, 21))
        another, _ = self.publish(historical_date=dt.date(2026, 12, 21))
        self.assertNotEqual(revision, another)
        self.assertTrue((revision / "2026-12-21" / "report.html").is_file())
        metadata = json.loads((revision / "revision.json").read_text(encoding="utf-8"))
        regenerated = json.loads((revision / "2026-12-21" / "summary.json").read_text(encoding="utf-8"))
        self.assertIn("late", {session["session_id"] for session in regenerated["sessions"]})
        self.assertNotIn("late", {session["session_id"] for session in json.loads(original)["sessions"]})
        import hashlib
        self.assertEqual(metadata["archived_summary_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(metadata["current_snapshot"], current.name)
        self.assertEqual(archived.read_bytes(), original)
        self.assertEqual((self.output / "current.json").read_bytes(), pointer)
        self.assertEqual(test_report_features.snapshot(self.data), before)
        with self.assertRaisesRegex(ValueError, "precede yesterday"):
            self.publish(historical_date=self.now.date())
        with ReportServer(("127.0.0.1", 0), self.output) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                for path, expected in (
                    (f"/revisions/{revision.name}/index.html", 200),
                    (f"/revisions/{revision.name}/revision.json", 200),
                    (f"/revisions/{revision.name}/2026-12-21/report.html", 200),
                    (f"/revisions/{revision.name}/2026-12-21/config.json", 404),
                    ("/revisions/../current.json", 404),
                ):
                    connection.request("GET", path)
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected, path)
                    response.read()
                connection.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def test_changed_historical_input_does_not_publish_revision(self):
        previous, _ = self.publish()
        from update_reports import build_report as original

        def changing(data, day, now):
            report = original(data, day, now=now)
            (self.data / "a" / "late-file").write_bytes(b"changed")
            return report

        with patch("update_reports.build_report", side_effect=changing):
            with self.assertRaisesRegex(RuntimeError, "revision not published"):
                self.publish(historical_date=dt.date(2026, 12, 19))
        self.assertEqual(current_snapshot(self.output), previous)
        self.assertFalse((self.output / "revisions").exists())

    def test_http_redirects_to_immutable_snapshot_and_exposes_only_approved_files(self):
        published, _ = self.publish()
        with ReportServer(("127.0.0.1", 0), self.output) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                for path, expected in (
                    ("/", 302), ("/status.json", 302),
                    ("/latest.json", 200), ("/latest/2026-12-21/report.html", 302),
                    (f"/snapshots/{published.name}/index.html", 200),
                    (f"/snapshots/{published.name}/status.json", 200),
                    (f"/snapshots/{published.name}/2026-12-21/report.html", 200),
                    (f"/snapshots/{published.name}/2026-12-21/config.json", 404),
                    ("/current.json", 404), ("/snapshots/../current.json", 404),
                ):
                    connection.request("GET", path)
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected, path)
                    if expected == 302:
                        self.assertIn(published.name, response.getheader("Location"))
                    response.read()
                connection.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
