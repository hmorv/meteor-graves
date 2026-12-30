"""Desktop tests for incremental acknowledgement-prefix storage and export."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np

import observation_checkpoint as oc
import observation_sync as sync
from tests import test_observation_checkpoint as fixtures
from daily_report import build_report


class IncrementalSyncTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.CheckpointTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.source = self.fixture.source
        self.store = self.fixture.root/"sync-store"
        self.exports = self.fixture.root/"exports"

    def update(self, **kw):
        return sync.sync(self.source,self.store,reserve_bytes=0,**kw)

    def verify(self, name=None):
        return sync.verify(self.store,name)

    def export(self, name=None):
        return sync.export(self.store,self.exports,checkpoint=name,reserve_bytes=0)

    def append(self, number):
        self.fixture.add_event(number)
        self.fixture.add_spectrum(number,number)
        # Ensure new unique archive payloads (the base fixture deliberately
        # emits identical compressed arrays for both event and spectrum).
        for i,path in enumerate((self.source/f"events/E{number:06d}.npz",
                                 self.source/f"spectra/S{number:06d}.npz")):
            with np.load(path,allow_pickle=False) as archive:
                arrays = dict(archive)
            arrays["power_db_x10"] = np.full((2,1),number*10+i,dtype=np.int16)
            np.savez_compressed(path,**arrays)

    def test_incremental_only_reads_new_source_archives(self):
        before = self.fixture.snapshot()
        first = self.update()
        self.assertEqual(self.fixture.snapshot(),before)
        self.assertEqual(first["transfer"]["new_archives"],2)
        self.assertEqual(first["transfer"]["reused_archives"],0)
        self.assertEqual(len(list((self.store/"objects").glob("*.npz"))),1)
        self.append(2)
        before = self.fixture.snapshot()
        with patch.object(oc,"copy_archive",wraps=oc.copy_archive) as copied:
            second = self.update()
        self.assertEqual({call.args[0].name for call in copied.call_args_list},
                         {"E000002.npz","S000002.npz"})
        self.assertEqual(second["transfer"]["new_archives"],2)
        self.assertEqual(second["transfer"]["reused_archives"],2)
        self.assertEqual(len(list((self.store/"objects").glob("*.npz"))),3)
        self.assertEqual(second["previous_checkpoint"],first["checkpoint_id"])
        self.assertEqual(self.verify()["checkpoint"]["acknowledged_events"],2)
        self.assertEqual(self.verify(first["checkpoint_id"])["checkpoint"]["acknowledged_events"],1)
        self.assertEqual(self.fixture.snapshot(),before)

    def test_no_new_archives_no_source_payload_reads(self):
        first = self.update()
        with patch.object(oc,"copy_archive",side_effect=AssertionError("unexpected archive read")):
            second = self.update()
        self.assertEqual(second["transfer"]["source_archive_bytes"],0)
        self.assertEqual(second["transfer"]["new_object_bytes"],0)
        self.assertEqual(second["checkpoint"]["files"],first["checkpoint"]["files"])

    def test_export_previous_and_current_with_no_source_access(self):
        first = self.update()
        self.append(2)
        second = self.update()
        # A store is usable even after its original source is disconnected.
        self.source.rename(self.source.with_name("disconnected"))
        older = self.export(first["checkpoint_id"])
        newer = self.export(second["checkpoint_id"])
        self.assertEqual(oc.verify_checkpoint(older)["acknowledged_events"],1)
        self.assertEqual(oc.verify_checkpoint(newer)["acknowledged_events"],2)
        self.assertEqual((older/"data"/self.source.name/"events.csv").read_bytes(),
                         (self.store/"checkpoints"/first["checkpoint_id"]/"events.csv").read_bytes())
        report = build_report(newer/"data",dt.date(2026,12,26))
        self.assertEqual(report["hourly"][17]["candidate_count"],2)
        self.assertIsNone(report["hourly"][17]["candidates_per_valid_hour"])
        path = newer/"data"/self.source.name/"events/E000001.npz"
        path.write_bytes(b"damaged export")
        self.assertEqual(self.verify()["checkpoint"]["acknowledged_events"],2)

    def test_unacknowledged_rows_and_archives_excluded(self):
        self.update()
        self.fixture.add_event(2,ack=False)
        self.fixture.add_spectrum(2,2,ack=False)
        s = self.update()
        self.assertEqual(s["transfer"]["new_archives"],0)
        self.assertEqual(s["checkpoint"]["acknowledged_events"],1)
        self.assertEqual(s["checkpoint"]["acknowledged_spectra"],1)

    def test_source_archive_mutation_rejected_without_pointer_change(self):
        first = self.update()
        path = self.source/"spectra/S000001.npz"
        with path.open("ab") as f:
            f.write(b"changed")
        with self.assertRaisesRegex(ValueError,"source archive changed"):
            self.update()
        self.assertEqual(self.verify()["checkpoint_id"],first["checkpoint_id"])

    def test_prior_log_mutation_rejected(self):
        first = self.update()
        path = self.source/"health.jsonl"
        path.write_bytes(path.read_bytes().replace(b'"utc": "2026-12-26T17:00:00Z"',b'"utc": "2026-12-26T17:00:02Z"'))
        with self.assertRaisesRegex(ValueError,"prefix changed"):
            self.update()
        self.assertEqual(self.verify()["checkpoint_id"],first["checkpoint_id"])

    def test_rollback_to_earlier_valid_prefix_rejected(self):
        health = (self.source/"health.jsonl").read_bytes()
        events = (self.source/"events.csv").read_bytes()
        self.update()
        self.append(2)
        second = self.update()
        (self.source/"health.jsonl").write_bytes(health)
        (self.source/"events.csv").write_bytes(events)
        with self.assertRaisesRegex(ValueError,"shrank"):
            self.update()
        self.assertEqual(self.verify()["checkpoint_id"],second["checkpoint_id"])

    def test_cache_damage_detected_before_reuse_and_export(self):
        first = self.update()
        path = next((self.store/"objects").glob("*.npz"))
        path.write_bytes(b"damage")
        for action in (self.update,self.verify,self.export):
            with self.assertRaisesRegex(ValueError,"Cached object changed"):
                action()
        self.assertEqual(sync.current_id(self.store),first["checkpoint_id"])

    def test_verify_rehashes_cache_not_only_stat(self):
        self.update()
        with patch.object(oc,"digest_file",return_value="0"*64):
            with self.assertRaisesRegex(ValueError,"checksum mismatch"):
                self.verify()

    def test_interrupted_sync_keeps_pointer_and_resumes(self):
        first = self.update()
        self.append(2)
        original = sync.install_object
        calls = 0

        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls==2:
                raise OSError("injected copy interruption")
            return original(*args)

        with patch.object(sync,"install_object",side_effect=fail_second):
            with self.assertRaisesRegex(OSError,"interruption"):
                self.update()
        self.assertEqual(self.verify()["checkpoint_id"],first["checkpoint_id"])
        self.assertFalse(list((self.store/"checkpoints").glob(".sync-stage-*")))
        second = self.update()
        self.assertEqual(second["transfer"]["new_archives"],2)
        self.assertLess(second["transfer"]["new_object_bytes"],second["transfer"]["source_archive_bytes"])
        self.assertEqual(self.verify()["checkpoint"]["acknowledged_events"],2)

    def test_pointer_publication_failure_preserves_previous(self):
        first = self.update()
        self.append(2)
        with patch.object(sync,"publish_pointer",side_effect=OSError("injected pointer failure")):
            with self.assertRaisesRegex(OSError,"pointer failure"):
                self.update()
        self.assertEqual(self.verify()["checkpoint_id"],first["checkpoint_id"])
        self.assertEqual(self.update()["checkpoint"]["acknowledged_spectra"],2)

    def test_live_append_during_copy_excluded_until_next_sync(self):
        original = sync.install_object
        appended = False

        def append(*args):
            nonlocal appended
            if not appended:
                appended = True
                self.append(2)
            return original(*args)

        with patch.object(sync,"install_object",side_effect=append):
            first = self.update()
        self.assertEqual(first["checkpoint"]["acknowledged_spectra"],1)
        self.assertEqual(self.update()["checkpoint"]["acknowledged_spectra"],2)

    def test_source_mutation_during_sync_rejected(self):
        first = self.update()
        self.append(2)
        original = sync.install_object

        def change(*args):
            result = original(*args)
            with (self.source/"spectra/S000001.npz").open("ab") as f:
                f.write(b"changed during copy")
            return result

        with patch.object(sync,"install_object",side_effect=change):
            with self.assertRaisesRegex(ValueError,"inventory changed"):
                self.update()
        self.assertEqual(self.verify()["checkpoint_id"],first["checkpoint_id"])

    def test_work_budget_lock_and_output_isolation(self):
        first = self.update()
        self.append(2)
        with self.assertRaisesRegex(ValueError,"work budget"):
            self.update(max_bytes=1)
        with sync.locked(self.store):
            with self.assertRaisesRegex(ValueError,"locked"):
                self.update()
        with self.assertRaisesRegex(ValueError,"trees must be separate"):
            sync.sync(self.source,self.source.parent/"nested",reserve_bytes=0)
        with self.assertRaisesRegex(ValueError,"trees must be separate"):
            sync.export(self.store,self.source.parent/"nested",reserve_bytes=0)
        self.assertEqual(self.verify()["checkpoint_id"],first["checkpoint_id"])

    def test_initial_pointer_failure_can_retry(self):
        with patch.object(sync,"publish_pointer",side_effect=OSError("initial pointer failure")):
            with self.assertRaisesRegex(OSError,"initial pointer failure"):
                self.update()
        self.assertIsNone(sync.current_id(self.store))
        self.assertEqual(self.update()["checkpoint"]["acknowledged_events"],1)

    def test_actual_async_recorder_two_cuts(self):
        from detector import DEFAULTS, Recorder
        cfg = DEFAULTS.copy()
        cfg["min_free_gib"] = 0
        rec = Recorder(cfg,192000,self.fixture.root/"synthetic",True,async_writes=True)
        self.addCleanup(rec.close)
        rec.health("start",reason="acquisition_started")
        noise = np.full(rec.freq.shape,-100.,dtype=np.float32)
        rec.base = noise.copy()
        hit = noise.copy()
        hit[len(hit)//2] += 30
        t = 1798304400.
        rec.process(t,hit)
        rec.process(t+rec.step,hit)
        rec.process(t+rec.step+cfg["release_s"]+rec.step,noise)
        rec.flush()
        rec.async_archive.idle()
        self.source = rec.path
        with self.assertRaisesRegex(ValueError,"allow-simulation"):
            self.update()
        first = self.update(allow_simulation=True)
        rec.process(t+1,noise)
        rec.flush()
        rec.async_archive.idle()
        second = self.update(allow_simulation=True)
        self.assertEqual(first["checkpoint"]["acknowledged_spectra"],1)
        self.assertEqual(second["checkpoint"]["acknowledged_spectra"],2)
        self.assertEqual(second["transfer"]["new_archives"],1)
        self.assertEqual(oc.verify_checkpoint(self.export())["acknowledged_spectra"],2)

    def test_cli_sync_verify_export(self):
        command = [sys.executable,str(Path(sync.__file__).resolve())]
        result = subprocess.run(command+["sync","--session",str(self.source),
            "--store",str(self.store),"--reserve-mib","0"],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["new_archives"],2)
        result = subprocess.run(command+["verify","--store",str(self.store)],
                                capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        result = subprocess.run(command+["export","--store",str(self.store),
            "--output-root",str(self.exports),"--reserve-mib","0"],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(oc.verify_checkpoint(Path(result.stdout.strip()))["acknowledged_events"],1)


if __name__=="__main__":
    unittest.main()
