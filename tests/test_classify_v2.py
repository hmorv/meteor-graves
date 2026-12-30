import csv
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import classify
import classify_context
import classify_v2 as v2


def fixture(kind="short"):
    hop, spacing, start = .02, 10., 1800000000.
    n = 2 if kind == "short" else 100 if kind in {"long", "flat"} else 12
    t = start+(np.arange(-500, n+500)+.5)*hop
    f = np.arange(-250, 260, spacing, dtype=float)
    p = np.full((len(t), len(f)), -1000, dtype=np.int16)
    if kind == "long":
        p[500:500+n, 25] = np.linspace(-740, -880, n).astype(np.int16)
    elif kind == "tail":
        p[500:500+n, 25] = -740
        p[500+n:500+n+10, 25] = np.linspace(-780, -960, 10).astype(np.int16)
    else:
        p[500:500+n, 25] = -740
    a = dict(utc_unix=t, doppler_axis_hz=f, power_db_x10=p,
             noise_dbfs=np.full(len(t), -100.), valid=np.ones(len(t), bool),
             broadband=np.zeros(len(t), bool), segment=np.zeros(len(t), int))
    def utc(x):
        return dt.datetime.fromtimestamp(x, dt.timezone.utc).isoformat()
    row = dict(id="E000001", utc_start=utc(start), utc_end=utc(start+n*hop),
               duration_s=str(n*hop), quality="candidate", segment="0",
               spectrogram="events/E000001.npz", doppler_peak_hz="0")
    event = {k: v if k=="doppler_axis_hz" else v[475:500+n+25].copy() for k,v in a.items()}
    return row, a, event, hop, spacing


class RuleTests(unittest.TestCase):
    def decision(self, kind, modify=None, context=None, baseline=None):
        row, _, event, hop, spacing = fixture(kind)
        if modify:
            modify(row, event)
        old, feat, clean, all_localized = v2.local_features(row,event,hop,spacing)
        c = dict(reason="no_specific_context_pattern", nearby_candidate_ids="")
        c.update(context or {})
        feat.update(context_pre_near_occupancy=c.get("pre_occ", 0.),
                    context_post_near_occupancy=c.get("post_occ", 0.))
        b = dict(combined_suggestion="unknown", combined_reason="ambiguous_evidence")
        b.update(baseline or {})
        return v2.decide(row,b,c,old,feat,clean,all_localized),feat

    def test_strong_two_frames(self):
        self.assertEqual(self.decision("short")[0], ("meteor_like", "strong_localized_very_short_transient"))

    def test_weak_short_unknown(self):
        def modify(r,a):
            a["power_db_x10"][25:27,25] = -850
        self.assertEqual(self.decision("short",modify)[0][0], "unknown")

    def test_long_with_decay(self):
        self.assertEqual(self.decision("long")[0], ("meteor_like", "localized_transient_with_decay"))

    def test_flat_long_unknown(self):
        self.assertEqual(self.decision("flat")[0][0], "unknown")

    def test_tail_with_decay(self):
        self.assertEqual(self.decision("tail")[0], ("meteor_like", "localized_transient_with_decay"))

    def test_context_blocks_promotions(self):
        for c in ({"reason":"insufficient_context"}, {"nearby_candidate_ids":"E000002"},
                  {"pre_occ":.5}, {"post_occ":.3}, {"pre_occ":None}):
            with self.subTest(c=c):
                self.assertEqual(self.decision("long",context=c)[0][0], "unknown")

    def test_broadband_or_invalid_context_blocks(self):
        for key in ("broadband","valid"):
            def modify(r,a):
                a[key][1] = (key=="broadband")
            with self.subTest(key=key):
                self.assertEqual(self.decision("long",modify)[0][0], "unknown")

    def test_preexisting_carrier_and_suggestion_unchanged(self):
        for label in ("carrier_like","meteor_like","broadband_like","drifting_track_like"):
            self.assertEqual(self.decision("long",baseline=dict(combined_suggestion=label))[0], (label,"retained_v1"))

    def test_flagged_or_conflicting_baseline_never_promoted(self):
        for reason in ("flagged_live_event","conflicting_morphology_context","context_unusable"):
            self.assertEqual(self.decision("long",baseline=dict(combined_reason=reason))[0], ("unknown","retained_v1"))

    def test_frequency_recurrence_exact_logged_frequency(self):
        row, *_ = fixture()
        other = dict(row,id="E000002",doppler_peak_hz="-355.47")
        first = dict(row,doppler_peak_hz="-367.19")
        outside = dict(row,id="E000003",doppler_peak_hz="-1100")
        counts, bins = v2.frequency_statistics([first,other,outside],11.71875)
        self.assertEqual(counts["E000001"], (1,1))
        self.assertEqual(counts["E000003"], (1,0))
        self.assertEqual([x["frequency_hz"] for x in bins],[-1100.,-367.19,-355.47])

    def test_trace_slope_finite(self):
        def modify(r,a):
            a["power_db_x10"][25:125,25] = -1000
            for i,k in enumerate(np.linspace(24,26,100).astype(int)):
                a["power_db_x10"][25+i,k] = -750
        _, f = self.decision("long",modify)
        self.assertGreater(f["localized_trace_slope_hz_s"],0)
        self.assertEqual(f["localized_trace_span_hz"],20)


class RunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.s=self.root/"session"
        (self.s/"events").mkdir(parents=True)
        (self.s/"spectra").mkdir()
        row, arrays, event, hop, spacing=fixture()
        np.savez_compressed(self.s/"events/E000001.npz",**event)
        np.savez_compressed(self.s/"spectra/S000001.npz",**arrays)
        (self.s/"session.json").write_text(json.dumps(dict(version="1.1.1",hop_s=hop,bin_hz=spacing,simulation=False)))
        (self.s/"events.csv").write_bytes(v2.table_bytes([row],list(row)))
        self.m=self.root/"morph"
        self.c=self.root/"context"
        self.o=self.root/"v2"
        classify.run(self.s,self.m)
        classify_context.run(self.s,self.c)

    def test_complete_comparison_and_immutable_inputs(self):
        before={p:p.read_bytes() for d in (self.s,self.m,self.c) for p in d.rglob("*") if p.is_file()}
        manifest=v2.run(self.s,self.m,self.c,self.o)
        self.assertEqual(manifest["v1_counts"]["unknown"],1)
        self.assertEqual(manifest["v2_counts"]["meteor_like"],1)
        self.assertEqual(manifest["changed_count"],1)
        rows=v2.rows_from((self.o/"comparison.csv").read_bytes())
        self.assertEqual(rows[0]["review_required"],"yes")
        self.assertEqual(rows[0]["changed"],"yes")
        self.assertEqual({p:p.read_bytes() for p in before},before)
        for name, digest in manifest["output_sha256"].items():
            self.assertEqual(classify.sha((self.o/name).read_bytes()),digest)
        self.assertEqual(json.loads((self.o/"manifest.json").read_text()),manifest)

    def test_reject_modified_event_archive(self):
        p=self.s/"events/E000001.npz"
        p.write_bytes(p.read_bytes()+b"changed")
        with self.assertRaises(ValueError):
            v2.run(self.s,self.m,self.c,self.o)
        self.assertFalse(self.o.exists())

    def test_reject_modified_continuous_archive(self):
        p=self.s/"spectra/S000001.npz"
        p.write_bytes(p.read_bytes()+b"changed")
        with self.assertRaises(ValueError):
            v2.run(self.s,self.m,self.c,self.o)
        self.assertFalse(self.o.exists())

    def test_reject_stale_inventory(self):
        (self.s/"spectra/S000002.npz").write_bytes(b"new")
        with self.assertRaises(ValueError):
            v2.run(self.s,self.m,self.c,self.o)

    def test_reject_tampered_context_table(self):
        p=self.c/"context.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(ValueError):
            v2.run(self.s,self.m,self.c,self.o)

    def test_output_isolation(self):
        for p in (self.s/"v2",self.c/"v2",self.root):
            with self.subTest(p=p), self.assertRaises(ValueError):
                v2.run(self.s,self.m,self.c,p)
        v2.run(self.s,self.m,self.c,self.o)
        with self.assertRaises(ValueError):
            v2.run(self.s,self.m,self.c,self.o)


if __name__ == "__main__":
    unittest.main()
