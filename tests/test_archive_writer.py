"""Deterministic tests of the standalone writer; no receiver required."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

from archive_writer import (ArchiveWriter, WriterClosed, WriterFailed, WriterFull,
                            WriterTimeout, publish_npz)


class ArchiveWriterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for folder in ("events", "spectra"):
            (self.root/folder).mkdir()

    @staticmethod
    def arrays():
        return {"power": np.arange(8, dtype=np.int16), "valid": np.ones(8, dtype=bool)}

    def writer(self, **kw):
        options = dict(max_jobs=4, max_bytes=1024)
        options.update(kw)
        writer = ArchiveWriter(self.root, **options)
        def cleanup():
            try:
                writer.close(timeout=10)
            except WriterFailed:
                pass
        self.addCleanup(cleanup)
        return writer

    def gated(self, **kw):
        started, release = threading.Event(), threading.Event()
        order = []

        def publisher(root, job, minimum):
            order.append(job.sequence)
            started.set()
            if not release.wait(5):
                raise RuntimeError("test barrier timed out")
            self.assertFalse(any(a.flags.writeable for a in job.arrays.values()))
            publish_npz(root, job, minimum)

        w = self.writer(publisher=publisher, **kw)
        self.addCleanup(release.set)
        return w, started, release, order

    def assert_conservation(self, snap):
        self.assertEqual(snap["accepted"], snap["completed"]+snap["failed"]+
                         snap["cancelled"]+snap["queued"]+snap["in_flight"])
        self.assertLessEqual(snap["peak_jobs"], snap["max_jobs"])
        self.assertLessEqual(snap["peak_bytes"], snap["max_bytes"])

    def test_fifo_owned_arrays_and_drain(self):
        w, started, release, order = self.gated()
        source = self.arrays()
        expected = source["power"].copy()
        self.assertEqual(w.submit("events/E000001.npz", source), 1)
        self.assertTrue(started.wait(5))
        source["power"][:] = -1
        self.assertEqual(w.submit("spectra/S000001.npz", self.arrays()), 2)
        self.assertEqual(w.submit("events/E000002.npz", self.arrays()), 3)
        snap = w.snapshot()
        self.assertEqual((snap["queued"], snap["in_flight"]), (2, 1))
        self.assert_conservation(snap)
        release.set()
        snap = w.close(timeout=5)
        self.assertEqual(order, [1, 2, 3])
        self.assertEqual(snap["state"], "closed")
        self.assertEqual(snap["completed"], 3)
        self.assertEqual(snap["pending_bytes"], 0)
        self.assertEqual(snap["last_completed_sequence"], 3)
        self.assert_conservation(snap)
        with np.load(self.root/"events/E000001.npz", allow_pickle=False) as archive:
            np.testing.assert_array_equal(archive["power"], expected)
            np.testing.assert_array_equal(archive["valid"], source["valid"])
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_reference_arrays_match_synchronous_npz(self):
        from detector import atomic_npz
        fixture = Path(__file__).resolve().parent/"fixtures"/"detector_v1_0_reference.npz"
        with np.load(fixture, allow_pickle=False) as source:
            arrays = {key: source[key].copy() for key in source.files}
        size = sum(a.nbytes for a in arrays.values())
        w = self.writer(max_bytes=size)
        control = self.root/"control.npz"
        atomic_npz(control, **arrays)
        w.submit("spectra/S000001.npz", arrays)
        w.close(timeout=5)
        with np.load(control, allow_pickle=False) as old, np.load(
                self.root/"spectra/S000001.npz", allow_pickle=False) as new:
            self.assertEqual(old.files, new.files)
            for key in old.files:
                self.assertEqual(old[key].dtype, new[key].dtype)
                np.testing.assert_array_equal(old[key], new[key])

    def test_secondary_close_failure_preserves_fsync_stage(self):
        import archive_writer
        original = archive_writer.tempfile.NamedTemporaryFile

        class FailingClose:
            def __init__(self, stream):
                self.stream = stream
            def __getattr__(self, name):
                return getattr(self.stream, name)
            def close(self):
                self.stream.close()
                raise OSError("secondary close")

        def factory(*args, **kwargs):
            return FailingClose(original(*args, **kwargs))

        with patch("archive_writer.tempfile.NamedTemporaryFile", side_effect=factory), \
                patch("archive_writer.os.fsync", side_effect=OSError("primary fsync")):
            w = self.writer()
            w.submit("spectra/S000001.npz", self.arrays())
            with self.assertRaisesRegex(WriterFailed, "primary fsync"):
                w.close(timeout=5)
        failure = w.snapshot()["failure"]
        self.assertEqual(failure["stage"], "fsync")
        self.assertTrue(any("secondary close" in note for note in failure["notes"]))
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_job_capacity_includes_active_and_rejects_without_wait(self):
        w, started, release, _ = self.gated(max_jobs=2)
        w.submit("events/E000001.npz", self.arrays())
        self.assertTrue(started.wait(5))
        w.submit("events/E000002.npz", self.arrays())
        with self.assertRaises(WriterFull):
            w.submit("events/E000003.npz", self.arrays())
        snap = w.snapshot()
        self.assertEqual(snap["accepted"], 2)
        self.assertEqual(snap["rejected_capacity"], 1)
        self.assertEqual(snap["peak_jobs"], 2)
        self.assert_conservation(snap)
        release.set()
        self.assertEqual(w.close(timeout=5)["completed"], 2)
        self.assertFalse((self.root/"events/E000003.npz").exists())

    def test_byte_capacity_includes_active_and_rejects_oversize(self):
        w, started, release, _ = self.gated(max_bytes=48)
        w.submit("events/E000001.npz", self.arrays())
        self.assertTrue(started.wait(5))
        w.submit("events/E000002.npz", self.arrays())
        with self.assertRaises(WriterFull):
            w.submit("events/E000003.npz", self.arrays())
        snap = w.snapshot()
        self.assertEqual(snap["pending_bytes"], 48)
        self.assertEqual(snap["peak_bytes"], 48)
        self.assert_conservation(snap)
        release.set()
        w.close(timeout=5)
        # Oversized single jobs are also rejected by an empty writer.
        other = self.writer(max_bytes=12)
        with self.assertRaises(WriterFull):
            other.submit("spectra/S000001.npz", self.arrays())
        self.assertEqual(other.close(timeout=5)["accepted"], 0)

    def test_timeout_preserves_inflight_accounting_and_stops_submission(self):
        w, started, release, _ = self.gated()
        w.submit("events/E000001.npz", self.arrays())
        self.assertTrue(started.wait(5))
        with self.assertRaises(WriterTimeout):
            w.close(timeout=0)
        snap = w.snapshot()
        self.assertEqual(snap["state"], "draining")
        self.assertEqual(snap["in_flight"], 1)
        self.assertEqual(snap["completed"], 0)
        self.assert_conservation(snap)
        with self.assertRaises(WriterClosed):
            w.submit("events/E000002.npz", self.arrays())
        release.set()
        self.assertEqual(w.close(timeout=5)["completed"], 1)
        self.assertEqual(w.close(timeout=5)["state"], "closed")

    def test_fail_stop_cancels_queued_jobs_and_preserves_completed_prefix(self):
        started, release = threading.Event(), threading.Event()

        def publisher(root, job, minimum):
            if job.sequence == 2:
                started.set()
                if not release.wait(5):
                    raise RuntimeError("test barrier timed out")
                raise OSError("injected write failure")
            publish_npz(root, job, minimum)

        w = self.writer(publisher=publisher)
        self.addCleanup(release.set)
        for i in range(1, 3):
            w.submit(f"events/E{i:06d}.npz", self.arrays())
        self.assertTrue(started.wait(5))
        for i in range(3, 5):
            w.submit(f"events/E{i:06d}.npz", self.arrays())
        release.set()
        with self.assertRaisesRegex(WriterFailed, "injected write failure"):
            w.close(timeout=5)
        with self.assertRaises(WriterFailed):
            w.check()
        with self.assertRaises(WriterFailed):
            w.submit("events/E000005.npz", self.arrays())
        snap = w.snapshot()
        self.assertEqual((snap["completed"], snap["failed"], snap["cancelled"]), (1, 1, 2))
        self.assertEqual(snap["cancelled_sequence_range"], (3, 4))
        self.assertEqual(snap["failure"]["sequence"], 2)
        self.assertIsNone(snap["failure"]["published"])
        self.assertEqual(snap["pending_bytes"], 0)
        self.assert_conservation(snap)
        self.assertEqual([x.name for x in (self.root/"events").glob("*.npz")], ["E000001.npz"])

    def test_existing_file_not_overwritten(self):
        target = self.root/"events/E000001.npz"
        target.write_bytes(b"original")
        w = self.writer()
        w.submit("events/E000001.npz", self.arrays())
        with self.assertRaises(WriterFailed):
            w.close(timeout=5)
        self.assertEqual(target.read_bytes(), b"original")
        self.assertFalse(w.snapshot()["failure"]["published"])
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_atomic_no_replace_when_target_appears_during_publish(self):
        target = self.root/"events/E000001.npz"
        original_link = os.link

        def race(temp, final):
            self.assertFalse(target.exists())
            with np.load(temp, allow_pickle=False) as a:
                np.testing.assert_array_equal(a["power"], self.arrays()["power"])
            target.write_bytes(b"concurrent original")
            original_link(temp, final)

        with patch("archive_writer.os.link", side_effect=race):
            w = self.writer()
            w.submit("events/E000001.npz", self.arrays())
            with self.assertRaises(WriterFailed):
                w.close(timeout=5)
        self.assertEqual(target.read_bytes(), b"concurrent original")
        self.assertEqual(w.snapshot()["failure"]["stage"], "publish")
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_fsync_failure_not_published_and_temp_removed(self):
        with patch("archive_writer.os.fsync", side_effect=OSError("injected fsync")):
            w = self.writer()
            w.submit("spectra/S000001.npz", self.arrays())
            with self.assertRaises(WriterFailed):
                w.close(timeout=5)
        self.assertEqual(w.snapshot()["failure"]["stage"], "fsync")
        self.assertFalse(w.snapshot()["failure"]["published"])
        self.assertFalse(list(self.root.rglob("*.npz")))
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_serialization_failure_not_published(self):
        with patch("archive_writer.np.savez_compressed", side_effect=OSError("encode failed")):
            w = self.writer()
            w.submit("spectra/S000001.npz", self.arrays())
            with self.assertRaises(WriterFailed):
                w.close(timeout=5)
        self.assertEqual(w.snapshot()["failure"]["stage"], "serialization")
        self.assertFalse(list(self.root.rglob("*.tmp")))
        self.assertFalse(list(self.root.rglob("*.npz")))

    def test_postpublication_cleanup_failure_reports_published(self):
        original = Path.unlink

        def fail_temp(path, *args, **kwargs):
            if path.suffix == ".tmp":
                raise OSError("cannot unlink temporary")
            return original(path, *args, **kwargs)

        with patch.object(Path, "unlink", fail_temp):
            w = self.writer()
            w.submit("events/E000001.npz", self.arrays())
            with self.assertRaises(WriterFailed):
                w.close(timeout=5)
        failure = w.snapshot()["failure"]
        self.assertEqual(failure["stage"], "temporary_cleanup")
        self.assertTrue(failure["published"])
        self.assertTrue(failure["notes"])
        self.assertTrue((self.root/"events/E000001.npz").is_file())
        self.assertEqual(w.snapshot()["completed"], 0)

    def test_disk_space_guard(self):
        w = self.writer(min_free_bytes=10**30)
        w.submit("events/E000001.npz", self.arrays())
        with self.assertRaisesRegex(WriterFailed, "Insufficient free"):
            w.close(timeout=5)
        self.assertEqual(w.snapshot()["failure"]["stage"], "preflight")
        self.assertFalse(list(self.root.rglob("*.npz")))

    def test_invalid_inputs_and_limits(self):
        w = self.writer()
        for name in ("../E000001.npz", "events/../E000001.npz", "events/E1.npz",
                     "spectra\\S000001.npz", "/events/E000001.npz"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                w.submit(name, self.arrays())
        for arrays in ({"x": np.array([object()])}, {"file": np.array([1])},
                       {"allow_pickle": np.array([1])}, {}, {"x": np.array([])}):
            with self.assertRaises(ValueError):
                w.submit("events/E000001.npz", arrays)
        self.assertEqual(w.close(timeout=5)["accepted"], 0)
        for kwargs in ({"max_jobs": 0, "max_bytes": 100}, {"max_jobs": 1, "max_bytes": True},
                       {"max_jobs": 1, "max_bytes": 100, "min_free_bytes": -1}):
            with self.assertRaises(ValueError):
                ArchiveWriter(self.root, **kwargs)

    def test_duplicate_inflight_target_rejected(self):
        w, started, release, _ = self.gated()
        w.submit("events/E000001.npz", self.arrays())
        self.assertTrue(started.wait(5))
        with self.assertRaisesRegex(ValueError, "already"):
            w.submit("events/E000001.npz", self.arrays())
        release.set()
        self.assertEqual(w.close(timeout=5)["completed"], 1)


if __name__ == "__main__":
    unittest.main()
