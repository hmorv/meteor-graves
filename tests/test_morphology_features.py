import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import morphology_features as mf


class MorphologyFeaturesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.session = self.root / "source"
        (self.session / "spectra").mkdir(parents=True)
        self.output = self.root / "analysis"
        self.hop = 1024 / 48000  # 21.333 ms, campaign-like hop
        self.spacing = 11.71875
        self.axis = np.arange(-50, 51) * self.spacing
        self.k = 50
        self.start = 1800000000.123
        self.n = 12
        self.side = int(mf.PARAMETERS["context_s"] / self.hop)
        self.guard = int(np.ceil(mf.PARAMETERS["guard_s"] / self.hop))
        self.offset = self.side + self.guard
        self.indices = np.arange(-self.offset, self.n + self.offset)
        self.t = self.start + (self.indices + .5)*self.hop
        self.inside = (self.indices >= 0) & (self.indices < self.n)
        self.pre = self.indices < -self.guard
        self.post = self.indices >= self.n + self.guard
        self.meta = {"version": "1.2.0-dev", "hop_s": self.hop, "bin_hz": self.spacing}
        self.write_meta()
        self.row = self.event("E000001")
        self.write_events([self.row])

    def event(self, ident):
        def utc(timestamp):
            return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).isoformat(timespec="milliseconds")
        return dict(id=ident, utc_start=utc(self.start), utc_end=utc(self.start+self.n*self.hop),
                    duration_s=str(self.n*self.hop), doppler_peak_hz="0", segment="0",
                    quality="candidate", spectrogram=f"events/{ident}.npz")

    def write_meta(self):
        (self.session/"session.json").write_text(json.dumps(self.meta), encoding="utf-8")

    def write_events(self, rows):
        with (self.session/"events.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def arrays(self):
        return dict(utc_unix=self.t.copy(), doppler_axis_hz=self.axis.copy(),
                    power_db_x10=np.full((len(self.t), len(self.axis)), -1000, dtype=np.int16),
                    noise_dbfs=np.full(len(self.t), -100., dtype=np.float32),
                    valid=np.ones(len(self.t), dtype=bool), broadband=np.zeros(len(self.t), dtype=bool),
                    segment=np.zeros(len(self.t), dtype=int))

    def features(self, *arrays):
        return mf.window_features(self.row, mf.event_grid(self.row, self.hop), self.hop, arrays)

    def save(self, arrays, name="S000001.npz", selection=slice(None)):
        np.savez_compressed(self.session/"spectra"/name,
                            **{k: v if k == "doppler_axis_hz" else v[selection] for k, v in arrays.items()})

    def review_long_fixture(self):
        # Campaign-like 15.23 s pulse with full pre/post context. The live
        # duration flag is independent of valid or missing spectral frames.
        self.n = 714
        self.indices = np.arange(-self.offset, self.n + self.offset)
        self.t = self.start + (self.indices + .5)*self.hop
        self.inside = (self.indices >= 0) & (self.indices < self.n)
        self.pre = self.indices < -self.guard
        self.post = self.indices >= self.n + self.guard
        self.row = self.event("E000001")
        self.row["quality"] = "review_long"
        self.write_events([self.row])
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = -800
        return a

    def opted_features(self, *arrays):
        return mf.window_features(self.row, mf.event_grid(self.row, self.hop),
                                  self.hop, arrays, include_review_long=True)

    def test_review_long_requires_explicit_opt_in(self):
        a = self.review_long_fixture()
        f = self.features(a)
        self.assertEqual(f["feature_status"], "flagged_live_event")
        self.assertNotIn("event_near_contrast_peak_db", f)
        opt = self.opted_features(a)
        self.assertEqual(opt["feature_status"], "ok")
        self.assertEqual(opt["event_coverage"], 1.)
        self.assertEqual(opt["ridge_linked_frames"], self.n)
        self.assertEqual(opt["ridge_contrast_plateau_fraction"], 1.)
        self.assertEqual(self.row["quality"], "review_long")

    def test_review_long_invalid_event_still_withheld(self):
        a = self.review_long_fixture()
        a["valid"][self.offset] = False
        f = self.opted_features(a)
        self.assertEqual(f["feature_status"], "incomplete_event")
        self.assertNotIn("ridge_fragment_slope_hz_s", f)

    def test_review_long_missing_context_still_withheld(self):
        a = self.review_long_fixture()
        a["valid"][:self.side] = False
        f = self.opted_features(a)
        self.assertEqual(f["feature_status"], "insufficient_context")
        self.assertNotIn("event_near_contrast_peak_db", f)

    def test_review_long_off_grid_still_withheld(self):
        a = self.review_long_fixture()
        self.row["doppler_peak_hz"] = "1.5"
        self.assertEqual(self.opted_features(a)["feature_status"], "peak_off_grid_or_edge")

    def test_other_live_flags_are_not_admitted(self):
        a = self.arrays()
        for quality in ("gap", "long_limit", "shutdown", "unknown"):
            with self.subTest(quality=quality):
                self.row["quality"] = quality
                f = self.opted_features(a)
                self.assertEqual(f["feature_status"], "flagged_live_event")
                self.assertNotIn("event_near_contrast_peak_db", f)

    def test_opt_in_manifest_and_original_flag(self):
        a = self.review_long_fixture()
        self.save(a)
        original = (self.session/"events.csv").read_bytes()
        man = mf.run(self.session, self.output, include_review_long=True)
        self.assertEqual(man["review_long_selected_count"], 1)
        self.assertEqual(man["review_long_measured_count"], 1)
        self.assertEqual(man["allowed_live_qualities"], ["candidate", "review_long"])
        self.assertTrue(man["include_review_long"])
        row, = csv.DictReader((self.output/"morphology_features.csv").read_text().splitlines())
        self.assertEqual(row["quality"], "review_long")
        self.assertEqual(row["feature_status"], "ok")
        self.assertEqual((self.session/"events.csv").read_bytes(), original)

    def test_candidate_numerical_fields_unchanged_by_opt_in(self):
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = -800
        self.assertEqual(self.features(a), self.opted_features(a))

    def test_isolated_transient(self):
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = -800
        f = self.features(a)
        self.assertEqual(f["feature_status"], "ok")
        self.assertEqual(f["event_coverage"], 1)
        self.assertEqual(f["pre_near_occupancy"], 0)
        self.assertEqual(f["post_near_occupancy"], 0)
        self.assertEqual(f["shared_persistent_band_count"], 0)
        self.assertEqual(f["event_near_contrast_peak_db"], 20)
        self.assertEqual(f["event_near_contrast_occupancy"], 1)
        self.assertNotIn("persistent_band_spacing_median_hz", f)

    def test_steady_tone_has_no_context_contrast(self):
        a = self.arrays()
        a["power_db_x10"][:, self.k] = -800
        f = self.features(a)
        self.assertEqual(f["pre_near_occupancy"], 1)
        self.assertEqual(f["shared_near_bin_fraction"], 1)
        self.assertEqual(f["event_near_excess_peak_db"], 20)
        self.assertEqual(f["event_near_contrast_peak_db"], 0)
        self.assertEqual(f["event_near_contrast_occupancy"], 0)

    def test_comb_with_transient_on_persistent_tone(self):
        a = self.arrays()
        for center in (self.k-8, self.k, self.k+8):
            a["power_db_x10"][:, center-1:center+2] = -800
        a["power_db_x10"][self.inside, self.k] = -650
        f = self.features(a)
        self.assertEqual(f["shared_persistent_band_count"], 3)
        self.assertEqual(f["persistent_band_spacing_median_hz"], 8*self.spacing)
        self.assertEqual(f["persistent_band_spacing_mad_hz"], 0)
        self.assertEqual(f["pre_multiband_occupancy"], 1)
        self.assertEqual(f["event_near_contrast_peak_db"], 15)

    def test_one_sided_background_not_shared(self):
        a = self.arrays()
        a["power_db_x10"][self.pre | self.inside, self.k] = -800
        f = self.features(a)
        self.assertEqual(f["pre_near_occupancy"], 1)
        self.assertEqual(f["post_near_occupancy"], 0)
        self.assertEqual(f["shared_persistent_band_count"], 0)
        self.assertEqual(f["event_near_contrast_peak_db"], 0)

    def test_decay_descriptors(self):
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = np.arange(-700, -820, -10)
        f = self.features(a)
        self.assertEqual(f["event_near_contrast_first_quarter_db"], 29)
        self.assertEqual(f["event_near_contrast_last_quarter_db"], 20)
        self.assertGreater(f["event_near_contrast_iqr_db"], 0)

    def test_noise_reference_invariance(self):
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = -800
        expected = self.features(a)
        a["noise_dbfs"] += 10
        a["power_db_x10"] += 100
        self.assertEqual(expected, self.features(a))

    def test_translation_invariance(self):
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = -800
        expected = self.features(a)
        a["doppler_axis_hz"] += 10*self.spacing
        self.row["doppler_peak_hz"] = str(10*self.spacing)
        self.assertEqual(expected, self.features(a))

    def test_guard_does_not_contaminate_context(self):
        a = self.arrays()
        a["power_db_x10"][(self.indices >= -self.guard) & (self.indices < 0), self.k] = -700
        a["power_db_x10"][(self.indices >= self.n) & (self.indices < self.n+self.guard), self.k] = -700
        f = self.features(a)
        self.assertEqual(f["pre_near_occupancy"], 0)
        self.assertEqual(f["post_near_occupancy"], 0)

    def test_invalid_event_frame_withholds_all_measurements(self):
        a = self.arrays()
        a["valid"][self.offset] = False
        f = self.features(a)
        self.assertEqual(f["feature_status"], "incomplete_event")
        self.assertFalse(set(mf.MEASUREMENTS) & f.keys())

    def test_context_coverage_counts_broad_and_other_segment(self):
        a = self.arrays()
        a["segment"][:20] = 1
        a["broadband"][20:40] = True
        f = self.features(a)
        self.assertEqual(f["pre_clean_frames"], self.side-40)
        self.assertEqual(f["feature_status"], "insufficient_context")
        self.assertFalse(set(mf.MEASUREMENTS) & f.keys())

    def test_small_context_gap_is_not_interpolated(self):
        a = self.arrays()
        a["power_db_x10"][:self.side, self.k] = -800
        a["valid"][:2] = False
        f = self.features(a)
        self.assertEqual(f["feature_status"], "ok")
        self.assertEqual(f["pre_clean_frames"], self.side-2)
        self.assertEqual(f["pre_near_occupancy"], 1)

    def test_cross_chunk_replay_and_provenance(self):
        a = self.arrays()
        a["power_db_x10"][self.inside, self.k] = -800
        split = self.offset + 5
        self.save(a, selection=slice(None, split))
        self.save(a, "S000002.npz", slice(split, None))
        raw_before = {p: p.read_bytes() for p in self.session.rglob("*") if p.is_file()}
        man = mf.run(self.session, self.output)
        raw = (self.output/"morphology_features.csv").read_bytes()
        row, = csv.DictReader(raw.decode().splitlines())
        self.assertEqual(row["feature_status"], "ok")
        self.assertEqual(float(row["event_near_contrast_peak_db"]), 20)
        self.assertEqual(man["output_sha256"]["morphology_features.csv"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(len(man["archive_inputs"]), 2)
        self.assertEqual(man["schema_version"], 3)
        self.assertEqual(man["feature_version"], "0.3.0")
        self.assertFalse(man["include_review_long"])
        self.assertEqual(man["allowed_live_qualities"], ["candidate"])
        self.assertEqual(row["ridge_status"], "ok")
        self.assertEqual(int(row["ridge_linked_frames"]), self.n)
        self.assertEqual(float(row["ridge_slope_hz_s"]), 0.)
        self.assertEqual(man["ridge_status_counts"], {"ok": 1})
        self.assertEqual(man["ridge_parameters"], mf.morphology_ridge.PARAMETERS)
        self.assertEqual(man["code_sha256"]["morphology_ridge.py"],
                         hashlib.sha256(Path(mf.morphology_ridge.__file__).read_bytes()).hexdigest())
        self.assertEqual(raw_before, {p: p.read_bytes() for p in raw_before})
        self.assertEqual(json.loads((self.output/"manifest.json").read_text()), man)
        self.assertTrue(all("suggestion" not in col for col in row))
        with self.assertRaises(ValueError):
            mf.run(self.session, self.output)

    def test_sweep_across_archive_boundary(self):
        a = self.arrays()
        for frame, b in zip(np.flatnonzero(self.inside), self.k+np.arange(-6, 6)):
            a["power_db_x10"][frame, b] = -800
        split = self.offset + 5
        self.save(a, selection=slice(None, split))
        self.save(a, "S000002.npz", slice(split, None))
        man = mf.run(self.session, self.output)
        row, = csv.DictReader((self.output/"morphology_features.csv").read_text().splitlines())
        self.assertEqual(row["ridge_status"], "ok")
        self.assertEqual(int(row["ridge_linked_frames"]), self.n)
        self.assertAlmostEqual(float(row["ridge_slope_hz_s"]), self.spacing/self.hop)
        self.assertEqual(man["ridge_status_counts"], {"ok": 1})

    def test_overlap_withholds_features(self):
        a = self.arrays()
        self.save(a)
        self.save(a, "S000002.npz")
        man = mf.run(self.session, self.output)
        self.assertEqual(man["feature_status_counts"], {"overlapping_archive_frames": 1})

    def test_shifted_grid_withholds_features(self):
        a = self.arrays()
        a["utc_unix"] += .005
        f = self.features(a)
        self.assertEqual(f["feature_status"], "unaligned_time_grid")

    def test_different_axis_withholds_features(self):
        a = self.arrays()
        b = self.arrays()
        b["doppler_axis_hz"] += self.spacing
        split = self.offset + 5
        self.save(a, selection=slice(None, split))
        self.save(b, "S000002.npz", slice(split, None))
        man = mf.run(self.session, self.output)
        self.assertEqual(man["feature_status_counts"], {"incompatible_frequency_axis": 1})

    def test_missing_archive_is_not_quiet_context(self):
        man = mf.run(self.session, self.output)
        self.assertEqual(man["feature_status_counts"], {"no_archive": 1})
        row, = csv.DictReader((self.output/"morphology_features.csv").read_text().splitlines())
        self.assertEqual(row["pre_coverage"], "0.0")
        self.assertEqual(row["pre_near_occupancy"], "")
        self.assertEqual(row["ridge_status"], "")
        self.assertEqual(man["ridge_status_counts"], {"not_evaluated": 1})

    def test_corrupt_header_aborts(self):
        (self.session/"spectra/S000001.npz").write_bytes(b"not an archive")
        with self.assertRaises(mf.zipfile.BadZipFile):
            mf.run(self.session, self.output)
        self.assertFalse(self.output.exists())

    def test_selected_ids_and_simulation(self):
        self.write_events([self.row, self.event("E000002")])
        self.meta["simulation"] = True
        self.write_meta()
        with self.assertRaises(ValueError):
            mf.run(self.session, self.output)
        with self.assertRaises(ValueError):
            mf.run(self.session, self.output, True, ["E999999"])
        man = mf.run(self.session, self.output, True, ["E000002"])
        self.assertEqual(man["candidate_count"], 1)
        self.assertTrue(man["simulation"])
        self.assertEqual(man["selected_event_ids"], ["E000002"])

    def test_detect_changed_source(self):
        self.save(self.arrays())
        original = mf.window_features
        def changed(*args):
            result = original(*args)
            with (self.session/"events.csv").open("a") as stream:
                stream.write("\n")
            return result
        with patch.object(mf, "window_features", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "source changed"):
                mf.run(self.session, self.output)
        self.assertFalse(self.output.exists())

    def test_output_inside_source_refused(self):
        with self.assertRaises(ValueError):
            mf.run(self.session, self.session/"derived")


if __name__ == "__main__":
    unittest.main()
