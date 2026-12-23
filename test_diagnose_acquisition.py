import json
from pathlib import Path
import tempfile
import unittest

from diagnose_acquisition import read_session


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.meta = dict(version="1.1.1", simulation=False, sample_rate=192000, queue_capacity_blocks=512)
        self.rows = [
            dict(type="archive", utc="2026-12-22T00:00:00Z", file="S000001.npz", write_duration_s=.5),
            dict(type="event_archive", utc="2026-12-22T00:00:30Z", event_id="E000001", write_duration_s=7),
            dict(type="acquisition_loss", utc="2026-12-22T00:00:32Z", reason="queue_overflow",
                 queue=dict(capacity=512, depth=512, pending_samples=1048576), internal_discarded_samples=2048),
            dict(type="archive", utc="2026-12-22T00:00:33Z", file="S000002.npz", write_duration_s=9),
            dict(type="stop", utc="2026-12-22T00:00:34Z", reason="error"),
        ]

    def write(self):
        (self.path/"session.json").write_text(json.dumps(self.meta), encoding="utf-8")
        (self.path/"health.jsonl").write_text("".join(json.dumps(r)+"\n" for r in self.rows), encoding="utf-8")

    def test_prior_only_and_no_mutation(self):
        self.write()
        before = (self.path/"health.jsonl").read_bytes()
        result = read_session(self.path)
        self.assertEqual(result["write_latency"]["archive"]["max_s"], 9)
        failure, = result["overflows"]
        self.assertAlmostEqual(failure["queued_iq_seconds"], 1048576/192000)
        related, = failure["preceding_writes_at_least_queued_iq_duration"]
        self.assertEqual(related["identifier"], "E000001")
        self.assertEqual(related["seconds_before_loss_health"], 2)
        self.assertEqual(before, (self.path/"health.jsonl").read_bytes())

    def test_missing_stop_rejected(self):
        self.rows.pop()
        self.write()
        with self.assertRaisesRegex(ValueError, "closed"):
            read_session(self.path)

    def test_simulation_rejected(self):
        self.meta["simulation"] = True
        self.write()
        with self.assertRaisesRegex(ValueError, "real detector"):
            read_session(self.path)

    def test_clock_discontinuity_rejected(self):
        self.rows.insert(-1, dict(type="clock_discontinuity", utc="2026-12-22T00:00:33Z"))
        self.write()
        with self.assertRaisesRegex(ValueError, "Clock"):
            read_session(self.path)

    def test_negative_latency_rejected(self):
        self.rows[0]["write_duration_s"] = -1
        self.write()
        with self.assertRaisesRegex(ValueError, "write duration"):
            read_session(self.path)

    def test_incomplete_log_rejected(self):
        self.write()
        file = self.path/"health.jsonl"
        file.write_bytes(file.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            read_session(self.path)


if __name__ == "__main__":
    unittest.main()
