import copy
import csv
import importlib.util
import json
import os
import shutil
import unittest

import classify
import classify_combined
import classify_v2
from daily_report import build_report, parse_date, write_report
from report_suggestions import load_suggestions
from tests import test_classify_v2 as fixtures


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.RunTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.data = self.root/"data"
        self.data.mkdir()
        self.session = self.data/fixture.s.name
        shutil.move(str(fixture.s), self.session)
        self.baseline = self.root/"combined"
        self.refinement = fixture.o
        classify_combined.run(self.session, fixture.m, fixture.c, self.baseline)
        classify_v2.run(self.session, fixture.m, fixture.c, self.refinement)
        event = classify.event_rows((self.session/"events.csv").read_bytes())[0]
        self.day = parse_date(event["utc_start"][:10])
        self.report = build_report(self.data,self.day)
        self.output = self.root/"reports"
        self.dest = self.output/self.day.isoformat()

    def load(self, baseline=None, runs=None):
        return load_suggestions(self.report,self.data,self.dest,
                                [self.baseline] if baseline is None else baseline,
                                [self.refinement] if runs is None else runs)

    def manifest(self, change):
        p = self.refinement/"manifest.json"
        m = json.loads(p.read_bytes())
        change(m)
        p.write_text(json.dumps(m), encoding="utf-8")

    def rewrite(self, name, change):
        p = self.refinement/name
        with p.open(encoding="utf-8",newline="") as stream:
            reader = csv.DictReader(stream)
            rows = list(reader)
        change(rows)
        p.write_bytes(classify_v2.table_bytes(rows,reader.fieldnames))
        self.manifest(lambda m: m["output_sha256"].update({name:classify.sha(p.read_bytes())}))

    def test_paired_counts_and_independent_outputs(self):
        before = {p:p.read_bytes() for d in (self.data,self.baseline,self.refinement)
                  for p in d.rglob("*") if p.is_file()}
        report_before = copy.deepcopy(self.report)
        plain = write_report(self.report,self.data,self.root/"plain",combined_runs=[self.baseline])
        enriched = write_report(self.report,self.data,self.output,combined_runs=[self.baseline],
                                refinement_runs=[self.refinement])
        for name in ("summary.json","events.csv","hourly.csv"):
            self.assertEqual((plain/name).read_bytes(),(enriched/name).read_bytes())
        self.assertNotIn('id="refinement-comparison"',(plain/"report.html").read_text(encoding="utf-8"))
        html = (enriched/"report.html").read_text(encoding="utf-8")
        self.assertIn("Paired: 1 / 1 · Changed: 1 · Not compared: 0",html)
        row = next(iter(self.load()["refinement"]["rows"].values()))
        self.assertEqual((row["v1_suggestion"],row["v2_suggestion"]),("unknown","meteor_like"))
        self.assertEqual(self.report,report_before)
        self.assertEqual({p:p.read_bytes() for p in before},before)

    def test_unpaired_separate_from_unknown(self):
        shutil.copytree(self.session,self.data/"other")
        self.report = build_report(self.data,self.day)
        view = self.load()
        self.assertEqual(len(view["refinement"]["rows"]),1)
        self.assertEqual(len(self.report["events"]),2)

    def test_baseline_required(self):
        with self.assertRaises(ValueError):
            self.load(baseline=[])

    def test_duplicate_run_rejected(self):
        with self.assertRaises(ValueError):
            self.load(runs=[self.refinement,self.refinement])

    def test_tampered_output_rejected_before_publication(self):
        p = self.refinement/"comparison.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            write_report(self.report,self.data,self.output,combined_runs=[self.baseline],
                         refinement_runs=[self.refinement])
        self.assertFalse(self.dest.exists())

    def test_wrong_baseline_hash(self):
        self.manifest(lambda m:m.update(baseline_combined_sha256="0"*64))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_upstream_hash(self):
        self.manifest(lambda m:m["upstream"]["context"]["file_sha256"].update({"context.csv":"0"*64}))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_code_hash(self):
        self.manifest(lambda m:m["code_sha256"].update({"classify.py":"0"*64}))
        with self.assertRaises(ValueError):
            self.load()

    def test_forged_decision_with_matching_checksum(self):
        self.rewrite("comparison.csv",lambda rows:rows[0].update(v2_reason="invented"))
        with self.assertRaises(ValueError):
            self.load()

    def test_forged_evidence_with_matching_checksum(self):
        self.rewrite("comparison.csv",lambda rows:rows[0].update(near_peak_db="10"))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_identity_with_matching_checksum(self):
        self.rewrite("comparison.csv",lambda rows:rows[0].update(archive_sha256="0"*64))
        with self.assertRaises(ValueError):
            self.load()

    def test_missing_inventory_with_matching_checksum(self):
        self.rewrite("comparison.csv",lambda rows:rows.clear())
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_frequency_counts_with_matching_checksum(self):
        self.rewrite("frequency_bins.csv",lambda rows:rows[0].update(candidate_count="9"))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_manifest_count(self):
        self.manifest(lambda m:m.update(changed_count=0))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_parameters(self):
        self.manifest(lambda m:m["parameters"].update(short_min_peak_db=10))
        with self.assertRaises(ValueError):
            self.load()

    def test_isolation(self):
        with self.assertRaises(ValueError):
            load_suggestions(self.report,self.data,self.refinement/"report",[self.baseline],[self.refinement])


