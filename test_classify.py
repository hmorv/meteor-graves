import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from classify import analyze, run, FIELDS


def fixture(kind="transient"):
    hop, spacing = .02, 10.
    t = 1_800_000_000 + np.arange(60) * hop
    f = np.arange(-100, 110, spacing, dtype=float)
    p = np.full((len(t), len(f)), -1000, dtype=np.int16)
    p[25:35, 10] = -800
    if kind == "carrier":
        p[:, 10] = -800
    if kind == "broad":
        p[25:35, :] = -800
    if kind == "short":
        p[27:35, 10] = -1000
    def utc(stamp):
        return dt.datetime.fromtimestamp(stamp, dt.timezone.utc).isoformat()
    end = 27 if kind == "short" else 35
    row = dict(id="E000001", utc_start=utc(t[25]-hop/2),
               utc_end=utc(t[end-1]+hop/2), duration_s=str((end-25)*hop),
               quality="candidate", segment="0", spectrogram="events/E000001.npz",
               doppler_peak_hz="0")
    arrays = dict(utc_unix=t, doppler_axis_hz=f, power_db_x10=p,
                  noise_dbfs=np.full(len(t), -100.), valid=np.ones(len(t), dtype=bool),
                  broadband=np.zeros(len(t), dtype=bool),
                  segment=np.zeros(len(t), dtype=int))
    return row, arrays, hop, spacing


class MorphologyTests(unittest.TestCase):
    def suggest(self, kind):
        row, arrays, hop, spacing = fixture(kind)
        return analyze(row, arrays, hop, spacing)

    def test_short_localized_transient(self):
        features, label, reason = self.suggest("transient")
        self.assertEqual(label, "meteor_like")
        self.assertEqual(features["event_frames"], 10)
        self.assertEqual(features["median_strong_occupied_hz"], 10)
        self.assertEqual(features["pre_occupancy"], 0)

    def test_persistent_stationary_signal(self):
        self.assertEqual(self.suggest("carrier")[1], "carrier_like")

    def test_broadband_signal(self):
        self.assertEqual(self.suggest("broad")[1], "broadband_like")

    def test_two_frames_remain_unknown(self):
        self.assertEqual(self.suggest("short")[1], "unknown")

    def test_flagged_event_remains_unknown(self):
        row, arrays, hop, spacing = fixture()
        row["quality"] = "interrupted"
        self.assertEqual(analyze(row, arrays, hop, spacing)[1], "unknown")

    def test_missing_context(self):
        row, arrays, hop, spacing = fixture()
        arrays["valid"][:25] = False
        self.assertEqual(analyze(row, arrays, hop, spacing)[2], "insufficient_clean_context")

    def test_missing_post_context(self):
        row, arrays, hop, spacing = fixture()
        arrays["valid"][35:] = False
        self.assertEqual(analyze(row, arrays, hop, spacing)[1], "unknown")

    def test_frequency_edge_not_meteor_like(self):
        row, arrays, hop, spacing = fixture()
        arrays["power_db_x10"][25:35, 10] = -1000
        arrays["power_db_x10"][25:35, 0] = -800
        row["doppler_peak_hz"] = "-100"
        self.assertEqual(analyze(row, arrays, hop, spacing)[1], "unknown")

    def test_invalid_axis_gap_and_segment(self):
        for key in ("utc_unix", "doppler_axis_hz", "segment"):
            with self.subTest(key=key):
                row, arrays, hop, spacing = fixture()
                arrays[key][10] += 1
                with self.assertRaises(ValueError):
                    analyze(row, arrays, hop, spacing)

    def test_event_invalid_frames(self):
        row, arrays, hop, spacing = fixture()
        arrays["valid"][26] = False
        with self.assertRaises(ValueError):
            analyze(row, arrays, hop, spacing)

    def test_inconsistent_interval(self):
        row, arrays, hop, spacing = fixture()
        row["duration_s"] = "1"
        with self.assertRaises(ValueError):
            analyze(row, arrays, hop, spacing)

    def test_malformed_power_matrix(self):
        row, arrays, hop, spacing = fixture()
        arrays["power_db_x10"] = arrays["power_db_x10"][:, :-1]
        with self.assertRaises(ValueError):
            analyze(row, arrays, hop, spacing)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.session = self.root / "session"
        (self.session / "events").mkdir(parents=True)
        self.row, arrays, hop, spacing = fixture()
        np.savez_compressed(self.session / self.row["spectrogram"], **arrays)
        self.meta = {"version": "1.1.1", "hop_s": hop, "bin_hz": spacing,
                     "simulation": False}
        self.write_meta()
        self.write_events([self.row])
        self.output = self.root / "analysis"

    def write_meta(self):
        (self.session / "session.json").write_text(json.dumps(self.meta))

    def write_events(self, rows):
        with (self.session / "events.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(self.row))
            writer.writeheader()
            writer.writerows(rows)

    def test_provenance_and_input_preservation(self):
        (self.session / "manual_review.csv").write_text("unchanged")
        before = {p: p.read_bytes() for p in self.session.rglob("*") if p.is_file()}
        manifest = run(self.session, self.output)
        self.assertEqual(manifest["suggestion_counts"]["meteor_like"], 1)
        self.assertEqual(manifest["candidate_count"], 1)
        with (self.output / "suggestions.csv").open(newline="") as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(reader.fieldnames, FIELDS)
            row = next(reader)
        self.assertEqual(row["archive_sha256"],
                         hashlib.sha256(before[self.session / self.row["spectrogram"]]).hexdigest())
        self.assertEqual(manifest["output_sha256"]["suggestions.csv"],
                         hashlib.sha256((self.output / "suggestions.csv").read_bytes()).hexdigest())
        self.assertEqual(before, {p: p.read_bytes() for p in self.session.rglob("*") if p.is_file()})
        self.assertEqual(json.loads((self.output / "manifest.json").read_text()), manifest)

    def test_no_overwrite_or_input_output(self):
        run(self.session, self.output)
        with self.assertRaises(ValueError):
            run(self.session, self.output)
        with self.assertRaises(ValueError):
            run(self.session, self.session / "analysis")

    def test_bad_archive_does_not_hide_candidate(self):
        (self.session / self.row["spectrogram"]).write_bytes(b"broken")
        manifest = run(self.session, self.output)
        self.assertEqual(manifest["unavailable_count"], 1)
        self.assertEqual(manifest["suggestion_counts"]["unknown"], 1)

    def test_missing_archive_does_not_hide_candidate(self):
        (self.session / self.row["spectrogram"]).unlink()
        self.assertEqual(run(self.session, self.output)["unavailable_count"], 1)

    def test_traversal_is_not_read(self):
        self.row["spectrogram"] = "../outside.npz"
        self.write_events([self.row])
        self.assertEqual(run(self.session, self.output)["unavailable_count"], 1)

    def test_duplicate_identity_rejected(self):
        self.write_events([self.row, self.row])
        with self.assertRaises(ValueError):
            run(self.session, self.output)
        self.assertFalse(self.output.exists())

    def test_simulation_requires_opt_in(self):
        self.meta["simulation"] = True
        self.write_meta()
        with self.assertRaises(ValueError):
            run(self.session, self.output)
        self.assertTrue(run(self.session, self.output, allow_simulation=True)["simulation"])

    def test_empty_session(self):
        self.write_events([])
        self.assertEqual(run(self.session, self.output)["candidate_count"], 0)

    def test_unsupported_version(self):
        self.meta["version"] = "99"
        self.write_meta()
        with self.assertRaises(ValueError):
            run(self.session, self.output)


if __name__ == "__main__":
    unittest.main()
