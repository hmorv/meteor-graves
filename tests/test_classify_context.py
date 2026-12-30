import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from classify_context import run, FIELDS


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.session = self.root / "source"
        (self.session/"spectra").mkdir(parents=True)
        self.output = self.root / "analysis"
        self.hop = .02
        self.f = np.arange(-250, 260, 10, dtype=float)
        self.start = 1800000000.
        self.end = self.start + .2
        self.t = self.start + (np.arange(-500, 510) + .5)*self.hop
        self.row = self.event("E000001", self.start, self.end)
        self.meta = {"version": "1.1.1", "hop_s": self.hop, "bin_hz": 10.,
                     "simulation": False}
        self.write_meta()
        self.write_events([self.row])

    def event(self, ident, start, end, peak=0, segment=0, quality="candidate"):
        def utc(t):
            return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()
        return dict(id=ident, utc_start=utc(start), utc_end=utc(end),
                    duration_s=str(end-start), quality=quality, segment=str(segment),
                    spectrogram=f"events/{ident}.npz", doppler_peak_hz=str(peak))

    def write_meta(self):
        (self.session/"session.json").write_text(json.dumps(self.meta))

    def write_events(self, rows):
        with (self.session/"events.csv").open("w", newline="") as s:
            w = csv.DictWriter(s, fieldnames=list(self.row))
            w.writeheader()
            w.writerows(rows)

    def arrays(self, kind="quiet"):
        p = np.full((len(self.t), len(self.f)), -1000, dtype=np.int16)
        if kind == "persistent":
            p[:, 25] = -800
        elif kind == "drift":
            indices = np.rint(8*(self.t-self.start-.1)/10).astype(int)+25
            p[np.arange(len(self.t)), indices] = -800
        elif kind == "different":
            p[self.t<self.start, 24] = -800
            p[self.t>=self.end, 26] = -800
        return dict(utc_unix=self.t.copy(), doppler_axis_hz=self.f.copy(), power_db_x10=p,
                    noise_dbfs=np.full(len(self.t), -100.), valid=np.ones(len(self.t), bool),
                    broadband=np.zeros(len(self.t), bool), segment=np.zeros(len(self.t), int))

    def save(self, arrays, name="S000001.npz", selection=slice(None)):
        np.savez_compressed(self.session/"spectra"/name,
                            **{k: v if k=="doppler_axis_hz" else v[selection]
                               for k, v in arrays.items()})

    def execute(self):
        manifest = run(self.session, self.output)
        with (self.output/"context.csv").open(newline="") as s:
            reader = csv.DictReader(s)
            self.assertEqual(reader.fieldnames, FIELDS)
            return list(reader), manifest

    def test_persistent_across_chunk_boundary(self):
        a = self.arrays("persistent")
        self.save(a, selection=slice(None, 505))
        self.save(a, "S000002.npz", slice(505, None))
        rows, manifest = self.execute()
        self.assertEqual(rows[0]["context_suggestion"], "persistent_narrowband_like")
        self.assertEqual(float(rows[0]["shared_persistent_fraction"]), 1)
        self.assertEqual(manifest["suggestion_counts"]["persistent_narrowband_like"], 1)

    def test_drifting_trace(self):
        self.save(self.arrays("drift"))
        rows, _ = self.execute()
        self.assertEqual(rows[0]["context_suggestion"], "drifting_track_like")
        self.assertAlmostEqual(float(rows[0]["track_slope_hz_s"]), 8, delta=1)

    def test_quiet_not_confirmed(self):
        self.save(self.arrays())
        rows, _ = self.execute()
        self.assertEqual(rows[0]["context_suggestion"], "unknown")
        self.assertEqual(rows[0]["reason"], "no_specific_context_pattern")

    def test_different_stationary_bins_not_persistent(self):
        self.save(self.arrays("different"))
        rows, _ = self.execute()
        self.assertEqual(rows[0]["context_suggestion"], "unknown")

    def test_missing_post_context(self):
        self.save(self.arrays("persistent"), selection=slice(None, 510))
        rows, _ = self.execute()
        self.assertEqual(rows[0]["reason"], "insufficient_context")

    def test_other_segment_not_used(self):
        a = self.arrays("persistent")
        a["segment"][510:] = 1
        self.save(a)
        rows, _ = self.execute()
        self.assertEqual(float(rows[0]["post_coverage"]), 0)
        self.assertEqual(rows[0]["context_suggestion"], "unknown")

    def test_broad_context_not_used(self):
        a = self.arrays("persistent")
        a["broadband"][:500] = True
        self.save(a)
        rows, _ = self.execute()
        self.assertEqual(float(rows[0]["pre_coverage"]), 0)

    def test_overlap_fails_closed(self):
        a = self.arrays("persistent")
        self.save(a)
        self.save(a, "S000002.npz")
        rows, _ = self.execute()
        self.assertEqual(rows[0]["reason"], "overlap_or_incompatible_axis")

    def test_shifted_grid_fails_closed(self):
        a = self.arrays("persistent")
        self.save(a)
        a["utc_unix"] += .005
        self.save(a, "S000002.npz")
        rows, _ = self.execute()
        self.assertEqual(rows[0]["context_suggestion"], "unknown")

    def test_corrupt_archive_fails_closed(self):
        self.save(self.arrays("persistent"))
        (self.session/"spectra/S000002.npz").write_bytes(b"bad")
        rows, manifest = self.execute()
        self.assertTrue(manifest["inventory_incomplete"])
        self.assertEqual(rows[0]["reason"], "incomplete_archive_inventory")

    def test_flagged_candidate_not_promoted(self):
        self.row["quality"] = "interrupted"
        self.write_events([self.row])
        self.save(self.arrays("persistent"))
        rows, _ = self.execute()
        self.assertEqual(rows[0]["reason"], "flagged_live_event")

    def test_nearby_ids_symmetric_no_merge(self):
        self.write_events([self.row, self.event("E000002", self.end+.1, self.end+.3, peak=10),
                           self.event("E000003", self.end+.5, self.end+.7, segment=1)])
        self.save(self.arrays())
        rows, manifest = self.execute()
        self.assertEqual(manifest["candidate_count"], 3)
        self.assertEqual(rows[0]["nearby_candidate_ids"], "E000002")
        self.assertEqual(rows[1]["nearby_candidate_ids"], "E000001")
        self.assertEqual(rows[2]["nearby_candidate_ids"], "")

    def test_provenance_no_mutation(self):
        self.save(self.arrays())
        before = {p: p.read_bytes() for p in self.session.rglob("*") if p.is_file()}
        _, manifest = self.execute()
        self.assertEqual(before, {p: p.read_bytes() for p in self.session.rglob("*") if p.is_file()})
        self.assertEqual(manifest["archive_inputs"][0]["sha256"],
                         hashlib.sha256(before[self.session/"spectra/S000001.npz"]).hexdigest())
        self.assertEqual(manifest["output_sha256"]["context.csv"],
                         hashlib.sha256((self.output/"context.csv").read_bytes()).hexdigest())
        self.assertEqual(json.loads((self.output/"manifest.json").read_text()), manifest)
        with self.assertRaises(ValueError):
            run(self.session, self.output)
        with self.assertRaises(ValueError):
            run(self.session, self.session/"derived")

    def test_simulation_opt_in(self):
        self.meta["simulation"] = True
        self.write_meta()
        self.save(self.arrays())
        with self.assertRaises(ValueError):
            run(self.session, self.output)
        self.assertTrue(run(self.session, self.output, allow_simulation=True)["simulation"])


if __name__ == "__main__":
    unittest.main()