@unittest.skipUnless(importlib.util.find_spec("playwright"), "optional Playwright package is not installed")
class ComparisonBrowserTests(unittest.TestCase):
    def test_comparison_filters_mobile_viewer_and_manual_review(self):
        from playwright.sync_api import Error,sync_playwright
        fixture = ComparisonTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        shutil.copytree(fixture.session,fixture.data/"other")
        fixture.report = build_report(fixture.data,fixture.day)
        dest = write_report(fixture.report,fixture.data,fixture.output,combined_runs=[fixture.baseline],
                            refinement_runs=[fixture.refinement])
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
            except Error as error:
                self.skipTest(f"Optional Chromium browser is unavailable: {error}")
            page = browser.new_page(viewport={"width":1280,"height":800})
            errors = []
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto((dest/"report.html").as_uri())
            self.assertIn("Paired: 1 / 2 · Changed: 1 · Not compared: 1",
                          page.locator("#refinement-comparison").inner_text())
            page.locator("#filters-section summary").click()
            page.locator("#refinement-state").select_option("changed")
            self.assertEqual(page.locator("#candidates tbody tr").count(),1)
            page.locator("#refined-suggestion").select_option("meteor_like")
            page.locator("#candidates tbody button").click()
            self.assertIn("v0.1: unknown · v0.2: meteor_like",page.locator("#viewer-refinement").inner_text())
            self.assertEqual(page.locator("#review-classification").input_value(),"pending")
            page.locator("#review-classification").select_option("unknown")
            page.locator("#viewer-close").click()
            page.locator("#review-queue").select_option("pending")
            self.assertEqual(page.locator("#candidates tbody tr").count(),0)
            page.locator("#review-queue").select_option("")
            page.locator("#refined-suggestion").select_option("")
            page.locator("#refinement-state").select_option("not compared")
            self.assertEqual(page.locator("#candidates tbody tr").count(),1)
            page.locator("#candidates tbody button").click()
            self.assertIn("Not compared",page.locator("#viewer-refinement").inner_text())
            page.locator("#viewer-close").click()
            page.locator("#refinement-state").select_option("")
            page.set_viewport_size({"width":390,"height":800})
            self.assertIn("v0.2: meteor_like · changed",page.locator("#candidate-cards").inner_text())
            self.assertEqual(errors,[])
            nojs = browser.new_page(java_script_enabled=False)
            nojs.goto((dest/"report.html").as_uri())
            self.assertIn("Paired: 1 / 2",nojs.locator("#refinement-comparison").inner_text())
            browser.close()


if __name__ == "__main__":
    unittest.main()
