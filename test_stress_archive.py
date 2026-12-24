"""Small deterministic regressions for the hardware-free stall harness."""
from pathlib import Path
import tempfile
import unittest

import stress_archive as stress


class ArchiveStressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_arrival_arithmetic(self):
        self.assertEqual([stress.arrival_count(s) for s in (1, 5, 10, 30, 60)],
                         [93, 468, 937, 2812, 5625])

    def test_short_sync_stall_recovers_identically(self):
        ref = stress.replay(self.root, "baseline", "quiet", 1)
        result = stress.replay(self.root, "sync", "quiet", 1)
        self.assertEqual(result["queue_at_barrier_release"]["depth"], 93)
        self.assertTrue(stress.compare(ref, result))

    def test_long_sync_overflow_async_continues(self):
        ref = stress.replay(self.root, "baseline", "quiet", 10)
        sync = stress.replay(self.root, "sync", "quiet", 10)
        async_ = stress.replay(self.root, "async", "quiet", 10)
        self.assertEqual(sync["stop_cause"], "queue_overflow")
        self.assertEqual(sync["stall_arrivals"], 513)
        self.assertEqual(sync["stop"]["internal_discarded_samples"], 2048)
        self.assertEqual(sync["queue_at_barrier_release"]["pending_samples"], 1048576)
        self.assertIsNone(stress.compare(ref, sync))
        self.assertEqual(async_["stall_consumed_blocks"], 937)
        self.assertEqual(async_["queue_at_barrier_release"]["peak_depth"], 1)
        self.assertTrue(stress.compare(ref, async_))

    def test_writer_saturation_is_not_callback_loss(self):
        result = stress.replay(self.root, "async", "busy", 5, jobs=1)
        self.assertEqual(result["stop_cause"], "writer_capacity")
        a = result["stop"]["async_archive"]
        self.assertEqual(a["indexed_spectra"], 1)
        self.assertEqual(a["rejected"]["target"], "events/E000001.npz")
        self.assertEqual(a["writer"]["peak_jobs"], 1)
        self.assertEqual(result["stop"]["internal_discarded_samples"], 0)

    def test_byte_capacity_is_distinct_from_job_count(self):
        result = stress.replay(self.root, "async", "quiet", 35, jobs=8, mib=1)
        self.assertEqual(result["stop_cause"], "writer_capacity")
        a = result["stop"]["async_archive"]
        self.assertEqual(a["rejected"]["target"], "spectra/S000002.npz")
        self.assertEqual(a["writer"]["rejected_capacity"], 1)
        self.assertLess(a["writer"]["peak_jobs"], 8)
        self.assertLessEqual(a["writer"]["peak_bytes"], 2**20)

    def test_output_must_be_new(self):
        with self.assertRaises(FileExistsError):
            stress.run(self.root, [1], ["quiet"], 8, 32)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
