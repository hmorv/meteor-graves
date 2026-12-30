import json
import unittest

import numpy as np

import classify
import classify_v2 as v2
import diagnose_spectrum as diagnostic
from tests import test_classify_v2


class ComponentTests(unittest.TestCase):
    def measure(self, values):
        return diagnostic.component_features(np.asarray(values, dtype=float),
                                             np.arange(11)*10., 5, 10.)

    def test_isolated_component_versus_distant_strong_bins(self):
        r = self.measure([[9, 0, 0, 0, 9, 20, 9, 0, 0, 0, 9],
                          [9, 0, 0, 0, 9, 20, 9, 0, 0, 0, 9]])
        self.assertEqual(r["component_median_bins"], 3)
        self.assertEqual(r["component_median_width_hz"], 30)
        self.assertEqual(r["outside_component_median_bins_active"], 2)
        self.assertEqual(r["component_multiple_runs_fraction_active"], 1)

    def test_broad_component_is_not_truncated_to_neighborhood(self):
        r = self.measure([[9, 9, 9, 9, 9, 20, 9, 9, 9, 9, 9]])
        self.assertEqual(r["component_max_bins"], 11)
        self.assertEqual(r["outside_component_max_bins_active"], 0)

    def test_no_local_component_is_not_zero_width(self):
        r = self.measure([[20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 20]])
        self.assertEqual(r["component_active_fraction"], 0)
        self.assertNotIn("component_median_bins", r)

    def test_seed_span_and_active_denominator(self):
        r = self.measure([[0, 0, 0, 20, 0, 0, 0, 0, 0, 0, 0],
                          [0]*11,
                          [0, 0, 0, 0, 0, 0, 0, 20, 0, 0, 0]])
        self.assertEqual(r["component_seed_span_hz"], 40)
        self.assertAlmostEqual(r["component_active_fraction"], 2/3)
        self.assertEqual(r["component_median_bins"], 1)

    def inspect(self, update):
        row, _, event, hop, spacing = test_classify_v2.fixture()
        update(event)
        old, feat, clean, loc = v2.local_features(row, event, hop, spacing)
        c = dict(reason="no_specific_context_pattern", nearby_candidate_ids="",
                 pre_near_occupancy="0", post_near_occupancy="0")
        feat.update(context_pre_near_occupancy=0., context_post_near_occupancy=0.)
        b = dict(combined_suggestion="unknown", combined_reason="ambiguous_evidence")
        label, reason = v2.decide(row,b,c,old,feat,clean,loc)
        frozen = dict(v1_suggestion="unknown",v1_reason="ambiguous_evidence",
                      v2_suggestion=label,v2_reason=reason)
        return diagnostic.diagnose(row,event,hop,spacing,frozen,c), frozen

    def test_dispersed_bins_fail_frozen_width_not_component_width(self):
        def update(a):
            a["power_db_x10"][25:27, [5, 9, 13, 17, 33, 37]] = -900
        r, frozen = self.inspect(update)
        self.assertEqual(r["gate_total_strong_width"],"fail")
        self.assertEqual(r["gate_no_wide_frame"],"pass")
        self.assertEqual(r["component_median_bins"],1)
        self.assertEqual(r["outside_component_median_bins_active"],6)
        self.assertEqual(frozen["v2_suggestion"],"unknown")

    def test_invalid_and_broadband_context_separate_gates(self):
        def update(a):
            a["valid"][1] = False
            a["broadband"][2] = True
        r, frozen = self.inspect(update)
        self.assertEqual(r["local_invalid_frames"],1)
        self.assertEqual(r["gate_all_context_valid"],"fail")
        self.assertEqual(r["gate_no_broadband_flag"],"fail")
        self.assertEqual(frozen["v2_suggestion"],"unknown")

    def test_short_clean_event_stays_promoted(self):
        r, frozen = self.inspect(lambda a:None)
        self.assertEqual(r["clean_gate_failures"],"")
        self.assertEqual(r["gate_short_peak"],"pass")
        self.assertEqual(frozen["v2_suggestion"],"meteor_like")


class RunTests(unittest.TestCase):
    def setUp(self):
        test_classify_v2.RunTests.setUp(self)
        v2.run(self.s,self.m,self.c,self.o)
        self.d = self.root/"diagnostic"

    def run_diagnostic(self):
        return diagnostic.run(self.s,self.m,self.c,self.o,self.d)

    def test_run_preserves_sources_and_frozen_results(self):
        before = {p:p.read_bytes() for d in (self.s,self.m,self.c,self.o)
                  for p in d.rglob("*") if p.is_file()}
        manifest = self.run_diagnostic()
        self.assertEqual(manifest["candidate_count"],1)
        self.assertEqual(manifest["eligible_count"],1)
        self.assertEqual(manifest["diagnostic_counts"],{"ok":1})
        raw = (self.d/"spectral_diagnostics.csv").read_bytes()
        rows = diagnostic.read_table(raw,diagnostic.FIELDS)
        original = diagnostic.read_table((self.o/"comparison.csv").read_bytes(),v2.FIELDS)
        self.assertEqual({k:rows["E000001"][k] for k in v2.FIELDS},original["E000001"])
        self.assertEqual(manifest["output_sha256"]["spectral_diagnostics.csv"],classify.sha(raw))
        self.assertEqual(json.loads((self.d/"manifest.json").read_text()),manifest)
        self.assertEqual({p:p.read_bytes() for p in before},before)

    def test_tampered_frozen_table_fails(self):
        p = self.o/"comparison.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            self.run_diagnostic()
        self.assertFalse(self.d.exists())

    def test_rehashed_false_decision_fails_replay(self):
        p = self.o/"comparison.csv"
        rows = v2.rows_from(p.read_bytes())
        rows[0]["v2_reason"]="ambiguous_extended_morphology"
        p.write_bytes(v2.table_bytes(rows,v2.FIELDS))
        m = self.o/"manifest.json"
        man = json.loads(m.read_text())
        man["output_sha256"]["comparison.csv"]=classify.sha(p.read_bytes())
        m.write_text(json.dumps(man))
        with self.assertRaisesRegex(ValueError,"replay mismatch"):
            self.run_diagnostic()
        self.assertFalse(self.d.exists())

    def test_changed_npz_fails(self):
        p=self.s/"events/E000001.npz"
        p.write_bytes(p.read_bytes()+b"changed")
        with self.assertRaises(ValueError):
            self.run_diagnostic()
        self.assertFalse(self.d.exists())

    def test_changed_context_archive_fails(self):
        p=self.s/"spectra/S000001.npz"
        p.write_bytes(p.read_bytes()+b"changed")
        with self.assertRaises(ValueError):
            self.run_diagnostic()

    def test_output_isolation_and_no_overwrite(self):
        for p in (self.s/"diag",self.o/"diag",self.root):
            with self.subTest(p=p), self.assertRaises(ValueError):
                diagnostic.run(self.s,self.m,self.c,self.o,p)
        self.run_diagnostic()
        with self.assertRaises(ValueError):
            self.run_diagnostic()


if __name__ == "__main__":
    unittest.main()
