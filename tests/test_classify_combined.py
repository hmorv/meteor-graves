import csv
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import classify
import classify_context
from classify_combined import run, decide, FIELDS


class RuleTests(unittest.TestCase):
    def decision(self, morph, context="unknown", reason="no_specific_context_pattern",
                 quality="candidate", status="ok"):
        return decide(dict(suggestion=morph, quality=quality, archive_status=status),
                      dict(context_suggestion=context, reason=reason))

    def test_clean_context_keeps_meteor_hint(self):
        self.assertEqual(self.decision("meteor_like"),
                         ("meteor_like", "localized_transient_no_specific_context_pattern"))

    def test_unknown_not_promoted_by_no_pattern(self):
        self.assertEqual(self.decision("unknown")[0], "unknown")

    def test_context_conflicts(self):
        for morph in ("meteor_like", "broadband_like"):
            self.assertEqual(self.decision(morph, "persistent_narrowband_like",
                                          "shared_stationary_bin"),
                             ("unknown", "conflicting_morphology_context"))
        for morph in ("meteor_like", "carrier_like", "broadband_like"):
            self.assertEqual(self.decision(morph, "drifting_track_like",
                                          "coherent_drift_before_and_after")[0], "unknown")
        self.assertEqual(self.decision("meteor_like", reason="conflicting_context_evidence")[0],
                         "unknown")

    def test_persistence_both_or_context_only(self):
        for morph, expected in (("carrier_like", "local_and_continuous_persistence"),
                                ("unknown", "continuous_persistence_only")):
            self.assertEqual(self.decision(morph, "persistent_narrowband_like",
                                          "shared_stationary_bin"), ("carrier_like", expected))

    def test_local_carrier_and_broadband(self):
        self.assertEqual(self.decision("carrier_like"), ("carrier_like", "local_persistence_only"))
        self.assertEqual(self.decision("broadband_like")[0], "broadband_like")

    def test_drift_not_aircraft_label(self):
        self.assertEqual(self.decision("unknown", "drifting_track_like",
                                      "coherent_drift_before_and_after"),
                         ("drifting_track_like", "continuous_drift_only"))

    def test_unavailable_or_flagged_or_missing_context(self):
        self.assertEqual(self.decision("meteor_like", status="unavailable")[1],
                         "event_archive_unavailable")
        self.assertEqual(self.decision("meteor_like", quality="interrupted")[1],
                         "flagged_live_event")
        for reason in ("insufficient_context", "overlap_or_incompatible_axis",
                       "incomplete_archive_inventory"):
            self.assertEqual(self.decision("meteor_like", reason=reason),
                             ("unknown", "context_unusable"))


class CombinedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.session = self.root/"session"
        self.m = self.root/"morph"
        self.c = self.root/"context"
        self.o = self.root/"combined"
        (self.session/"events").mkdir(parents=True)
        (self.session/"spectra").mkdir()
        start = 1800000000.
        end = start+.2
        t = start+(np.arange(-500, 510+500)+.5)*.02
        # The event is between index 500 and 510; full post context follows.
        f = np.arange(-250, 260, 10, dtype=float)
        p = np.full((len(t), len(f)), -1000, dtype=np.int16)
        p[(t >= start)&(t < end), 25] = -800
        a = dict(utc_unix=t, doppler_axis_hz=f, power_db_x10=p,
                 noise_dbfs=np.full(len(t), -100.), valid=np.ones(len(t), bool),
                 broadband=np.zeros(len(t), bool), segment=np.zeros(len(t), int))
        np.savez_compressed(self.session/"spectra/S000001.npz", **a)
        np.savez_compressed(self.session/"events/E000001.npz",
                            **{k: v if k=="doppler_axis_hz" else v[475:535] for k,v in a.items()})
        def utc(value):
            return dt.datetime.fromtimestamp(value, dt.timezone.utc).isoformat()
        self.event = dict(id="E000001", utc_start=utc(start), utc_end=utc(end),
                          duration_s=str(end-start), quality="candidate", segment="0",
                          spectrogram="events/E000001.npz", doppler_peak_hz="0")
        self.meta = dict(version="1.1.1", hop_s=.02, bin_hz=10., simulation=False)
        self.prepare([self.event])

    def prepare(self, events):
        (self.session/"session.json").write_text(json.dumps(self.meta), encoding="utf-8")
        with (self.session/"events.csv").open("w", newline="") as s:
            writer = csv.DictWriter(s, list(self.event))
            writer.writeheader()
            writer.writerows(events)
        classify.run(self.session, self.m, allow_simulation=self.meta["simulation"])
        classify_context.run(self.session, self.c, allow_simulation=self.meta["simulation"])

    def update_manifest(self, path, **changes):
        p = path/"manifest.json"
        value = json.loads(p.read_bytes())
        value.update(changes)
        p.write_text(json.dumps(value), encoding="utf-8")

    def rewrite_rows(self, path, name, change):
        p = path/name
        reader = csv.DictReader(io.StringIO(p.read_text()))
        rows = list(reader)
        change(rows)
        buffer = io.StringIO(newline="")
        w = csv.DictWriter(buffer, reader.fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        p.write_bytes(buffer.getvalue().encode())
        self.update_manifest(path, output_sha256={name: classify.sha(p.read_bytes())})

    def execute(self, **kw):
        manifest = run(self.session, self.m, self.c, self.o, **kw)
        with (self.o/"combined.csv").open(newline="") as s:
            reader = csv.DictReader(s)
            self.assertEqual(reader.fieldnames, FIELDS)
            return list(reader), manifest

    def reject(self):
        with self.assertRaises(ValueError):
            self.execute()
        self.assertFalse(self.o.exists())

    def test_end_to_end_and_preservation(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        rows, manifest = self.execute()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["combined_suggestion"], "meteor_like")
        self.assertEqual(rows[0]["review_required"], "yes")
        self.assertEqual(rows[0]["context_suggestion"], "unknown")
        self.assertEqual(rows[0]["nearby_candidate_ids"], "")
        self.assertEqual(manifest["suggestion_counts"]["meteor_like"], 1)
        self.assertEqual(manifest["upstream"]["morphology"]["file_sha256"]["manifest.json"],
                         classify.sha(before[self.m/"manifest.json"]))
        self.assertEqual(manifest["output_sha256"]["combined.csv"],
                         classify.sha((self.o/"combined.csv").read_bytes()))
        self.assertEqual(json.loads((self.o/"manifest.json").read_bytes()), manifest)
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        with self.assertRaises(ValueError):
            self.execute()

    def test_tampered_csv(self):
        p = self.c/"context.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        self.reject()

    def test_source_mismatch(self):
        p = self.session/"events.csv"
        p.write_bytes(p.read_bytes()+b"\n")
        self.reject()

    def test_missing_manifest(self):
        (self.c/"manifest.json").unlink()
        with self.assertRaises(OSError):
            self.execute()
        self.assertFalse(self.o.exists())

    def test_version_and_same_code_required(self):
        self.update_manifest(self.m, classifier_sha256="a"*64)
        self.reject()

    def test_different_parameters_rejected(self):
        self.update_manifest(self.c, parameters={})
        self.reject()

    def test_duplicate_identity_rejected_even_with_matching_hash(self):
        self.rewrite_rows(self.c, "context.csv", lambda rows: rows.append(rows[0]))
        self.reject()

    def test_mismatched_identity_even_with_matching_hash(self):
        self.rewrite_rows(self.c, "context.csv", lambda rows: rows[0].update(quality="other"))
        self.reject()

    def test_missing_candidate_rejected(self):
        self.rewrite_rows(self.m, "suggestions.csv", lambda rows: rows.clear())
        self.reject()

    def test_false_coverage_rejected(self):
        self.rewrite_rows(self.c, "context.csv", lambda rows: rows[0].update(pre_coverage="0.2"))
        self.reject()

    def test_unrecognized_label_rejected(self):
        self.rewrite_rows(self.m, "suggestions.csv", lambda rows: rows[0].update(suggestion="confirmed"))
        self.reject()

    def test_neighbor_self_reference_rejected(self):
        self.rewrite_rows(self.c, "context.csv",
                          lambda rows: rows[0].update(nearby_candidate_ids="E000001"))
        self.reject()

    def test_output_isolation(self):
        for path in (self.session/"out", self.m/"out", self.c/"out", self.m):
            with self.assertRaises(ValueError):
                run(self.session, self.m, self.c, path)

    def test_simulation_opt_in(self):
        self.meta["simulation"] = True
        self.m, self.c = self.root/"m2", self.root/"c2"
        self.prepare([self.event])
        self.reject()
        _, manifest = self.execute(allow_simulation=True)
        self.assertTrue(manifest["simulation"])

    def test_empty_session(self):
        self.m, self.c = self.root/"m2", self.root/"c2"
        self.prepare([])
        rows, manifest = self.execute()
        self.assertEqual(rows, [])
        self.assertEqual(manifest["candidate_count"], 0)

    def test_missing_event_archive_stays_unknown(self):
        (self.session/"events/E000001.npz").unlink()
        self.m, self.c = self.root/"m2", self.root/"c2"
        self.prepare([self.event])
        rows, _ = self.execute()
        self.assertEqual(rows[0]["combined_suggestion"], "unknown")
        self.assertEqual(rows[0]["combined_reason"], "event_archive_unavailable")


if __name__ == "__main__":
    unittest.main()
