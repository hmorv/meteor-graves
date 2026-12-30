import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np

import classify
import classify_combined
import classify_context
import classify_v2 as v2
import classify_v3 as v3
from daily_report import build_report, parse_date, write_report
from report_suggestions import load_suggestions
from tests.test_classify_v2 import fixture


class V3ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root/"data"
        self.s = self.data/"session"
        (self.s/"events").mkdir(parents=True)
        (self.s/"spectra").mkdir()
        row, arrays, event, hop, spacing = fixture()
        bins = [5,9,13,17,33,37]
        arrays["power_db_x10"][500:502,bins] = -900
        event["power_db_x10"][25:27,bins] = -900
        np.savez_compressed(self.s/"events/E000001.npz",**event)
        np.savez_compressed(self.s/"spectra/S000001.npz",**arrays)
        (self.s/"session.json").write_text(json.dumps(dict(
            version="1.1.1",hop_s=hop,bin_hz=spacing,simulation=False)))
        (self.s/"events.csv").write_bytes(v2.table_bytes([row],list(row)))
        m,c,self.b,self.r,self.v = (self.root/n for n in ("morph","context","combined","v2","v3"))
        classify.run(self.s,m)
        classify_context.run(self.s,c)
        classify_combined.run(self.s,m,c,self.b)
        v2.run(self.s,m,c,self.r)
        v3.run(self.s,m,c,self.r,self.v)
        self.day = parse_date(row["utc_start"][:10])
        self.report = build_report(self.data,self.day)
        self.out = self.root/"reports"
        self.dest = self.out/self.day.isoformat()

    def load(self, runs=None, v2_runs=None):
        return load_suggestions(self.report,self.data,self.dest,[self.b],
                                [self.r] if v2_runs is None else v2_runs,
                                [self.v] if runs is None else runs)

    def write(self):
        return write_report(self.report,self.data,self.out,combined_runs=[self.b],
                            refinement_runs=[self.r],v3_runs=[self.v])

    def change_manifest(self, change):
        p = self.v/"manifest.json"
        m = json.loads(p.read_bytes())
        change(m)
        p.write_text(json.dumps(m),encoding="utf-8")

    def rewrite(self, change):
        p = self.v/"comparison_v03.csv"
        rows = v2.rows_from(p.read_bytes())
        change(rows)
        p.write_bytes(v2.table_bytes(rows,v3.FIELDS))
        self.change_manifest(lambda m:m["output_sha256"].update({"comparison_v03.csv":classify.sha(p.read_bytes())}))

    def test_paired_daily_stats_and_source_immutability(self):
        before = {p:p.read_bytes() for d in (self.data,self.b,self.r,self.v)
                  for p in d.rglob("*") if p.is_file()}
        report_before=copy.deepcopy(self.report)
        plain=write_report(self.report,self.data,self.root/"plain",combined_runs=[self.b],refinement_runs=[self.r])
        dest=self.write()
        html=(dest/"report.html").read_text(encoding="utf-8")
        self.assertIn('id="v3-comparison"',html)
        self.assertIn("Paired: 1 / 1 · Changed: 1 · Not compared: 0",html)
        self.assertNotIn('id="v3-comparison"',(plain/"report.html").read_text(encoding="utf-8"))
        row=next(iter(self.load()["v3"]["rows"].values()))
        self.assertEqual((row["v2_suggestion"],row["v3_suggestion"]),("unknown","meteor_like"))
        for name in ("summary.json","events.csv","hourly.csv"):
            self.assertEqual((plain/name).read_bytes(),(dest/name).read_bytes())
        self.assertEqual(self.report,report_before)
        self.assertEqual({p:p.read_bytes() for p in before},before)

    def test_partial_coverage(self):
        shutil.copytree(self.s,self.data/"other")
        self.report=build_report(self.data,self.day)
        self.assertEqual(len(self.load()["v3"]["rows"]),1)
        self.assertEqual(len(self.report["events"]),2)

    def test_v2_required_and_duplicate_rejected(self):
        for v2runs,runs in (([],[self.v]),([self.r],[self.v,self.v])):
            with self.subTest(v2runs=v2runs,runs=runs),self.assertRaises(ValueError):
                self.load(runs=runs,v2_runs=v2runs)

    def test_tampered_output_fails_before_publication(self):
        p=self.v/"comparison_v03.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            self.write()
        self.assertFalse(self.dest.exists())

    def test_forged_decision_with_matching_checksum(self):
        self.rewrite(lambda rows:rows[0].update(v3_suggestion="carrier_like"))
        with self.assertRaises(ValueError):
            self.load()

    def test_forged_frozen_row(self):
        self.rewrite(lambda rows:rows[0].update(near_peak_db="21"))
        with self.assertRaises(ValueError):
            self.load()

    def test_forged_gate(self):
        self.rewrite(lambda rows:rows[0].update(gate_short_peak="fail"))
        with self.assertRaises(ValueError):
            self.load()

    def test_missing_inventory(self):
        self.rewrite(lambda rows:rows.clear())
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_frozen_hash(self):
        self.change_manifest(lambda m:m.update(frozen_comparison_sha256="0"*64))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_counts(self):
        self.change_manifest(lambda m:m.update(changed_count=0))
        with self.assertRaises(ValueError):
            self.load()

    def test_wrong_code(self):
        self.change_manifest(lambda m:m["code_sha256"].update({"classify_v3.py":"0"*64}))
        with self.assertRaises(ValueError):
            self.load()

    def test_isolation(self):
        with self.assertRaises(ValueError):
            load_suggestions(self.report,self.data,self.v/"report",[self.b],[self.r],[self.v])


@unittest.skipUnless(importlib.util.find_spec("playwright"),"optional Playwright package is not installed")
class V3BrowserTests(unittest.TestCase):
    def test_filters_viewer_mobile_and_drafts(self):
        from playwright.sync_api import Error,sync_playwright
        f=V3ReportTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        shutil.copytree(f.s,f.data/"other")
        f.report=build_report(f.data,f.day)
        dest=f.write()
        with sync_playwright() as pw:
            try:
                browser=pw.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
            except Error as error:
                self.skipTest(f"Optional Chromium browser is unavailable: {error}")
            page=browser.new_page(viewport={"width":1280,"height":800})
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto((dest/"report.html").as_uri())
            self.assertIn("Paired: 1 / 2 · Changed: 1 · Not compared: 1",page.locator("#v3-comparison").inner_text())
            page.locator("#filters-section summary").click()
            page.locator("#v3-state").select_option("changed")
            page.locator("#v3-suggestion").select_option("meteor_like")
            self.assertEqual(page.locator("#candidates tbody tr").count(),1)
            page.locator("#candidates tbody button").click()
            self.assertIn("v0.2: unknown · v0.3: meteor_like",page.locator("#viewer-v3").inner_text())
            self.assertEqual(page.locator("#review-classification").input_value(),"pending")
            page.locator("#viewer-close").click()
            page.locator("#v3-suggestion").select_option("")
            page.locator("#v3-state").select_option("not compared")
            self.assertEqual(page.locator("#candidates tbody tr").count(),1)
            page.locator("#candidates tbody button").click()
            self.assertIn("Not compared",page.locator("#viewer-v3").inner_text())
            page.locator("#viewer-close").click()
            page.locator("#v3-state").select_option("changed")
            page.set_viewport_size({"width":390,"height":800})
            self.assertIn("v0.3: meteor_like · changed",page.locator("#candidate-cards").inner_text())
            self.assertEqual(errors,[])
            browser.close()


if __name__=="__main__":
    unittest.main()
