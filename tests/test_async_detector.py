"""Experimental detector-level asynchronous integration tests."""
import csv
import ctypes as C
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

import async_archive
import detector
from tests import test_detector
from archive_writer import WriterFull, WriterFailed


class AsyncDetectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cfg = detector.DEFAULTS.copy()
        self.cfg["min_free_gib"] = 0

    def rec(self, enabled=True, **kw):
        r = detector.Recorder(self.cfg.copy(), 192000, self.root, True, async_writes=enabled, **kw)
        def emergency():
            # A failed assertion must not leak a non-daemon test worker.
            if r.async_archive is not None:
                try:
                    r.async_archive.writer.close(timeout=10)
                except (WriterFailed, TimeoutError):
                    pass
            for stream in (r.ef, r.hf):
                if not stream.closed:
                    stream.close()
        self.addCleanup(emergency)
        return r

    def health(self, r):
        return [json.loads(x) for x in (r.path/"health.jsonl").read_text().splitlines()]

    def rows(self, r):
        with (r.path/"events.csv").open(newline="") as stream:
            return list(csv.DictReader(stream))

    def stop(self, r):
        result = self.health(r)[-1]
        self.assertEqual(result["type"], "stop")
        return result

    def compare_sessions(self, seconds, gap_at=None):
        sessions = []
        for enabled in (False, True):
            r = self.rec(enabled)
            reference = test_detector.DetectorRegressionTests()
            for i, (samples, stamp, dropped) in enumerate(reference.portable_reference_blocks(
                    192000, seconds, self.cfg["center_hz"])):
                if gap_at is not None and i >= gap_at:
                    stamp += 2048/192000
                    if i == gap_at:
                        dropped = 2048
                r.feed(samples, stamp, dropped)
            r.close()
            sessions.append(r)
        old, new = sessions
        self.assertEqual(new.meta["version"], "1.2.0-dev")
        self.assertEqual(old.meta["version"], "1.1.1")
        self.assertEqual((old.path/"events.csv").read_bytes(), (new.path/"events.csv").read_bytes())
        paths = sorted(p.relative_to(old.path) for p in old.path.rglob("*.npz"))
        self.assertEqual(paths, sorted(p.relative_to(new.path) for p in new.path.rglob("*.npz")))
        for path in paths:
            with np.load(old.path/path, allow_pickle=False) as a, np.load(new.path/path, allow_pickle=False) as b:
                self.assertEqual(a.files, b.files)
                for key in a.files:
                    self.assertEqual(a[key].dtype, b[key].dtype)
                    np.testing.assert_array_equal(a[key], b[key])
        # Science-relevant archive health must match in order; wall/latency
        # fields deliberately differ between scheduling strategies.
        keys = ("file", "first_utc", "last_utc", "frames", "valid_frames",
                "broadband_frames", "valid_seconds", "gaps", "lost_samples", "events")
        def index(r):
            return [{k:x[k] for k in keys} for x in self.health(r) if x["type"]=="archive"]
        self.assertEqual(index(old), index(new))
        stop = self.stop(new)
        self.assertEqual(stop["reason"], "completed")
        self.assertEqual(stop["events"], len(self.rows(new)))
        summary = stop["async_archive"]
        self.assertEqual(summary["indexed"], len(paths))
        self.assertEqual(summary["writer"]["completed"], len(paths))
        self.assertEqual(summary["writer"]["pending_bytes"], 0)
        self.assertEqual(summary["pending_metadata"], [])
        return new

    def test_scientific_reference_replay(self):
        new = self.compare_sessions(30)
        self.assertEqual(len(self.rows(new)), 3)

    def test_gap_and_interrupted_event_replay(self):
        self.compare_sessions(25, gap_at=400)
        r = self.compare_sessions(12.2)
        self.assertTrue(any(x["quality"]=="interrupted" for x in self.rows(r)))

    def seed_event(self, r):
        t = 1700000000.
        noise = np.full(r.freq.shape, -100., dtype=np.float32)
        r.base = noise.copy()
        hit=noise.copy(); hit[len(hit)//2]+=30
        r.process(t,hit)
        r.process(t+r.step,hit)
        r.process(t+r.step+r.c["release_s"]+r.step,noise)
        return noise

    def test_slow_event_does_not_block_and_rejection_is_explicit(self):
        started, release = threading.Event(), threading.Event()
        real=async_archive.publish_npz
        def blocked(root,job,minimum):
            started.set()
            if not release.wait(5):
                raise RuntimeError("test barrier timed out")
            real(root,job,minimum)
        r=self.rec(writer_max_jobs=1)
        self.addCleanup(release.set)
        with patch.object(async_archive, "publish_npz", side_effect=blocked):
            try:
                self.seed_event(r)
                self.assertTrue(started.wait(5))
                self.assertEqual(self.rows(r), [])
                self.assertFalse((r.path/"events/E000001.npz").exists())
                self.assertFalse(any(x["type"]=="event_archive" for x in self.health(r)))
                with self.assertRaises(WriterFull):
                    r.flush()
            finally:
                release.set()
            with self.assertRaises(detector.CleanupError):
                r.close()
        self.assertEqual(len(self.rows(r)), 1)
        self.assertTrue((r.path/"events/E000001.npz").exists())
        self.assertFalse((r.path/"spectra/S000001.npz").exists())
        stop=self.stop(r)
        self.assertEqual(stop["reason"], "error")
        self.assertEqual(stop["events"], 1)
        self.assertEqual(stop["async_archive"]["rejected"]["target"], "spectra/S000001.npz")
        self.assertGreater(stop["async_archive"]["buffered_spectral_frames"], 0)

    def test_acquisition_queue_can_drain_while_writer_is_blocked(self):
        started,release=threading.Event(),threading.Event()
        real=async_archive.publish_npz
        def publisher(root,job,minimum):
            started.set()
            if not release.wait(5):
                raise RuntimeError("barrier timeout")
            real(root,job,minimum)
        r=self.rec()
        self.addCleanup(release.set)
        receiver=object.__new__(detector.Airspy)
        receiver.q=detector.BoundedSampleQueue(512)
        receiver.error=None
        native=(C.c_float*4096)()
        transfer=detector.Transfer(None,None,native,2048,0)
        with patch.object(async_archive,"publish_npz",side_effect=publisher):
            try:
                self.seed_event(r)
                self.assertTrue(started.wait(5))
                for i in range(513):
                    self.assertEqual(receiver.callback(C.pointer(transfer)),0)
                    samples,_,dropped,_=receiver.q.get(timeout=0)
                    # Stable synthetic sample clock; callback pacing is manual.
                    r.feed(samples,1700000001.+(i+1)*2048/192000,dropped)
                self.assertEqual(receiver.q.snapshot()["depth"],0)
                self.assertIsNone(receiver.error)
                self.assertEqual(self.rows(r),[])
            finally:
                release.set()
            r.close()
        self.assertEqual(self.stop(r)["reason"],"completed")
        self.assertEqual(len(self.rows(r)),1)

    def test_receiver_stop_failure_marks_async_close_error(self):
        r=self.rec()
        class Receiver:
            error=None
            q=detector.BoundedSampleQueue(1)
            def stop(self):
                raise OSError("receiver stop")
            def close(self):
                pass
        errors=detector.cleanup_resources(Receiver(),r,"duration_limit")
        self.assertTrue(any(label=="receiver stop" for label,_ in errors))
        self.assertEqual(self.stop(r)["reason"],"error")

    def test_failed_worker_preserves_prefix_and_cancels_suffix(self):
        started,release=threading.Event(),threading.Event()
        real=async_archive.publish_npz
        def publisher(root,job,minimum):
            if job.sequence==2:
                started.set()
                if not release.wait(5):
                    raise RuntimeError("barrier timeout")
                raise OSError("injected write failure")
            real(root,job,minimum)
        r=self.rec()
        self.addCleanup(release.set)
        noise=np.full(r.freq.shape,-100.,dtype=np.float32)
        with patch.object(async_archive,"publish_npz",side_effect=publisher):
            try:
                r.process(1700000000.,noise);r.flush()
                r.async_archive.idle()
                r.process(1700000000.+r.step,noise);r.flush()
                self.assertTrue(started.wait(5))
                r.process(1700000000.+2*r.step,noise);r.flush()
            finally:
                release.set()
            with self.assertRaises(WriterFailed):
                r.async_archive.writer.wait_idle()
            # No next archive submission needed to surface the failure.
            with self.assertRaises(WriterFailed):
                r.feed(np.zeros(2048,dtype=np.complex64),1700000001.)
            with self.assertRaises(detector.CleanupError):
                r.close()
        stop=self.stop(r)
        summary=stop["async_archive"]
        self.assertEqual(stop["reason"],"error")
        self.assertEqual(summary["writer"]["completed"],1)
        self.assertEqual(summary["writer"]["failed"],1)
        self.assertEqual(summary["writer"]["cancelled"],1)
        self.assertEqual(summary["indexed_spectra"],1)
        self.assertEqual([x["target"] for x in summary["pending_metadata"]],
                         ["spectra/S000002.npz","spectra/S000003.npz"])
        self.assertEqual([x.name for x in (r.path/"spectra").glob("*.npz")],["S000001.npz"])

    def test_metadata_failure_does_not_retry_csv_or_claim_clean_stop(self):
        r=self.rec()
        self.seed_event(r)
        r.async_archive.writer.wait_idle()
        actual_health=r.health
        def health(kind,**kw):
            if kind=="event_archive":
                raise OSError("metadata write failure")
            return actual_health(kind,**kw)
        with patch.object(r,"health",side_effect=health):
            with self.assertRaises(OSError):
                r.async_archive.reap()
            with self.assertRaises(detector.CleanupError):
                r.close()
        self.assertEqual(len(self.rows(r)),1)
        self.assertTrue((r.path/"events/E000001.npz").exists())
        stop=self.stop(r)
        self.assertEqual(stop["reason"],"error")
        self.assertEqual(stop["async_archive"]["metadata_failure"]["target"],"events/E000001.npz")
        self.assertEqual(stop["async_archive"]["unindexed_completed"],1)

    def test_final_partial_chunk_and_event_can_drain_with_single_job_budget(self):
        r=self.rec(writer_max_jobs=1)
        t=1700000000.
        noise=np.full(r.freq.shape,-100.,dtype=np.float32)
        r.base=noise.copy();hit=noise.copy();hit[len(hit)//2]+=30
        r.process(t,hit);r.process(t+r.step,hit)
        r.close()
        self.assertEqual(self.rows(r)[0]["quality"],"interrupted")
        summary=self.stop(r)["async_archive"]
        self.assertEqual(summary["writer"]["completed"],2)
        self.assertEqual(summary["indexed"],2)
        self.assertEqual(summary["writer"]["peak_jobs"],1)

    def test_profile_and_async_mutually_exclusive(self):
        with self.assertRaises(ValueError):
            detector.Recorder(self.cfg,192000,self.root,True,async_writes=True,profile_writes=True)


if __name__=="__main__":
    unittest.main()
