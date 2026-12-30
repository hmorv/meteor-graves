import json
import tempfile
from pathlib import Path

import numpy as np
import classify_context
from tests import test_classify_v2
import unittest

import classify
import classify_v2 as v2
import diagnose_spectrum as diagnostic
import classify_v3 as v3
from tests import test_diagnose_spectrum as td


class RuleTests(unittest.TestCase):
    def row(self, update=None):
        def disperse(a):
            a["power_db_x10"][25:27, [5, 9, 13, 17, 33, 37]] = -900
            if update:
                update(a)
        row, frozen = td.ComponentTests().inspect(disperse)
        return dict(row, **frozen, diagnostic_status="ok", eligible_v2="yes", archive_status="ok")

    def test_disconnected_bins_promoted(self):
        row = self.row()
        self.assertEqual(row["gate_total_strong_width"], "fail")
        self.assertEqual(v3.component_gate(row), "pass")
        self.assertEqual(v3.decide(row), ("meteor_like", "local_component_very_short_transient"))
        result = v3.compare([row])[0]
        self.assertEqual(result["v3_changed"], "yes")
        self.assertEqual({k:result[k] for k in row}, row)

    def test_connected_component_rejected(self):
        def wide(a):
            a["power_db_x10"][25:27, 21:29] = -900
            a["power_db_x10"][25:27, 25] = -740
        row = self.row(wide)
        self.assertEqual(v3.component_gate(row), "fail")
        self.assertEqual(v3.decide(row)[0], "unknown")

    def test_width_boundary_and_absent_component(self):
        row = self.row()
        for value, expected in ((5., "pass"), (5.5, "fail"), ("", "not_evaluable"),
                                (0., "not_evaluable"), (float("nan"), "not_evaluable")):
            with self.subTest(value=value):
                self.assertEqual(v3.component_gate(dict(row, component_median_bins=value)), expected)
        self.assertEqual(v3.component_gate(dict(row, component_active_frames=0)), "not_evaluable")
        self.assertEqual(v3.decide(dict(row, component_active_frames=0))[0], "unknown")

    def test_every_other_clean_and_context_gate_unchanged(self):
        row = self.row()
        for gate in (*[g for g in diagnostic.CLEAN_GATES if g != "total_strong_width"],
                     "specific_context_absent", "no_nearby_candidates", "context_near_quiet",
                     "local_pre_quiet"):
            for value in ("fail", "not_evaluable"):
                with self.subTest(gate=gate, value=value):
                    self.assertEqual(v3.decide(dict(row, **{"gate_"+gate:value}))[0], "unknown")

    def test_short_peak_localization_and_post_context_unchanged(self):
        row = self.row()
        for gate in ("short_peak", "all_maxima_localized", "local_post_quiet"):
            self.assertEqual(v3.decide(dict(row, **{"gate_"+gate:"fail"}))[0], "unknown")

    def test_extended_decay_and_peak_required(self):
        row = self.row()
        row.update(gate_short_frame_count="fail", gate_extended_frame_count="pass",
                   gate_extended_duration="pass", gate_extended_peak="pass",
                   gate_tail_faded="pass", gate_event_decay="pass", gate_tail_decay="fail")
        self.assertEqual(v3.decide(row), ("meteor_like", "local_component_transient_with_decay"))
        for gate in ("extended_peak", "extended_duration", "tail_faded", "event_decay"):
            self.assertEqual(v3.decide(dict(row, **{"gate_"+gate:"fail"}))[0], "unknown")
        self.assertEqual(v3.decide(dict(row, gate_event_decay="fail", gate_tail_decay="pass"))[0],
                         "meteor_like")

    def test_preexisting_labels_and_ineligible_unchanged(self):
        row = self.row()
        for label in combined_labels():
            if label != "unknown":
                self.assertEqual(v3.decide(dict(row, v2_suggestion=label)), (label,"retained_v2"))
        for patch in (dict(eligible_v2="no"), dict(v1_reason="flagged_live_event"),
                      dict(archive_status="unavailable"), dict(diagnostic_status="archive_unavailable"),
                      dict(gate_total_strong_width="pass")):
            self.assertEqual(v3.decide(dict(row, **patch)), ("unknown","retained_v2"))

    def test_real_invalid_context_and_weak_peak(self):
        for update in (lambda a:a["valid"].__setitem__(1,False),
                       lambda a:a["broadband"].__setitem__(1,True),
                       lambda a:a["power_db_x10"].__setitem__((slice(25,27),25),-850)):
            self.assertEqual(v3.decide(self.row(update))[0], "unknown")


