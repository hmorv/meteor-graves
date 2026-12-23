"""Reproduce the 1.1.1 synchronous archive backpressure path without hardware."""
import csv
import ctypes as C
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

import detector


class SynchronousStallTests(unittest.TestCase):
    def exercise(self, kind, arrivals):
        # The barrier models a blocked write, not a particular disk latency.
        # No wall-clock sleeps or native SDR dependency are needed.
        with tempfile.TemporaryDirectory() as root:
            cfg = detector.DEFAULTS.copy()
            cfg["min_free_gib"] = 0
            fs = 192000
            if kind == "spectra":
                cfg["archive_s"] = .01
            rec = detector.Recorder(cfg, fs, root, simulation=True)
            rx = object.__new__(detector.Airspy)
            rx.q = detector.BoundedSampleQueue(cfg["queue_capacity_blocks"])
            rx.error = None
            entered, release = threading.Event(), threading.Event()
            errors = []
            original = detector.atomic_npz
            t = 1700000000.0
            noise = np.full(rec.freq.shape, -100., dtype=np.float32)
            if kind == "events":
                rec.base = noise.copy()
                hit = noise.copy()
                hit[len(hit)//2] += 30
                rec.process(t, hit)
                rec.process(t + rec.step, hit)
                self.assertIsNotNone(rec.event)
                when = t + rec.step + cfg["release_s"] + rec.step
            else:
                when = t

            def blocked(path, **arrays):
                if path.parent.name == kind:
                    entered.set()
                    if not release.wait(10):
                        raise RuntimeError("Test write barrier timed out")
                original(path, **arrays)

            def consume():
                try:
                    rec.process(when, noise)
                except BaseException as error:
                    errors.append(error)

            native = (C.c_float * 4096)()
            transfer = detector.Transfer(None, None, native, 2048, 0)
            try:
                with patch.object(detector, "atomic_npz", side_effect=blocked):
                    worker = threading.Thread(target=consume)
                    worker.start()
                    try:
                        self.assertTrue(entered.wait(10), "Expected synchronous NPZ call")
                        self.assertTrue(worker.is_alive())
                        results = [rx.callback(C.pointer(transfer)) for _ in range(arrivals)]
                        self.assertEqual(results[:512], [0] * min(arrivals, 512))
                        if arrivals > 512:
                            self.assertEqual(results[512:], [1])
                            self.assertEqual(rx.error.reason, "queue_overflow")
                            self.assertEqual(rx.error.internal_discarded_samples, 2048)
                            self.assertEqual(rx.error.pending_samples, 512 * 2048)
                            self.assertEqual(rx.error.controller_reported_samples, 0)
                        else:
                            self.assertIsNone(rx.error)
                        self.assertEqual(rx.q.snapshot()["depth"], min(arrivals, 512))
                    finally:
                        release.set()
                        worker.join(10)
                    self.assertFalse(worker.is_alive())
                    self.assertEqual(errors, [])
                expected = list((rec.path / kind).glob("*.npz"))
                self.assertEqual(len(expected), 1)
                with np.load(expected[0], allow_pickle=False) as archive:
                    self.assertGreater(len(archive["utc_unix"]), 0)
                if kind == "events":
                    with (rec.path / "events.csv").open(newline="") as stream:
                        self.assertEqual(len(list(csv.DictReader(stream))), 1)
            finally:
                rec.close()

    def test_spectral_write_blocks_consumer_until_real_callback_queue_overflows(self):
        self.exercise("spectra", 513)

    def test_event_write_blocks_consumer_until_real_callback_queue_overflows(self):
        self.exercise("events", 513)

    def test_shorter_blockage_below_capacity_does_not_overflow(self):
        self.exercise("spectra", 20)


if __name__ == "__main__":
    unittest.main()
