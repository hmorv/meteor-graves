#!/usr/bin/env python3
"""Tests for read-only observation reporting."""
import csv
import datetime as dt
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from daily_report import build_report, parse_date, write_report
from detector import DEFAULTS, Recorder
from observation import UTC, read_events
from status import status


DAY = dt.date(2026, 12, 21)
START = dt.datetime(2026, 12, 21, tzinfo=UTC).timestamp()


def snapshot(root):
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*") if path.is_file()
    }


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.data = self.root / "data"
        self.data.mkdir()

    def session(self, name, times, valid, *, hop=1.0, version="1.0.0",
                config=None, events=(), classifications=(), broadband=None,
                source=None):
        session = self.data / name
        spectra = session / "spectra"
        spectra.mkdir(parents=True)
        metadata = {
            "version": version, "hop_s": hop, "sample_rate": 192000,
            "window": "Hann", "fft_size": 16384, "simulation": False,
            "config": config if config is not None else {"threshold_db": 13},
            "source": source if source is not None else {
                "type": "airspyhf", "firmware": "1.0",
                "controls": {"set_hf_agc": {"requested": 0, "return_code": 0}},
            },
        }
        (session / "session.json").write_text(json.dumps(metadata), encoding="utf-8")
        arrays = {"utc_unix": np.array(times, dtype=float), "valid": np.array(valid, dtype=bool)}
        if broadband is not None:
            arrays["broadband"] = np.array(broadband, dtype=bool)
        np.savez_compressed(spectra / "S000001.npz", **arrays)
        with (session / "events.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                "id", "utc_start", "quality", "duration_s", "peak_bin_snr_db",
                "doppler_peak_hz",
            ])
            writer.writeheader()
            writer.writerows(events)
        if classifications:
            (session / "review").mkdir()
            with (session / "review" / "manual_review.csv").open(
                "w", newline="", encoding="utf-8"
            ) as stream:
                writer = csv.writer(stream)
                writer.writerow(["id", "classification", "notes"])
                writer.writerows(classifications)
        (session / "health.jsonl").write_text(
            json.dumps({"utc": "2026-12-21T00:00:10Z", "type": "archive",
                        "file": "S000001.npz", "first_utc": "2026-12-21T00:00:00Z",
                        "last_utc": "2026-12-21T00:00:10Z", "lost_samples": 4,
                        "gaps": 1, "free_gib": 5}) + "\n",
            encoding="utf-8",
        )
        return session

    def event(self, event_id, seconds, quality="candidate"):
        return {
            "id": event_id,
            "utc_start": dt.datetime.fromtimestamp(START + seconds, UTC).isoformat(),
            "quality": quality, "duration_s": "0.2", "peak_bin_snr_db": "15",
            "doppler_peak_hz": "-30",
        }

    def test_utc_date_parsing_uses_utc_not_local_calendar(self):
        now = dt.datetime(2026, 12, 22, 0, 30, tzinfo=dt.timezone(dt.timedelta(hours=2)))
        self.assertEqual(parse_date("today", now), DAY)
        self.assertEqual(parse_date("yesterday", now), DAY - dt.timedelta(days=1))
        self.assertEqual(parse_date("2026-12-21", now), DAY)
        with self.assertRaises(ValueError):
            parse_date("2026-02-30", now)
        with self.assertRaises(ValueError):
            parse_date("20261221", now)

    def test_midnight_and_hour_boundaries_split_frame_exposure(self):
        self.session("previous-day", [START - .25, START + .25, START + 3599.75,
                                     START + 3600.25],
                     [True, True, False, True], hop=.5, broadband=[False] * 4,
                     events=[self.event("before", -.1), self.event("midnight", 0)])
        report = build_report(self.data, DAY)
        self.assertAlmostEqual(report["hourly"][0]["recorded_s"], 1.0)
        self.assertAlmostEqual(report["hourly"][0]["valid_s"], .5)
        self.assertAlmostEqual(report["hourly"][1]["valid_s"], .5)
        self.assertFalse(report["hourly"][0]["coverage_45min"])
        self.assertEqual(report["hourly"][0]["candidate_count"], 1)
        self.assertEqual(report["events"][0]["event_id"], "midnight")
        self.assertEqual(report["hourly"][0]["candidates_per_valid_hour"], 7200)

    def test_multiple_sessions_rates_ids_classifications_and_preservation(self):
        self.session("session-a", START + np.arange(10) + .5, [True] * 10,
                     events=[self.event("E000001", 2), self.event("E000002", 3, "interrupted")],
                     classifications=[("E000001", "meteor_probable", "human note")],
                     broadband=[False] * 10)
        self.session("session-b", START + np.arange(10) + 10.5, [True] * 10,
                     events=[self.event("E000001", 12)], broadband=[False] * 10)
        before = snapshot(self.data)
        report = build_report(self.data, DAY)
        hourly = report["hourly"][0]
        self.assertAlmostEqual(hourly["valid_s"], 20)
        self.assertEqual(hourly["candidate_count"], 3)
        self.assertEqual(hourly["flagged_count"], 1)
        self.assertEqual(hourly["pending_count"], 2)
        self.assertEqual(hourly["reviewed_count"], 1)
        self.assertEqual(hourly["meteor_probable_count"], 1)
        self.assertEqual(hourly["compatibility_status"], "compatible")
        self.assertAlmostEqual(hourly["candidates_per_valid_hour"], 540)
        self.assertAlmostEqual(report["totals"]["candidates_per_valid_hour"], 540)
        self.assertEqual({e["candidate_id"] for e in report["events"]},
                         {"session-a/E000001", "session-a/E000002", "session-b/E000001"})
        output = write_report(report, self.data, self.root / "reports" / "daily")
        self.assertEqual({p.name for p in output.iterdir()},
                         {"summary.json", "events.csv", "hourly.csv", "report.html"})
        self.assertIn("not confirmed meteors", (output / "report.html").read_text(encoding="utf-8"))
        self.assertEqual(before, snapshot(self.data))
        with self.assertRaisesRegex(ValueError, "outside"):
            write_report(report, self.data, self.data / "reports")

    def test_overlapping_sessions_union_exposure_and_withhold_rates(self):
        self.session("a", START + np.arange(10) + .5, [True] * 10,
                     events=[self.event("E1", 2)], broadband=[False] * 10)
        self.session("b", START + np.arange(10) + 5.5, [True] * 10,
                     events=[self.event("E1", 7)], broadband=[False] * 10)
        report = build_report(self.data, DAY)
        hour = report["hourly"][0]
        self.assertAlmostEqual(hour["recorded_s"], 15)
        self.assertAlmostEqual(hour["valid_s"], 15)
        self.assertAlmostEqual(hour["overlap_s"], 5)
        self.assertEqual(hour["candidate_count"], 2)
        self.assertIsNone(hour["candidates_per_valid_hour"])
        self.assertIsNone(report["totals"]["candidates_per_valid_hour"])
        self.assertTrue(any("overlapping sessions" in warning for warning in report["warnings"]))

    def test_45_minute_criterion_and_daily_rate_use_summed_exposure(self):
        self.session("long", START + np.arange(2700) + .5, [True] * 2700,
                     events=[self.event("E1", 1), self.event("E2", 100)],
                     broadband=[False] * 2700)
        report = build_report(self.data, DAY)
        self.assertAlmostEqual(report["hourly"][0]["valid_s"], 2700)
        self.assertTrue(report["hourly"][0]["coverage_45min"])
        self.assertAlmostEqual(report["totals"]["candidates_per_valid_hour"], 2 * 3600 / 2700)
        self.assertFalse(report["hourly"][1]["coverage_45min"])
        self.assertIsNone(report["hourly"][1]["candidates_per_valid_hour"])

    def test_candidate_without_valid_archived_coverage_withholds_rate(self):
        self.session("partial", [START + .5], [True],
                     events=[self.event("E1", 5)], broadband=[False])
        report = build_report(self.data, DAY)
        self.assertIsNone(report["hourly"][0]["candidates_per_valid_hour"])
        self.assertTrue(any("not covered by available valid frames" in item
                            for item in report["warnings"]))

    def test_mixed_versions_and_configs_do_not_produce_combined_rates(self):
        self.session("a", [START + .5], [True], version="1.0.0")
        self.session("b", [START + 1.5], [True], version="1.1.1",
                     config={"threshold_db": 15})
        report = build_report(self.data, DAY)
        self.assertIsNone(report["hourly"][0]["candidates_per_valid_hour"])
        self.assertIsNone(report["totals"]["candidates_per_valid_hour"])
        self.assertEqual({s["detector_version"] for s in report["sessions"]}, {"1.0.0", "1.1.1"})
        self.assertTrue(any("different or unknown" in warning for warning in report["warnings"]))

    def test_incomplete_session_with_health_is_included_and_limits_rates(self):
        self.session("good", [START + .5, START + 3600.5], [True, True],
                     broadband=[False, False])
        broken = self.data / "interrupted"
        broken.mkdir()
        (broken / "session.json").write_text(json.dumps({
            "utc_created": "2026-12-21T00:20:00Z",
            "version": "1.0.0", "config": {"threshold_db": 13},
        }), encoding="utf-8")
        (broken / "health.jsonl").write_text(
            '{"utc":"2026-12-21T00:20:00Z","type":"start"}\n'
            '{"utc":"2026-12-21T00:30:00Z","type":"stop"}\n',
            encoding="utf-8",
        )
        report = build_report(self.data, DAY)
        self.assertIn("interrupted", [session["session_id"] for session in report["sessions"]])
        self.assertIsNone(report["hourly"][0]["candidates_per_valid_hour"])
        self.assertEqual(report["hourly"][1]["candidates_per_valid_hour"], 0)
        self.assertIsNone(report["totals"]["candidates_per_valid_hour"])
        self.assertIn("interrupted", report["hourly"][0]["potentially_affected_sessions"])
        self.assertEqual(report["hourly"][0]["compatibility_status"], "unknown")

    def test_old_closed_incomplete_session_does_not_invalidate_unrelated_day(self):
        self.session("good", [START + .5], [True], broadband=[False])
        broken = self.data / "old"
        broken.mkdir()
        (broken / "session.json").write_text(
            '{"utc_created":"2026-11-01T00:00:00Z"}', encoding="utf-8")
        (broken / "health.jsonl").write_text(
            '{"utc":"2026-11-01T00:00:00Z","type":"start"}\n'
            '{"utc":"2026-11-01T00:05:00Z","type":"stop"}\n', encoding="utf-8")
        report = build_report(self.data, DAY)
        self.assertNotIn("old", [session["session_id"] for session in report["sessions"]])
        self.assertEqual(report["totals"]["candidates_per_valid_hour"], 0)

    def test_open_incomplete_session_has_unbounded_end(self):
        self.session("good", [START + .5], [True], broadband=[False])
        broken = self.data / "open"
        broken.mkdir()
        (broken / "session.json").write_text(
            '{"utc_created":"2026-12-20T23:59:00Z"}', encoding="utf-8")
        (broken / "health.jsonl").write_text(
            '{"utc":"2026-12-20T23:59:00Z","type":"start"}\n', encoding="utf-8")
        report = build_report(self.data, DAY)
        self.assertIn("open", [session["session_id"] for session in report["sessions"]])
        self.assertIsNone(report["totals"]["candidates_per_valid_hour"])

    def test_receiver_source_differences_and_missing_metadata(self):
        base = {"type": "airspyhf", "firmware": "1.0",
                "controls": {"gain": {"requested": 0, "return_code": 0}}}
        for number, (replacement, expected) in enumerate((
            (dict(base, type="rtlsdr"), "incompatible"),
            (dict(base, firmware="2.0"), "incompatible"),
            (dict(base, controls={"gain": {"requested": 5, "return_code": 0}}), "incompatible"),
            (dict(base, controls={"gain": {"requested": 0, "return_code": 0,
                                          "effective": 0}}), "unknown"),
            ({"type": "airspyhf"}, "unknown"),
        )):
            with self.subTest(source=replacement):
                self.data = self.root / f"case-{number}"
                self.data.mkdir()
                self.session("a", [START + .5], [True], source=base)
                self.session("b", [START + 1.5], [True], source=replacement)
                report = build_report(self.data, DAY)
                self.assertEqual(report["hourly"][0]["compatibility_status"], expected)
                self.assertIsNone(report["hourly"][0]["candidates_per_valid_hour"])
                self.assertEqual(report["sessions"][1]["source"], replacement)

    def test_unrelated_archive_health_index_avoids_loading_npz(self):
        session = self.session("multi", [START + .5], [True], broadband=[False])
        old = session / "spectra" / "S000002.npz"
        np.savez_compressed(old, utc_unix=[START - 86400], valid=[True])
        with (session / "health.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "utc": "2026-12-21T00:00:11Z",
                "type": "archive", "file": old.name, "frames": 1,
                "first_utc": "2026-12-20T00:00:00Z",
                "last_utc": "2026-12-20T00:00:00Z",
            }) + "\n")
        from daily_report import archive_intervals
        with patch("daily_report.archive_intervals", wraps=archive_intervals) as reader:
            build_report(self.data, DAY)
        self.assertNotIn(old, [call.args[0] for call in reader.call_args_list])

    def test_status_reads_only_latest_event_file(self):
        old = self.session("old", [START - 86400], [True], broadband=[False])
        (old / "session.json").write_text(
            '{"utc_created":"2026-12-20T00:00:00Z"}', encoding="utf-8")
        (old / "health.jsonl").write_text(
            '{"utc":"2026-12-20T00:10:00Z","type":"stop"}\n', encoding="utf-8")
        self.session("current", [START + .5], [True], broadband=[False])
        with patch("status.np.load", wraps=np.load) as loader:
            with patch("status.read_events", wraps=read_events) as event_reader:
                result = status(self.data, now=START + 20)
        self.assertEqual(result["latest_session"]["session_id"], "current")
        self.assertTrue(any(Path(call.args[0]).parent.parent == old
                            for call in loader.call_args_list))
        self.assertEqual([call.args[0].name for call in event_reader.call_args_list], ["current"])

    def test_status_uses_valid_health_indices_without_loading_archives(self):
        for name, second in (("older", 1), ("newer", 2)):
            session = self.session(name, [START + second], [True], broadband=[False])
            timestamp = dt.datetime.fromtimestamp(START + second, UTC).isoformat()
            (session / "health.jsonl").write_text(json.dumps({
                "utc": timestamp, "type": "archive", "file": "S000001.npz",
                "frames": 1, "first_utc": timestamp, "last_utc": timestamp,
            }) + "\n", encoding="utf-8")
        with patch("status.np.load", wraps=np.load) as loader:
            result = status(self.data, now=START + 3)
        self.assertEqual(result["latest_session"]["session_id"], "newer")
        loader.assert_not_called()

    def test_ambiguous_archive_index_falls_back_to_reading(self):
        session = self.session("multi", [START + .5], [True], broadband=[False])
        archive = session / "spectra" / "S000002.npz"
        np.savez_compressed(archive, utc_unix=[START + 1.5], valid=[True],
                            broadband=[False])
        with (session / "health.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "utc": "2026-12-21T00:00:11Z",
                "type": "archive", "file": archive.name, "frames": 2,
                "first_utc": "2026-12-20T00:00:00Z",
                "last_utc": "2026-12-20T00:00:00Z",
            }) + "\n")
        report = build_report(self.data, DAY)
        self.assertEqual(report["hourly"][0]["valid_s"], 2)

    def test_clock_discontinuity_prevents_archive_index_shortcut(self):
        session = self.session("multi", [START + .5], [True], broadband=[False])
        archive = session / "spectra" / "S000002.npz"
        np.savez_compressed(archive, utc_unix=[START + 1.5], valid=[True],
                            broadband=[False])
        with (session / "health.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "utc": "2026-12-21T00:00:11Z", "type": "clock_discontinuity",
            }) + "\n")
            stream.write(json.dumps({
                "utc": "2026-12-21T00:00:12Z", "type": "archive",
                "file": archive.name, "frames": 1,
                "first_utc": "2026-12-20T00:00:00Z",
                "last_utc": "2026-12-20T00:00:00Z",
            }) + "\n")
        report = build_report(self.data, DAY)
        self.assertEqual(report["hourly"][0]["valid_s"], 2)

    def test_indexed_archive_crossing_midnight_is_not_skipped(self):
        session = self.session("boundary", [START - .25], [True],
                               hop=1, broadband=[False])
        (session / "health.jsonl").write_text(json.dumps({
            "utc": "2026-12-21T00:00:10Z", "type": "archive",
            "file": "S000001.npz", "frames": 1,
            "first_utc": "2026-12-20T23:59:59.750Z",
            "last_utc": "2026-12-20T23:59:59.750Z",
        }) + "\n", encoding="utf-8")
        report = build_report(self.data, DAY)
        self.assertEqual(report["hourly"][0]["valid_s"], .25)

    def test_status_scans_open_session_with_ambiguous_latest_time(self):
        old = self.session("open", [START + 100], [True], broadband=[False])
        (old / "session.json").write_text(
            '{"utc_created":"2026-12-20T00:00:00Z"}', encoding="utf-8")
        (old / "health.jsonl").write_text(
            '{"utc":"2026-12-20T00:10:00Z","type":"start"}\n', encoding="utf-8")
        self.session("current", [START + .5], [True], broadband=[False])
        result = status(self.data, now=START + 200)
        self.assertEqual(result["latest_session"]["session_id"], "open")

    def test_status_scans_unindexed_archive_even_after_recorded_stop(self):
        old = self.session("closed", [START + 100], [True], broadband=[False])
        (old / "session.json").write_text(
            '{"utc_created":"2026-12-20T00:00:00Z"}', encoding="utf-8")
        (old / "health.jsonl").write_text(
            '{"utc":"2026-12-20T00:10:00Z","type":"stop"}\n', encoding="utf-8")
        self.session("current", [START + .5], [True], broadband=[False])
        result = status(self.data, now=START + 200)
        self.assertEqual(result["latest_session"]["session_id"], "closed")

    def test_missing_indexed_archive_only_affects_its_utc_interval(self):
        session = self.session("partial", [START + 3600.5], [True], broadband=[False])
        with (session / "health.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "utc": "2026-12-21T00:00:11Z",
                "type": "archive", "file": "S000002.npz", "frames": 1,
                "first_utc": "2026-12-21T00:10:00Z",
                "last_utc": "2026-12-21T00:10:00Z",
            }) + "\n")
        report = build_report(self.data, DAY)
        self.assertIn("partial", report["hourly"][0]["potentially_affected_sessions"])
        self.assertEqual(report["hourly"][1]["candidates_per_valid_hour"], 0)
        self.assertIsNone(report["totals"]["candidates_per_valid_hour"])

    def test_incomplete_files_and_historical_schema_are_explicit(self):
        session = self.session("historical", [START + .5], [True])
        (session / "events.csv").write_text(
            "id,utc_start,quality\nE1,2026-12-21T00:00:00Z,candidate\nE2,2026-12",
            encoding="utf-8",
        )
        report = build_report(self.data, DAY)
        self.assertEqual(report["totals"]["candidate_count"], 1)
        self.assertIsNone(report["hourly"][0]["broadband_veto_s"])
        self.assertIsNone(report["hourly"][0]["candidates_per_valid_hour"])
        self.assertTrue(any("incomplete trailing line" in warning for warning in report["warnings"]))
        self.assertTrue(any("broadband information missing" in warning for warning in report["warnings"]))
        (session / "spectra" / "S000001.npz").write_bytes(b"broken")
        self.assertTrue(any("unreadable spectral timing" in warning
                            for warning in build_report(self.data, DAY)["warnings"]))

    def test_status_distinguishes_staleness_and_unchecked_process(self):
        self.session("history", [START + .5], [True],
                     events=[self.event("E1", .5)], broadband=[False])
        result = status(self.data, now=START + 500)
        latest = result["latest_session"]
        self.assertEqual(latest["data_freshness"], "stale")
        self.assertEqual(latest["process_status"], "not checked")
        self.assertEqual(latest["controller_reported_lost_samples"], 4)
        self.assertIsNone(latest["unknown_loss_events"])
        self.assertEqual(latest["candidate_count"], 1)
        self.assertEqual(latest["gaps"], 1)
        self.assertIsNone(latest["archive_write_latency_s"])

    def test_status_reads_current_diagnostics_without_double_counting_gaps(self):
        session = self.session("current", [START + .5], [True], broadband=[False])
        records = [
            {"utc": "2026-12-21T00:00:01Z", "type": "gap", "lost_samples": 3},
            {"utc": "2026-12-21T00:00:02Z", "type": "archive",
             "first_utc": "2026-12-21T00:00:00Z", "last_utc": "2026-12-21T00:00:02Z",
             "controller_reported_lost_samples": 3, "internal_discarded_samples": 7,
             "unknown_loss_events": 1, "gaps": 1, "processing_realtime_ratio": .2,
             "queue": {"peak_depth": 60, "capacity": 512}, "write_duration_s": .62},
        ]
        (session / "health.jsonl").write_text(
            "".join(json.dumps(record) + "\n" for record in records), encoding="utf-8"
        )
        latest = status(self.data, now=START + 3)["latest_session"]
        self.assertEqual(latest["data_freshness"], "recent")
        self.assertEqual(latest["controller_reported_lost_samples"], 3)
        self.assertEqual(latest["internal_discarded_samples"], 7)
        self.assertEqual(latest["unknown_loss_events"], 1)
        self.assertEqual((latest["queue_peak_blocks"], latest["queue_capacity_blocks"]), (60, 512))
        self.assertEqual(latest["processing_realtime_ratio"], .2)
        self.assertEqual(latest["archive_write_latency_s"], .62)

    def test_cli_json_and_empty_day(self):
        result = subprocess.run(
            [sys.executable, "status.py", "--data-dir", str(self.data), "--json"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, check=True,
        )
        self.assertIsNone(json.loads(result.stdout)["latest_session"])
        report = build_report(self.data, DAY)
        self.assertEqual(len(report["hourly"]), 24)
        self.assertIsNone(report["totals"]["candidates_per_valid_hour"])
        self.assertTrue(report["warnings"])

    def test_detector_generated_archive_is_read_without_modification(self):
        config = DEFAULTS.copy()
        config["min_free_gib"] = 0
        recorder = Recorder(config, 192000, self.data, False, {"type": "test"})
        samples = np.zeros(32768, dtype=np.complex64)
        recorder.feed(samples, START + 1)
        recorder.close()
        before = snapshot(self.data)
        report = build_report(self.data, DAY)
        with np.load(next((recorder.path / "spectra").glob("S*.npz"))) as archive:
            expected = len(archive["utc_unix"]) * recorder.step
        self.assertAlmostEqual(report["totals"]["recorded_s"], expected, places=5)
        self.assertEqual(report["totals"]["candidate_count"], 0)
        self.assertEqual(snapshot(self.data), before)

    def test_daily_report_cli_produces_standalone_files(self):
        self.session("field", [START + .5], [True], broadband=[False])
        output = self.root / "output"
        subprocess.run(
            [sys.executable, "daily_report.py", "--data-dir", str(self.data),
             "--output-dir", str(output), "--date", "2026-12-21"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, check=True,
        )
        report_dir = output / "2026-12-21"
        self.assertEqual(json.loads((report_dir / "summary.json").read_text(
            encoding="utf-8"))["date_utc"], "2026-12-21")
        self.assertIn("<!doctype html>", (report_dir / "report.html").read_text(
            encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