def combined_labels():
    return v3.combined.LABELS


class RunTests(unittest.TestCase):
    def setUp(self):
        td.RunTests.setUp(self)
        self.v3 = self.root/"v3"

    def run_v3(self):
        return v3.run(self.s,self.m,self.c,self.o,self.v3)

    def test_complete_run_preserves_v2_and_inputs(self):
        before = {p:p.read_bytes() for d in (self.s,self.m,self.c,self.o)
                  for p in d.rglob("*") if p.is_file()}
        m = self.run_v3()
        self.assertEqual(m["v2_counts"],m["v3_counts"])
        self.assertEqual(m["changed_count"],0)
        self.assertEqual(m["candidate_count"],1)
        self.assertEqual(json.loads((self.v3/"manifest.json").read_text()), m)
        for name,digest in m["output_sha256"].items():
            self.assertEqual(classify.sha((self.v3/name).read_bytes()),digest)
        self.assertEqual({p:p.read_bytes() for p in before},before)
        rows = v2.rows_from((self.v3/"comparison_v03.csv").read_bytes())
        old = v2.rows_from((self.o/"comparison.csv").read_bytes())
        self.assertEqual({k:rows[0][k] for k in v2.FIELDS},old[0])

    def test_end_to_end_width_rescue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session = root/"session"
            (session/"events").mkdir(parents=True)
            (session/"spectra").mkdir()
            row, arrays, event, hop, spacing = test_classify_v2.fixture()
            bins = [5, 9, 13, 17, 33, 37]
            arrays["power_db_x10"][500:502, bins] = -900
            event["power_db_x10"][25:27, bins] = -900
            np.savez_compressed(session/"events/E000001.npz", **event)
            np.savez_compressed(session/"spectra/S000001.npz", **arrays)
            (session/"session.json").write_text(json.dumps(dict(
                version="1.1.1", hop_s=hop, bin_hz=spacing, simulation=False)))
            (session/"events.csv").write_bytes(v2.table_bytes([row], list(row)))
            m, c, old, new = (root/n for n in ("morph", "context", "v2", "v3"))
            classify.run(session, m)
            classify_context.run(session, c)
            v2.run(session, m, c, old)
            result = v3.run(session, m, c, old, new)
            self.assertEqual(result["v2_counts"]["unknown"], 1)
            self.assertEqual(result["v3_counts"]["meteor_like"], 1)
            self.assertEqual(result["changed_count"], 1)

    def test_reject_tampered_frozen_decision_even_if_rehashed(self):
        p = self.o/"comparison.csv"
        rows = v2.rows_from(p.read_bytes())
        rows[0]["v2_reason"]="ambiguous_extended_morphology"
        p.write_bytes(v2.table_bytes(rows,v2.FIELDS))
        man = self.o/"manifest.json"
        m = json.loads(man.read_text())
        m["output_sha256"]["comparison.csv"]=classify.sha(p.read_bytes())
        man.write_text(json.dumps(m))
        with self.assertRaises(ValueError):
            self.run_v3()
        self.assertFalse(self.v3.exists())

    def test_reject_changed_archive(self):
        p=self.s/"events/E000001.npz"
        p.write_bytes(p.read_bytes()+b"changed")
        with self.assertRaises(ValueError):
            self.run_v3()
        self.assertFalse(self.v3.exists())

    def test_output_isolation_and_no_overwrite(self):
        for p in (self.s/"v3", self.o/"v3", self.root):
            with self.subTest(p=p), self.assertRaises(ValueError):
                v3.run(self.s,self.m,self.c,self.o,p)
        self.run_v3()
        with self.assertRaises(ValueError):
            self.run_v3()


if __name__ == "__main__":
    unittest.main()
