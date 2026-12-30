"""Dashboard admission and recorded diagnostics for the experimental writer."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import campaign_report as cr
from daily_report import build_report, parse_date, write_report
from status import status
from tests import test_campaign_report as fixtures


class DashboardAsyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = self.root / "data"
        self.session = fixtures.CampaignTests().make_session(self.data, asynchronous=True)
        self.inspected = cr.inspect_session(self.session)
        self.day = parse_date(self.inspected["events"][0]["utc_start"][:10])
        self.report = build_report(self.data, self.day)
        self.runs = self.root / "runs"
        cr.classify_session(self.inspected, self.runs)
        self.options = dict(combined_runs=[self.runs / "combined"],
                            refinement_runs=[self.runs / "refinement"],
                            v3_runs=[self.runs / "v03"])
        self.log = self.session / "health.jsonl"

    def snapshot(self):
        return {p: p.read_bytes() for root in (self.session, self.runs)
                for p in root.rglob("*") if p.is_file()}

    def write(self, name="report"):
        return write_report(self.report, self.data, self.root / name, **self.options)

    def test_closed_copy_all_versions_and_no_science_changes(self):
        before = self.snapshot()
        plain = write_report(self.report, self.data, self.root / "plain")
        dest = self.write()
        for filename in ("summary.json", "events.csv", "hourly.csv"):
            self.assertEqual((plain / filename).read_bytes(), (dest / filename).read_bytes())
        html = (dest / "report.html").read_text(encoding="utf-8")
        self.assertIn('id="v3-comparison"', html)
        self.assertIn("Paired: 1 / 1", html)
        self.assertIn("Archive writer (recorded)", html)
        self.assertIn("async_closed_copy", html)
        self.assertIn(self.inspected["hashes"]["health.jsonl"], html)
        self.assertEqual(before, self.snapshot())
        latest = status(self.data)["latest_session"]
        recorded = latest["recorded_archive_writer"]
        self.assertEqual(recorded["terminal_accounting"]["writer"]["completed"], 2)

    def test_open_session_reports_diagnostics_but_rejects_suggestions(self):
        lines = self.log.read_text().splitlines()
        self.log.write_text("\n".join(lines[:-1]) + "\n")
        self.report = build_report(self.data, self.day)
        health = self.report["sessions"][0]["health"]["recorded_archive_writer"]
        self.assertIsNone(health["terminal_accounting"])
        self.assertEqual(health["configuration"]["max_jobs"], 8)
        latest = status(self.data)["latest_session"]
        self.assertIsNone(latest["recorded_archive_writer"]["terminal_accounting"])
        plain = write_report(self.report, self.data, self.root / "plain")
        html = (plain / "report.html").read_text(encoding="utf-8")
        self.assertIn("Live writer backlog is unavailable", html)
        self.assertIn("<td>Completed jobs</td><td>unavailable</td>", html)
        with self.assertRaisesRegex(ValueError, "closed"):
            self.write()
        self.assertFalse((self.root / "report").exists())

    def test_failed_or_inconsistent_terminal_rejected_before_publication(self):
        original = self.log.read_text()
        for key, value in (("completed", 1), ("failed", 1), ("state", "failed")):
            with self.subTest(key=key):
                rows = [json.loads(line) for line in original.splitlines()]
                rows[-1]["async_archive"]["writer"][key] = value
                self.log.write_text("".join(json.dumps(r)+"\n" for r in rows))
                self.report = build_report(self.data, self.day)
                with self.assertRaisesRegex(ValueError, "async accounting"):
                    self.write()
                self.assertFalse((self.root / "report").exists())

    def test_temporary_artifact_rejected(self):
        (self.session / "spectra" / ".partial.tmp").write_bytes(b"partial")
        with self.assertRaisesRegex(ValueError, "artifact"):
            self.write()

    def test_stale_report_terminal_rejected(self):
        self.report["sessions"][0]["health"]["recorded_archive_writer"]["terminal_accounting"] = None
        with self.assertRaisesRegex(ValueError, "rebuild report"):
            self.write()

    def test_changed_source_during_validation_rejected(self):
        actual = cr.verify_unchanged
        def change(inspected):
            self.log.write_text(self.log.read_text() + "\n")
            return actual(inspected)
        with patch.object(cr, "verify_unchanged", side_effect=change):
            with self.assertRaisesRegex(ValueError, "Source changed"):
                self.write()
        self.assertFalse((self.root / "report").exists())

    def test_incomplete_health_does_not_claim_terminal(self):
        with self.log.open("a") as stream:
            stream.write('{"partial":')
        report = build_report(self.data, self.day)
        self.assertIsNone(report["sessions"][0]["health"]["recorded_archive_writer"]["terminal_accounting"])
        self.assertIsNone(status(self.data)["latest_session"]["recorded_archive_writer"]["terminal_accounting"])

    def test_mixed_versions_preserve_report_science(self):
        other = fixtures.CampaignTests().make_session(self.data, "sync", offset=30)
        sync_runs = self.root / "sync-runs"
        cr.classify_session(cr.inspect_session(other), sync_runs)
        self.report = build_report(self.data, self.day)
        self.assertIsNone(self.report["totals"]["candidates_per_valid_hour"])
        for key, directory in (("combined_runs", "combined"), ("refinement_runs", "refinement"), ("v3_runs", "v03")):
            self.options[key].append(sync_runs / directory)
        plain = write_report(self.report, self.data, self.root / "plain")
        dest = self.write()
        for filename in ("summary.json", "events.csv", "hourly.csv"):
            self.assertEqual((plain / filename).read_bytes(), (dest / filename).read_bytes())
        self.assertIn("Paired: 2 / 2", (dest / "report.html").read_text(encoding="utf-8"))
        self.assertNotIn("recorded_archive_writer", next(s["health"] for s in self.report["sessions"] if s["session_id"] == "sync"))
