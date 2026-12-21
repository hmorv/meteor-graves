#!/usr/bin/env python3
"""Presentation tests for standalone offline daily reports."""
import copy
import csv
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from daily_report import EVENT_FIELDS, HOURLY_FIELDS, write_report
from report_html import html_report


class ReportHtmlTests(unittest.TestCase):
    def report(self):
        return {
            "date_utc": "2026-12-21",
            "provenance": {"report_schema_version": "2", "generated_utc": "2026-12-22T00:00:00Z"},
            "totals": {"recorded_s": 100, "valid_s": 80, "candidate_count": 2,
                       "flagged_count": 1, "reviewed_count": 1, "pending_count": 1,
                       "meteor_probable_count": 0, "compatibility_status": "incompatible",
                       "candidates_per_valid_hour": None},
            "sessions": [
                {"session_id": "a", "detector_version": "1.0", "events_complete": True,
                 "sample_rate": 192000, "fft_size": 16384,
                 "configuration": {"station": "TEST", "locator": "AA00"},
                 "health": {"gaps": 1, "scope": "whole session"}, "source": {}},
                {"session_id": "b", "detector_version": "1.1", "events_complete": True,
                 "sample_rate": 96000, "fft_size": 16384,
                 "configuration": {"station": "TEST", "locator": "AA00"},
                 "health": {"gaps": None}, "source": {}},
            ],
            "events": [
                {"candidate_id": "a/E1", "session_id": "a", "event_id": "E1",
                 "utc_start": "2026-12-21T01:00:00+01:00", "duration_s": "0.2",
                 "peak_bin_snr_db": "15", "doppler_peak_hz": "-30",
                 "quality": "candidate", "classification": "pending"},
                {"candidate_id": "b/E1", "session_id": "b", "event_id": "E1",
                 "utc_start": "2026-12-21T01:00:00Z", "duration_s": "2",
                 "peak_bin_snr_db": "25", "doppler_peak_hz": "15",
                 "quality": "interrupted", "classification": "unknown"},
            ],
            "hourly": [
                {"hour_utc": "2026-12-21T00:00:00Z", "candidate_count": 1,
                 "recorded_s": 100, "valid_s": 80, "coverage_45min": False,
                 "candidates_per_valid_hour": None,
                 "rate_status": "incompatible; rate withheld", "compatibility_status": "incompatible"},
                {"hour_utc": "2026-12-21T01:00:00Z", "candidate_count": 1,
                 "recorded_s": 0, "valid_s": 0, "coverage_45min": False,
                 "candidates_per_valid_hour": None, "rate_status": "no valid exposure"},
                {"hour_utc": "2026-12-21T02:00:00Z", "candidate_count": 0,
                 "recorded_s": 0, "valid_s": 0, "coverage_45min": False,
                 "candidates_per_valid_hour": None, "rate_status": "no valid exposure"},
            ],
            "warnings": ["incompatible configurations"],
            "limitations": ["Candidates are not confirmed meteors."],
        }

    def test_standalone_static_fallback_and_unchanged_input(self):
        report = self.report()
        original = copy.deepcopy(report)
        document = html_report(report)
        self.assertEqual(report, original)
        self.assertIn("<!doctype html>", document)
        self.assertIn("<noscript>", document)
        self.assertIn("not confirmed meteors", document)
        self.assertIn("incompatible; rate withheld", document)
        self.assertIn("no coverage / unknown", document)
        self.assertIn("1 (coverage unknown)", document)
        self.assertIn("a/E1", document)
        self.assertIn("b/E1", document)
        self.assertIn("2026-12-21T00:00:00Z", document)
        self.assertNotRegex(document, r'<script[^>]+src\s*=')
        self.assertNotRegex(document, r'<link[^>]+href\s*=')

    def test_untrusted_metadata_cannot_break_out_of_json_or_static_html(self):
        report = self.report()
        payload = '</script><img src=x onerror="alert(1)">&'
        report["sessions"][0]["configuration"]["station"] = payload
        report["warnings"].append(payload)
        report["events"][0]["candidate_id"] = payload
        document = html_report(report)
        self.assertNotIn(payload, document)
        self.assertIn("&lt;/script&gt;&lt;img", document)
        match = re.search(
            r'<script type="application/json" id="report-data">(.*?)</script>',
            document, re.DOTALL,
        )
        self.assertIsNotNone(match)
        embedded = json.loads(match.group(1))
        self.assertEqual(embedded["events"][0]["candidate_id"], payload)
        self.assertNotIn("<", match.group(1))

    def test_empty_and_missing_fields_are_unavailable(self):
        document = html_report({"date_utc": "2026-12-21"})
        self.assertIn("unavailable", document)
        self.assertIn("JavaScript is disabled", document)
        self.assertIn("No numeric values available", document)
        self.assertNotIn("NaN", document)

    def test_incomplete_session_does_not_display_false_zero(self):
        report = self.report()
        report["sessions"] = [{"session_id": "broken", "events_complete": False}]
        report["totals"].update(recorded_s=0, valid_s=0, candidate_count=0)
        document = html_report(report)
        self.assertIn("unknown (incomplete)", document)
        self.assertIn('<span>Recorded time</span><strong>unavailable', document)

    def test_json_and_csv_outputs_preserve_existing_schema_and_events(self):
        report = self.report()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            source = data / "observation"
            source.write_bytes(b"untouched")
            output = write_report(report, data, root / "reports")
            self.assertEqual(json.loads((output / "summary.json").read_text(
                encoding="utf-8")), report)
            with (output / "events.csv").open(newline="", encoding="utf-8") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(reader.fieldnames, EVENT_FIELDS)
                self.assertEqual(list(reader), report["events"])
            with (output / "hourly.csv").open(newline="", encoding="utf-8") as stream:
                self.assertEqual(csv.DictReader(stream).fieldnames, HOURLY_FIELDS)
            self.assertEqual(source.read_bytes(), b"untouched")


