"""Small scheduler/accounting tests; no timing-sensitive CI acceptance gate."""
from pathlib import Path
import tempfile
import threading
import unittest

import stress_archive_realtime as rt


class RealtimeHarnessTests(unittest.TestCase):
    def test_pacing_stats_rejects_late_burst(self):
        period = rt.PERIOD_NS
        self.assertTrue(rt.schedule_stats([0, period // 2, period])["pacing_ok"])
        self.assertFalse(rt.schedule_stats([0] * 100 + [3 * period])["pacing_ok"])
        self.assertFalse(rt.schedule_stats([2 * period] * 100)["pacing_ok"])
        self.assertFalse(rt.schedule_stats([])["pacing_ok"])

    def test_gate_alignment_and_coverage(self):
        origin = 1000000000
        start = origin + round(rt.virtual.PRELUDE_BLOCKS * rt.virtual.BLOCK * 1e9 / rt.virtual.FS)
        gate = [start, start + 10**9]
        stamps = [start + i * rt.PERIOD_NS for i in range(1, 100)]
        self.assertTrue(rt.gate_coverage(gate, origin, stamps, None, 1))
        self.assertFalse(rt.gate_coverage(gate, origin, stamps[:10], None, 1))
        self.assertTrue(rt.gate_coverage(gate, origin, stamps[:10], stamps[9], 1))
        self.assertFalse(rt.gate_coverage(gate, origin, stamps, start - 1, 1))
        self.assertFalse(rt.gate_coverage([start+10**9, start+2*10**9], origin,
                                          stamps, None, 1))

    def test_producer_generates_and_drains_small_prefix(self):
        # Real schedule, but assert only counts and cleanup, not host latency.
        with tempfile.TemporaryDirectory() as root:
            r = rt.virtual.Replay(Path(root), "sync", "quiet", 8, 32)
            p = rt.Producer(r, 4)
            try:
                p.thread.start()
                self.assertTrue(p.done.wait(5))
                self.assertIsNone(p.error)
                self.assertEqual(len(p.timestamps), 4)
                self.assertEqual(r.accepted, 4)
                for _ in range(4):
                    r.consume()
                self.assertEqual(r.delivered, 4)
            finally:
                p.join()
                r.close(None)

    def test_absolute_wait_uses_bounded_sleep_and_reports_oversleep(self):
        ticks = [0]
        sleeps = []
        def sleep(seconds):
            sleeps.append(seconds)
            ticks[0] += round(seconds * 1e9) + 2_000_000
        cancel = threading.Event()
        self.assertTrue(rt.wait_until(120_000_000, cancel,
                        clock=lambda: ticks[0], sleeper=sleep))
        self.assertEqual(len(sleeps), 3)
        self.assertTrue(all(0 < x <= .05 for x in sleeps))
        self.assertEqual(ticks[0], 122_000_000)
        # An already expired deadline requires no additional wait.
        self.assertTrue(rt.wait_until(120_000_000, cancel,
                        clock=lambda: ticks[0], sleeper=sleep))
        self.assertEqual(len(sleeps), 3)

    def test_cancel_during_wait_prevents_next_callback(self):
        cancel = threading.Event()
        sleeps = []
        def sleep(seconds):
            sleeps.append(seconds)
            cancel.set()
        self.assertFalse(rt.wait_until(10_000_000, cancel,
                         clock=lambda: 0, sleeper=sleep))
        self.assertEqual(len(sleeps), 1)
        self.assertFalse(rt.wait_until(10_000_000, cancel,
                         clock=lambda: 0, sleeper=sleep))
        self.assertEqual(len(sleeps), 1)

    def test_clock_provenance(self):
        result = rt.clock_diagnostics()
        self.assertTrue(result["monotonic"])
        self.assertGreater(result["nominal_resolution_s"], 0)
        self.assertEqual(result["probe_intervals"], 4096)

    def test_existing_directory_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(FileExistsError):
                rt.run(root, [1], ["quiet"], 8, 32)
            self.assertEqual(list(Path(root).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
