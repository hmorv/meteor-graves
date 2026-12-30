"""Tests for optional archive timing; no hardware or real-time waits."""
import ctypes as C
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np

import detector
from archive_timing import ArchiveProfiler
from tests import test_detector


class ArchiveTimingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = detector.DEFAULTS.copy()
        self.config["min_free_gib"] = 0

    def records(self, rec):
        return [json.loads(line) for line in (rec.path/"archive_timing.jsonl").read_text().splitlines()]

    def test_profile_preserves_scientific_arrays_and_csv(self):
        reference = test_detector.DetectorRegressionTests()
        recs = []
        for enabled in (False, True):
            rec = detector.Recorder(self.config, 192000, self.root, True, profile_writes=enabled)
            for block in reference.portable_reference_blocks(192000, 30, self.config["center_hz"]):
                rec.feed(*block)
            rec.close()
            recs.append(rec)
        old, profiled = recs
        self.assertFalse((old.path/"archive_timing.jsonl").exists())
        self.assertNotIn("archive_timing", old.meta)
        self.assertEqual(profiled.meta["archive_timing"]["schema_version"], 1)
        self.assertEqual((old.path/"events.csv").read_bytes(), (profiled.path/"events.csv").read_bytes())
        paths = sorted(p.relative_to(old.path) for p in old.path.rglob("*.npz"))
        self.assertEqual(paths, sorted(p.relative_to(profiled.path) for p in profiled.path.rglob("*.npz")))
        self.assertGreater(len(paths), 1)
        for path in paths:
            with np.load(old.path/path, allow_pickle=False) as a, np.load(profiled.path/path, allow_pickle=False) as b:
                self.assertEqual(a.files, b.files)
                for key in a.files:
                    self.assertEqual(a[key].dtype, b[key].dtype)
                    np.testing.assert_array_equal(a[key], b[key])
        records = self.records(profiled)
        self.assertEqual(len(records), len(paths))
        self.assertEqual({r["target"] for r in records}, {p.as_posix() for p in paths})
        for i, record in enumerate(records, 1):
            self.assertEqual(record["attempt"], i)
            self.assertEqual(record["status"], "ok")
            self.assertIsNone(record["queue_before"])
            stages = record["stages"]
            expected = {"array_materialization", "open_temp", "npz_encode_and_write",
                        "file_flush", "file_fsync", "atomic_replace", "health_jsonl", "stdout"}
            self.assertTrue(expected <= stages.keys())
            self.assertEqual("event_csv" in stages, record["kind"] == "event")
            self.assertEqual("disk_usage_before" in stages, record["kind"] == "spectra")
            self.assertGreater(record["encoder_file_calls"]["write"]["calls"], 0)
            self.assertLessEqual(sum(x["elapsed_ns"] for x in record["encoder_file_calls"].values()),
                                 stages["npz_encode_and_write"]["elapsed_ns"])
            for item in stages.values():
                self.assertLessEqual(record["started_monotonic_ns"], item["start_monotonic_ns"])
                self.assertLessEqual(item["end_monotonic_ns"], record["finished_monotonic_ns"])
                self.assertGreaterEqual(item["elapsed_ns"], 0)

    def test_fsync_failure_is_profiled_without_final_file(self):
        p = self.root/"S000001.npz"
        profiler = ArchiveProfiler(self.root/"timing.jsonl")
        failure = OSError("injected fsync")
        with patch.object(detector.os, "fsync", side_effect=failure):
            with self.assertRaises(OSError) as exc:
                with profiler.operation("spectra", p.name) as timing:
                    detector.atomic_npz(p, _timing=timing, test=np.array([1]))
        self.assertIs(exc.exception, failure)
        profiler.close()
        self.assertFalse(p.exists())
        record = json.loads((self.root/"timing.jsonl").read_text())
        self.assertEqual(record["status"], "error")
        self.assertEqual(record["failed_stage"], "file_fsync")
        self.assertNotIn("atomic_replace", record["stages"])

    def test_rename_failure_is_profiled(self):
        profiler = ArchiveProfiler(self.root/"timing.jsonl")
        p = self.root/"E000001.npz"
        with patch.object(detector.os, "replace", side_effect=OSError("rename failed")):
            with self.assertRaises(OSError):
                with profiler.operation("event", p.name) as timing:
                    detector.atomic_npz(p, _timing=timing, test=np.array([1]))
        profiler.close()
        self.assertFalse(p.exists())
        record = json.loads((self.root/"timing.jsonl").read_text())
        self.assertEqual(record["failed_stage"], "atomic_replace")

    def test_sidecar_error_does_not_replace_primary(self):
        profiler = ArchiveProfiler(self.root/"timing.jsonl")
        profiler.close()
        failure = OSError("primary write")
        with self.assertRaises(OSError) as exc:
            with profiler.operation("spectra", "S.npz"):
                raise failure
        self.assertIs(exc.exception, failure)
        self.assertTrue(any("Archive timing output failed" in x for x in failure.__notes__))

    def test_sidecar_error_alone_fails_run(self):
        profiler = ArchiveProfiler(self.root/"timing.jsonl")
        profiler.close()
        with self.assertRaises(ValueError):
            with profiler.operation("spectra", "S.npz"):
                pass

    def test_callback_failure_is_locatable_inside_profiled_stage(self):
        receiver = object.__new__(detector.Airspy)
        receiver.q = detector.BoundedSampleQueue(1)
        receiver.error = None
        receiver.profile_writes = True
        native = (C.c_float * 4096)()
        transfer = detector.Transfer(None, None, native, 2048, 0)
        rec = detector.Recorder(self.config, 192000, self.root, True,
                                profile_writes=True, queue_snapshot=receiver.q.snapshot)
        rec.process(1700000000., np.full(rec.freq.shape, -100., dtype=np.float32))
        original = detector.os.fsync

        def inject_during_fsync(fd):
            self.assertEqual(receiver.callback(C.pointer(transfer)), 0)
            self.assertEqual(receiver.callback(C.pointer(transfer)), 1)
            original(fd)

        with patch.object(detector.os, "fsync", side_effect=inject_during_fsync):
            rec.flush()
        rec.record_acquisition_failure(receiver.error)
        rec.close("error")
        record, = self.records(rec)
        failure_ns = receiver.error.callback_failure_monotonic_ns
        interval = record["stages"]["file_fsync"]
        self.assertLessEqual(interval["start_monotonic_ns"], failure_ns)
        self.assertLessEqual(failure_ns, interval["end_monotonic_ns"])
        self.assertEqual(record["queue_before"]["depth"], 0)
        self.assertEqual(record["queue_after"]["depth"], 1)

    def test_queue_snapshot_and_callback_failure_clock(self):
        receiver = object.__new__(detector.Airspy)
        receiver.q = detector.BoundedSampleQueue(1)
        receiver.error = None
        receiver.profile_writes = True
        native = (C.c_float * 4096)()
        transfer = detector.Transfer(None, None, native, 2048, 0)
        self.assertEqual(receiver.callback(C.pointer(transfer)), 0)
        before = time.monotonic_ns()
        self.assertEqual(receiver.callback(C.pointer(transfer)), 1)
        after = time.monotonic_ns()
        error = receiver.error
        self.assertLessEqual(before, error.callback_failure_monotonic_ns)
        self.assertLessEqual(error.callback_failure_monotonic_ns, after)
        rec = detector.Recorder(self.config, 192000, self.root, True,
                                profile_writes=True, queue_snapshot=receiver.q.snapshot)
        rec.process(1700000000., np.full(rec.freq.shape, -100., dtype=np.float32))
        rec.flush()
        rec.record_acquisition_failure(error)
        rec.close("error")
        r, = self.records(rec)
        self.assertEqual(r["queue_before"]["depth"], 1)
        self.assertEqual(r["queue_after"]["pending_samples"], 2048)
        health = [json.loads(line) for line in (rec.path/"health.jsonl").read_text().splitlines()]
        loss = next(x for x in health if x["type"] == "acquisition_loss")
        self.assertEqual(loss["callback_failure_monotonic_ns"], error.callback_failure_monotonic_ns)
        self.assertGreaterEqual(loss["loss_recorded_monotonic_ns"], after)


if __name__ == "__main__":
    unittest.main()
