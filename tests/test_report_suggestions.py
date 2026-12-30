import copy
import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import unittest

import numpy as np

import classify
import classify_context
from classify_combined import run
from daily_report import build_report, parse_date, write_report
from report_suggestions import load_suggestions
from report_html import html_report
from tests import test_classify_combined as fixtures


class SuggestionTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.CombinedTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.root = fixture.root
        self.data = self.root/"data"
        self.data.mkdir()
        self.session = self.data/fixture.session.name
        shutil.move(str(fixture.session), self.session)
        self.run_dir = self.root/"result"
        run(self.session, fixture.m, fixture.c, self.run_dir)
        self.day = parse_date(fixture.event["utc_start"][:10])
        self.report = build_report(self.data, self.day)
        self.destination = self.root/"reports"/self.day.isoformat()

    def load(self, runs=None):
        return load_suggestions(self.report, self.data, self.destination,
                                runs if runs is not None else [self.run_dir])

    def rewrite(self, change):
        p = self.run_dir/"combined.csv"
        reader = csv.DictReader(io.StringIO(p.read_text(encoding="utf-8")))
        rows = list(reader)
        change(rows)
        buffer = io.StringIO(newline="")
        w = csv.DictWriter(buffer, reader.fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        p.write_bytes(buffer.getvalue().encode())
        mp = self.run_dir/"manifest.json"
        man = json.loads(mp.read_bytes())
        man["output_sha256"]["combined.csv"] = classify.sha(p.read_bytes())
        mp.write_text(json.dumps(man), encoding="utf-8")

    def test_scientific_outputs_identical_and_sources_unchanged(self):
        before = {p: p.read_bytes() for d in (self.data, self.run_dir) for p in d.rglob("*") if p.is_file()}
        saved = copy.deepcopy(self.report)
        plain = write_report(self.report, self.data, self.root/"plain")
        enriched = write_report(self.report, self.data, self.destination.parent,
                                combined_runs=[self.run_dir])
        for name in ("summary.json", "events.csv", "hourly.csv"):
            self.assertEqual((plain/name).read_bytes(), (enriched/name).read_bytes())
        document = (enriched/"report.html").read_text(encoding="utf-8")
        self.assertIn('id="automatic-suggestions"', document)
        self.assertIn("Analyzed: 1 / 1", document)
        self.assertIn("localized_transient_no_specific_context_pattern", document)
        self.assertEqual(self.report, saved)
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.assertNotIn('id="automatic-suggestions"', (plain/"report.html").read_text(encoding="utf-8"))

    def test_missing_run_for_other_session_not_analyzed(self):
        shutil.copytree(self.session, self.data/"other")
        self.report = build_report(self.data, self.day)
        suggestion = self.load()
        self.assertEqual(len(self.report["events"]), 2)
        self.assertEqual(len(suggestion["rows"]), 1)
        self.assertIn("Analyzed: 1 / 2", html_report(self.report, {"suggestions": suggestion}))
        self.assertIn("not analyzed", html_report(self.report, {"suggestions": suggestion}))

    def test_stale_source_rejected_before_output(self):
        p = self.session/"events.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            write_report(self.report,self.data,self.destination.parent,combined_runs=[self.run_dir])
        self.assertFalse(self.destination.exists())

    def test_tampered_result(self):
        p=self.run_dir/"combined.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            self.load()

    def test_duplicate_run(self):
        with self.assertRaises(ValueError):
            self.load([self.run_dir,self.run_dir])

    def test_forged_decision_with_matching_checksum(self):
        self.rewrite(lambda rows: rows[0].update(combined_reason="invented"))
        with self.assertRaises(ValueError):
            self.load()

    def test_missing_row_with_matching_checksum(self):
        self.rewrite(lambda rows: rows.clear())
        with self.assertRaises(ValueError):
            self.load()

    def test_real_conflicting_upstream_hints_remain_unknown(self):
        path = self.session/"spectra/S000001.npz"
        with np.load(path, allow_pickle=False) as archive:
            arrays = {key: archive[key] for key in archive.files}
        arrays["power_db_x10"][:,25] = -800
        np.savez_compressed(path, **arrays)
        context = self.root/"persistent-context"
        classify_context.run(self.session, context)
        combined = self.root/"conflicting-combined"
        run(self.session, self.fixture.m, context, combined)
        view = self.load([combined])
        row = next(iter(view["rows"].values()))
        self.assertEqual(row["combined_suggestion"], "unknown")
        self.assertEqual(row["combined_reason"], "conflicting_morphology_context")
        self.assertEqual(self.report["events"][0]["classification"],"pending")
        self.assertIn("Conflicting evidence: 1",html_report(self.report,{"suggestions":view}))

    def test_candidate_identity_mismatch(self):
        self.report["events"][0]["quality"]="interrupted"
        with self.assertRaises(ValueError):
            self.load()

    def test_run_destination_isolation(self):
        with self.assertRaises(ValueError):
            load_suggestions(self.report,self.data,self.run_dir/"report",[self.run_dir])

    def test_simulation_manifest_rejected(self):
        p=self.run_dir/"manifest.json"
        m=json.loads(p.read_bytes());m["simulation"]=True
        p.write_text(json.dumps(m),encoding="utf-8")
        with self.assertRaises(ValueError):
            self.load()

    def test_escaped_suggestion_provenance(self):
        view=self.load()
        attack='</script><img src=x onerror="alert(1)">'
        view["rows"][self.report["events"][0]["candidate_id"]]["morphology_reason"]=attack
        document=html_report(self.report,{"suggestions":view})
        self.assertNotIn(attack,document)
        data=re.search(r'<script type="application/json" id="presentation-data">(.*?)</script>',document,re.S).group(1)
        self.assertNotIn("<",data)
        self.assertEqual(json.loads(data)["suggestions"],view)


@unittest.skipUnless(importlib.util.find_spec("playwright"), "optional Playwright package is not installed")
class SuggestionBrowserTests(unittest.TestCase):
    def test_filters_viewer_pending_queue_and_static(self):
        from playwright.sync_api import Error, sync_playwright
        fixture=SuggestionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        shutil.copytree(fixture.session,fixture.data/"other")
        fixture.report=build_report(fixture.data,fixture.day)
        view=fixture.load()
        # The second row is deliberately not analyzed, not unknown.
        document=html_report(fixture.report,{"suggestions":view})
        path=fixture.root/"browser.html"
        path.write_text(document,encoding="utf-8")
        with sync_playwright() as pw:
            try:
                browser=pw.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
            except Error as error:
                self.skipTest(f"Optional Chromium browser is unavailable: {error}")
            page=browser.new_page(viewport={"width":1280,"height":800})
            errors=[]
            page.on("pageerror",lambda error: errors.append(str(error)))
            page.goto(path.as_uri())
            self.assertIn("2 filtered",page.locator("#filtered-count").inner_text())
            self.assertIn("not analyzed: 1",page.locator("#filtered-suggestions").inner_text())
            page.locator("#candidates tbody button").first.click()
            self.assertIn("Not analyzed",page.locator("#viewer-suggestion").inner_text())
            page.locator("#viewer-next-pending").click()
            self.assertIn("meteor_like",page.locator("#viewer-suggestion").inner_text())
            self.assertTrue(page.locator("#viewer-next-pending").is_disabled())
            page.locator("#viewer-close").click()
            page.locator("#filters-section summary").click()
            page.locator("#auto-suggestion").select_option("meteor_like")
            self.assertEqual(page.locator("#candidates tbody tr").count(),1)
            page.locator("#candidates tbody button").click()
            self.assertIn("localized_transient_no_specific_context_pattern",page.locator("#viewer-suggestion").inner_text())
            self.assertEqual(page.locator("#review-classification").input_value(),"pending")
            page.locator("#review-classification").select_option("unknown")
            page.locator("#viewer-close").click()
            page.locator("#review-queue").select_option("pending")
            self.assertEqual(page.locator("#candidates tbody tr").count(),0)
            page.locator("#auto-suggestion").select_option("")
            self.assertEqual(page.locator("#candidates tbody tr").count(),1)
            self.assertIn("not analyzed",page.locator("#candidates tbody tr").inner_text())
            page.locator("#review-queue").select_option("")
            page.locator("#evidence").select_option("conflict")
            self.assertEqual(page.locator("#candidates tbody tr").count(),0)
            page.locator("#evidence").select_option("")
            page.set_viewport_size({"width":390,"height":800})
            self.assertIn("Automatic:",page.locator("#candidate-cards").inner_text())
            self.assertEqual(errors,[])
            page.close()
            nojs=browser.new_page(java_script_enabled=False)
            nojs.goto(path.as_uri())
            self.assertIn("Analyzed: 1 / 2",nojs.locator("#automatic-suggestions").inner_text())
            browser.close()


if __name__=="__main__":
    unittest.main()
