#!/usr/bin/env python3
"""Presentation tests for standalone offline daily reports."""
import copy
import csv
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from daily_report import EVENT_FIELDS, HOURLY_FIELDS, write_report
from report_html import elapsed, html_report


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
        self.assertRegex(document, r'<span>Recorded time</span><strong[^>]*>unavailable')

    def test_elapsed_is_compact_and_retains_exact_value(self):
        report = self.report()
        report["totals"]["recorded_s"] = 2715.157
        document = html_report(report)
        self.assertIn('title="Exact: 2715.157 seconds">0 h 45 min 15.2 s', document)
        self.assertEqual(elapsed(3661.25), "1 h 1 min 1.2 s")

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
               browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
           except Error as error:
               self.skipTest(f"Optional Chromium browser is unavailable: {error}")
           page = browser.new_page(accept_downloads=True)
           page.goto(path.as_uri())
           self.assertIn("2 filtered", page.locator("#filtered-count").inner_text())
           page.locator('[data-sort="peak_bin_snr_db"]').click()
           page.locator('[data-sort="peak_bin_snr_db"]').click()
           self.assertIn("b/E1", page.locator("#candidates tbody tr").first.inner_text())
           page.locator("#filters-section summary").click()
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
               browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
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
           page.once("dialog", lambda dialog: dialog.accept())
           page.reload()
           self.assertIn("1 with unsaved changes", page.locator("#draft-status").inner_text())
           page.get_by_role("button", name="View spectrogram for a/E1").click()
           self.assertEqual(page.locator("#review-notes").input_value(), note)
           self.assertEqual(page.locator("#review-classification").input_value(), "meteor_probable")
           page.keyboard.press("Escape")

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

   def test_responsive_mobile_and_review_save_state(self):
       from playwright.sync_api import Error, sync_playwright

       with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
           path = Path(temporary) / "report.html"
           path.write_text(html_report(ReportHtmlTests().report()), encoding="utf-8")
           try:
               browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
           except Error as error:
               self.skipTest(f"Optional Chromium browser is unavailable: {error}")
           page = browser.new_page(accept_downloads=True)
           page.goto(path.as_uri())
           for width in (320, 375, 390, 768, 1024, 1920):
               page.set_viewport_size({"width": width, "height": 850})
               for theme in ("light", "dark"):
                   page.evaluate("(theme) => document.documentElement.dataset.theme = theme", theme)
                   page.wait_for_timeout(150)
                   dimensions = page.evaluate("""() => ({
                       viewport: document.documentElement.clientWidth,
                       page: document.documentElement.scrollWidth,
                       charts: Array.from(document.querySelectorAll('.chart'), chart =>
                           [chart.clientWidth, chart.scrollWidth])
                   })""")
                   self.assertLessEqual(dimensions["page"], dimensions["viewport"])
                   for client, scroll in dimensions["charts"]:
                       self.assertLessEqual(scroll, client)
           page.set_viewport_size({"width": 390, "height": 850})
           page.locator("#mobile-sort").select_option("peak_bin_snr_db:desc")
           self.assertIn("Session: b", page.locator("#candidate-cards article").first.inner_text())
           self.assertTrue(page.locator("#export-reviews").is_disabled())
           page.get_by_role("button", name="View spectrogram for b/E1").click()
           self.assertIn("1 / 2", page.locator("#viewer-position").inner_text())
           page.set_viewport_size({"width": 320, "height": 400})
           controls_visible = page.evaluate("""() => {
               const viewer = document.querySelector('#viewer');
               viewer.scrollTop = viewer.scrollHeight;
               return ['#viewer-close', '#viewer-prev', '#viewer-next'].every(selector => {
                   const bounds = document.querySelector(selector).getBoundingClientRect();
                   return bounds.top >= 0 && bounds.bottom <= innerHeight;
               });
           }""")
           self.assertTrue(controls_visible)
           page.keyboard.press("ArrowRight")
           page.locator("#review-classification").select_option("meteor_probable")
           page.locator("#review-notes").fill("first")
           page.keyboard.press("Escape")
           page.wait_for_function("document.activeElement.dataset.candidate === 'b/E1'")
           page.wait_for_timeout(200)
           self.assertEqual(page.evaluate("document.activeElement.dataset.candidate"), "b/E1")
           with page.expect_download() as downloaded:
               page.locator("#export-reviews").click()
           content = Path(downloaded.value.path()).read_text(encoding="utf-8")
           page.get_by_role("button", name="View spectrogram for a/E1").click()
           page.locator("#review-notes").fill("edited after export")
           page.keyboard.press("Escape")
           page.locator("#confirm-review-saved").click()
           self.assertIn("1 with unsaved changes", page.locator("#draft-status").inner_text())
           page.locator("#import-reviews").set_input_files({
               "name": "candidates.csv", "mimeType": "text/csv",
               "buffer": b"candidate_id,utc_start\na/E1,2026-12-21T00:00:00Z\n",
           })
           page.wait_for_function("document.querySelector('#import-status').textContent.includes('not a manual review CSV')")
           page.once("dialog", lambda dialog: dialog.accept())
           page.locator("#import-reviews").set_input_files({
               "name": "review.csv", "mimeType": "text/csv", "buffer": content.encode("utf-8"),
           })
           page.wait_for_function("document.querySelector('#import-status').textContent.includes('Imported')")
           self.assertIn("1 imported; 0 with unsaved changes", page.locator("#draft-status").inner_text())
           page.locator("#hide-empty-hours").check()
           self.assertEqual(page.locator("#hourly-table tbody tr:visible").count(), 1)
           browser.close()

   def test_drafts_survive_navigation_between_http_snapshots(self):
       import threading
       from playwright.sync_api import Error, sync_playwright
       from serve_reports import ReportServer

       with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
           root = Path(temporary)
           names = ["s-" + "a" * 32, "s-" + "b" * 32]
           for name in names:
               directory = root / "snapshots" / name / "2026-12-21"
               directory.mkdir(parents=True)
               (directory / "report.html").write_text(html_report(ReportHtmlTests().report()), encoding="utf-8")
               (directory.parent / "index.html").write_text("index", encoding="utf-8")
               (directory.parent / "status.json").write_text(json.dumps({
                   "report_generation": {"status": "complete", "completed_utc": "2000-01-01T00:00:00Z", "stale_after_s": 1800},
                   "copied_session": {"generated_utc": "2000-01-01T00:00:00Z", "stale_after_s": 120,
                                      "latest_session": {"latest_health_utc": "2000-01-01T00:00:00Z"}},
                   "live_acquisition": {"status": "not checked", "timestamp_utc": None, "freshness": "unknown"},
               }), encoding="utf-8")
           pointer = root / "current.json"
           pointer.write_text(json.dumps({"version": 1, "snapshot": names[0]}), encoding="utf-8")
           try:
               browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
           except Error as error:
               self.skipTest(f"Optional Chromium browser is unavailable: {error}")
           with ReportServer(("127.0.0.1", 0), root) as server:
               thread = threading.Thread(target=server.serve_forever, daemon=True)
               thread.start()
               try:
                   page = browser.new_page()
                   base = f"http://127.0.0.1:{server.server_port}/snapshots"
                   page.goto(f"{base}/{names[0]}/2026-12-21/report.html")
                   page.wait_for_function("document.querySelector('#generation-status').textContent.includes('stale')")
                   self.assertIn("stale", page.locator("#copy-status").inner_text())
                   self.assertIn("not checked", page.locator("#live-status").inner_text())
                   page.get_by_role("button", name="View spectrogram for a/E1").click()
                   page.locator("#review-classification").select_option("meteor_probable")
                   page.locator("#review-notes").fill("preserve across snapshots")
                   page.keyboard.press("Escape")
                   pointer.write_text(json.dumps({"version": 1, "snapshot": names[1]}), encoding="utf-8")
                   page.once("dialog", lambda dialog: dialog.accept())
                   page.reload()
                   self.assertIn("1 with unsaved changes", page.locator("#draft-status").inner_text())
                   page.get_by_role("link", name="Open latest report snapshot").wait_for()
                   page.once("dialog", lambda dialog: dialog.accept())
                   page.get_by_role("link", name="Open latest report snapshot").click()
                   self.assertIn(names[1], page.url)
                   self.assertIn("1 with unsaved changes", page.locator("#draft-status").inner_text())
                   page.get_by_role("button", name="View spectrogram for a/E1").click()
                   self.assertEqual(page.locator("#review-notes").input_value(), "preserve across snapshots")
                   self.assertEqual(page.locator("#review-classification").input_value(), "meteor_probable")
               finally:
                   browser.close()
                   server.shutdown()
                   thread.join(timeout=5)

   def test_disabled_browser_storage_warns_and_keeps_export_available(self):
       from playwright.sync_api import Error, sync_playwright

       with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
           path = Path(temporary) / "report.html"
           path.write_text(html_report(ReportHtmlTests().report()), encoding="utf-8")
           try:
               browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
           except Error as error:
               self.skipTest(f"Optional Chromium browser is unavailable: {error}")
           page = browser.new_page(accept_downloads=True)
           page.add_init_script("Object.defineProperty(window, 'sessionStorage', {get() {throw new Error('blocked');}})")
           page.goto(path.as_uri())
           self.assertIn("recovery failed", page.locator("#draft-status").inner_text())
           page.get_by_role("button", name="View spectrogram for a/E1").click()
           page.locator("#review-notes").fill("still exportable")
           page.keyboard.press("Escape")
           with page.expect_download() as downloaded:
               page.locator("#export-reviews").click()
           content = Path(downloaded.value.path()).read_text(encoding="utf-8")
           self.assertIn("still exportable", content)
           browser.close()


if __name__ == "__main__":
    unittest.main()