@unittest.skipUnless(importlib.util.find_spec("playwright"), "optional Playwright package is not installed")
class BrowserReportTests(unittest.TestCase):
   def test_file_report_interactions_and_export(self):
       from playwright.sync_api import Error, sync_playwright

       with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
           path = Path(temporary) / "report.html"
           path.write_text(html_report(ReportHtmlTests().report()), encoding="utf-8")
           try:
               browser = playwright.chromium.launch()
           except Error as error:
               self.skipTest(f"Optional Chromium browser is unavailable: {error}")
           page = browser.new_page(accept_downloads=True)
           page.goto(path.as_uri())
           self.assertIn("2 filtered", page.locator("#filtered-count").inner_text())
           page.locator('[data-sort="peak_bin_snr_db"]').click()
           page.locator('[data-sort="peak_bin_snr_db"]').click()
           self.assertIn("b/E1", page.locator("#candidates tbody tr").first.inner_text())
           page.locator("#session").select_option("a")
           self.assertEqual(page.locator("#candidates tbody tr").count(), 1)
           self.assertIn("not normalized", page.locator("#filtered-count").inner_text())
           self.assertIn("rate withheld", page.locator("#hourly-table").inner_text())
           self.assertIn("11.71875", page.locator("#doppler-note").inner_text())
           self.assertIn("-30", page.locator("#doppler-chart").inner_text())
           page.locator("#theme").click()
           self.assertEqual(page.locator("html").get_attribute("data-theme"), "dark")
           page.get_by_role("button", name="View spectrogram for a/E1").click()
           page.wait_for_function(
               "document.querySelector('#spectrogram').textContent.includes('unavailable')"
           )
           page.locator("#viewer-close").click()
           with page.expect_download() as downloaded:
               page.locator("#export").click()
           content = Path(downloaded.value.path()).read_text(encoding="utf-8")
           self.assertIn("a/E1", content)
           self.assertNotIn("b/E1", content)
           self.assertIn('"-30"', content)
           page.get_by_role("button", name="Reset filters").click()
           page.wait_for_function(
               "document.querySelector('#candidates tbody').children.length === 2"
           )
           browser.close()

   def test_modal_review_roundtrip_and_conflicts(self):
       from playwright.sync_api import Error, sync_playwright

       with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
           path = Path(temporary) / "report.html"
           path.write_text(html_report(ReportHtmlTests().report()), encoding="utf-8")
           try:
               browser = playwright.chromium.launch()
           except Error as error:
               self.skipTest(f"Optional Chromium browser is unavailable: {error}")
           page = browser.new_page(accept_downloads=True)
           page.goto(path.as_uri())
           page.locator('[data-sort="peak_bin_snr_db"]').click()
           page.locator('[data-sort="peak_bin_snr_db"]').click()
           page.get_by_role("button", name="View spectrogram for b/E1").click()
           self.assertIn("1 / 2", page.locator("#viewer-position").inner_text())
           page.locator("#viewer-close").focus()
           page.keyboard.press("ArrowRight")
           self.assertIn("2 / 2", page.locator("#viewer-position").inner_text())
           page.locator("#review-classification").select_option("meteor_probable")
           note = '=SUM(1,2)\n"quoted"'
           page.locator("#review-notes").fill(note)
           page.keyboard.press("Escape")
           self.assertFalse(page.locator("#viewer").evaluate("(e) => e.open"))
           self.assertEqual(page.evaluate("document.activeElement.getAttribute('aria-label')"),
                            "View spectrogram for b/E1")
           self.assertIn("unsaved changes", page.locator("#draft-status").inner_text())
           self.assertIn("incompatible configurations", page.locator("#warnings").inner_text())
           with page.expect_download() as downloaded:
               page.locator("#export-reviews").click()
           content = Path(downloaded.value.path()).read_text(encoding="utf-8")
           parsed = list(csv.DictReader(io.StringIO(content, newline="")))
           self.assertEqual(parsed[0]["candidate_id"], "a/E1")
           self.assertEqual(parsed[0]["notes"], "'" + note)

           def upload(text):
               page.locator("#import-reviews").set_input_files({
                   "name": "review.csv", "mimeType": "text/csv", "buffer": text.encode("utf-8"),
               })

           upload(content.replace("meteor_probable", "invalid"))
           page.wait_for_function("document.querySelector('#import-status').textContent.includes('Invalid classification')")
           page.once("dialog", lambda dialog: dialog.dismiss())
           upload(content.replace("meteor_probable", "aircraft"))
           page.wait_for_function("document.querySelector('#import-status').textContent.includes('cancelled')")
           self.assertIn("draft: meteor_probable", page.locator("#candidates tbody").inner_text())
           upload(content)
           page.wait_for_function("document.querySelector('#import-status').textContent.includes('Imported')")
           page.get_by_role("button", name="View spectrogram for a/E1").click()
           self.assertEqual(page.locator("#review-notes").input_value(), note)
           self.assertEqual(page.locator("#review-classification").input_value(), "meteor_probable")
           browser.close()


if __name__ == "__main__":
    unittest.main()
