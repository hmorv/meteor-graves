"""Desktop tests for read-only acknowledgement-prefix checkpoints."""
import csv
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np

import observation_checkpoint as oc
from daily_report import build_report
from detector import DEFAULTS, Recorder
from observation import UTC


STAMP = "2026-12-26T17:00:00Z"


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root/"raw"/"20261226T170000Z_abcdef"
        self.source.mkdir(parents=True)
        for folder in ("events", "spectra"):
            (self.source/folder).mkdir()
        self.out = self.root/"checkpoints"
        self.meta = {"version": "1.2.0-dev", "simulation": False,
                     "utc_created": STAMP, "hop_s": 1.0,
                     "archive_writer": {"schema_version": 1, "mode": "async_experimental"}}
        self.write_meta()
        self.health("start")
        self.add_event(1)
        self.add_spectrum(1, 1)

    def write_meta(self):
        (self.source/"session.json").write_text(json.dumps(self.meta), encoding="utf-8")

    def health(self, kind, **fields):
        with (self.source/"health.jsonl").open("ab") as stream:
            stream.write((json.dumps({"utc": STAMP, "type": kind, **fields})+"\n").encode())

    def archive(self, name):
        t = dt.datetime.fromisoformat(STAMP.replace("Z", "+00:00")).timestamp()
        np.savez_compressed(self.source/name,
            utc_unix=np.array([t+.5,t+1.5]), valid=np.array([True, True]),
            broadband=np.array([False, False]), segment=np.array([0,0]),
            doppler_axis_hz=np.array([0.]), power_db_x10=np.zeros((2,1), dtype=np.int16),
            peak_bin_snr_db=np.array([15.,15.]), peak_doppler_hz=np.array([0.,0.]),
            noise_dbfs=np.array([-100.,-100.]))

    def add_event(self, number, ack=True):
        eid = f"E{number:06d}"
        self.archive(f"events/{eid}.npz")
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        if number == 1:
            writer.writerow(oc.FIELDS)
        writer.writerow([eid, STAMP, "2026-12-26T17:00:01Z", 1, 15, 0, 0, 0,
                         2, "candidate", 0, f"events/{eid}.npz"])
        with (self.source/"events.csv").open("ab") as stream:
            stream.write(buf.getvalue().encode())
        if ack:
            self.health("event_archive", event_id=eid)

    def add_spectrum(self, number, events, ack=True):
        name = f"S{number:06d}.npz"
        self.archive("spectra/"+name)
        if ack:
            self.health("archive", file=name, frames=2, valid_frames=2,
                        first_utc="2026-12-26T17:00:00.500Z",
                        last_utc="2026-12-26T17:00:01.500Z", events=events)

    def build(self, **kw):
        return oc.build_checkpoint(self.source, self.out, reserve_bytes=0, **kw)

    def copied(self, bundle):
        return bundle/"data"/self.source.name

    def snapshot(self):
        return {p.relative_to(self.source): p.read_bytes()
                for p in self.source.rglob("*") if p.is_file()}

    def assert_clean_failure(self, pattern, **kw):
        with self.assertRaisesRegex((ValueError, OSError), pattern):
            self.build(**kw)
        self.assertFalse(list(self.out.glob("*")))

    def test_exact_prefix_no_pending_files_or_reviews(self):
        initial_csv = (self.source/"events.csv").read_bytes()
        initial_health = (self.source/"health.jsonl").read_bytes()
        self.add_event(2, ack=False)
        self.add_spectrum(2, 2, ack=False)
        (self.source/"events"/".tmp").write_bytes(b"partial")
        (self.source/"review").mkdir()
        (self.source/"review"/"manual_review.csv").write_text("private review")
        with (self.source/"health.jsonl").open("ab") as f:
            f.write(b'{"type":"event_arch')
        before = self.snapshot()
        bundle = self.build()
        copy = self.copied(bundle)
        manifest = oc.verify_checkpoint(bundle)
        self.assertEqual(manifest["acknowledged_events"], 1)
        self.assertEqual(manifest["acknowledged_spectra"], 1)
        self.assertFalse(manifest["closed_session"])
        self.assertEqual((copy/"events.csv").read_bytes(), initial_csv)
        self.assertEqual((copy/"health.jsonl").read_bytes(), initial_health)
        self.assertEqual((copy/"session.json").read_bytes(), before[Path("session.json")])
        self.assertEqual((copy/"events/E000001.npz").read_bytes(), before[Path("events/E000001.npz")])
        self.assertEqual((copy/"spectra/S000001.npz").read_bytes(), before[Path("spectra/S000001.npz")])
        self.assertFalse((copy/"review").exists())
        self.assertFalse((copy/"events/E000002.npz").exists())
        self.assertFalse((copy/"spectra/S000002.npz").exists())
        self.assertEqual(self.snapshot(), before)
        report = build_report(bundle/"data", dt.date(2026,12,26))
        self.assertEqual(report["hourly"][17]["candidate_count"], 1)
        self.assertAlmostEqual(report["hourly"][17]["valid_s"], 2.)
        self.assertIsNone(report["hourly"][17]["candidates_per_valid_hour"])
        self.assertTrue(any("open observation checkpoint" in w for w in report["warnings"]))

    def test_concurrent_append_keeps_original_cut(self):
        original = oc.copy_archive
        appended = False

        def append(*args):
            nonlocal appended
            if not appended:
                appended = True
                self.add_event(2)
                self.add_spectrum(2,2)
            return original(*args)

        with patch.object(oc,"copy_archive",side_effect=append):
            first = self.build()
        second = self.build()
        self.assertNotEqual(first, second)
        self.assertEqual(oc.verify_checkpoint(first)["acknowledged_events"],1)
        self.assertEqual(oc.verify_checkpoint(second)["acknowledged_events"],2)
        self.assertEqual(oc.verify_checkpoint(first)["acknowledged_spectra"],1)

    def test_mutated_health_prefix_fails(self):
        original = oc.copy_archive

        def changed(*args):
            content = (self.source/"health.jsonl").read_bytes()
            (self.source/"health.jsonl").write_bytes(content.replace(b"17:00:00",b"17:00:01"))
            return original(*args)

        with patch.object(oc,"copy_archive",side_effect=changed):
            self.assert_clean_failure("prefix changed")

    def test_mutated_csv_prefix_fails(self):
        original = oc.copy_archive

        def changed(*args):
            path = self.source/"events.csv"
            path.write_bytes(path.read_bytes().replace(b"candidate",b"interrupt"))
            return original(*args)

        with patch.object(oc,"copy_archive",side_effect=changed):
            self.assert_clean_failure("prefix changed")

    def test_mutated_archive_fails(self):
        original = oc.copy_archive

        def changed(*args):
            result = original(*args)
            with args[0].open("ab") as f:
                f.write(b"changed")
            return result

        with patch.object(oc,"copy_archive",side_effect=changed):
            self.assert_clean_failure("inventory changed")

    def test_missing_acknowledged_archive_fails(self):
        (self.source/"spectra/S000001.npz").unlink()
        self.assert_clean_failure("S000001")

    def test_missing_acknowledged_row_fails(self):
        path = self.source/"events.csv"
        path.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
        self.assert_clean_failure("Missing acknowledged")

    def test_bad_path_fails(self):
        path = self.source/"events.csv"
        path.write_bytes(path.read_bytes().replace(b"events/E000001.npz",b"../E000001.npz"))
        self.assert_clean_failure("path mismatch")

    def test_duplicate_ack_fails(self):
        self.health("event_archive",event_id="E000001")
        self.assert_clean_failure("duplicate event")

    def test_out_of_order_spectral_ack_fails(self):
        self.add_spectrum(3,1)
        self.assert_clean_failure("spectral acknowledgement")

    def test_bad_counter_fails(self):
        self.add_spectrum(2,8)
        self.assert_clean_failure("counter differs")

    def test_terminal_and_error_rejected(self):
        for kind in ("stop","error","receiver_stop_failure"):
            with self.subTest(kind=kind):
                path = self.source/"health.jsonl"
                raw = path.read_bytes()
                self.health(kind)
                self.assert_clean_failure("non-terminal")
                path.write_bytes(raw)

    def test_corrupt_npz_fails(self):
        path = self.source/"spectra/S000001.npz"
        path.write_bytes(b"not an npz")
        with self.assertRaises(oc.zipfile.BadZipFile):
            self.build()
        self.assertFalse(list(self.out.glob("*")))

    def test_storage_and_output_isolation(self):
        self.assert_clean_failure("work budget",max_bytes=1)
        with patch.object(oc.shutil,"disk_usage",return_value=type("Disk",(),{"free":0})()):
            self.assert_clean_failure("free space")
        for path in (self.source/"derived",self.source.parent/"derived",self.root):
            with self.assertRaisesRegex(ValueError,"outside"):
                oc.build_checkpoint(self.source,path,reserve_bytes=0)

    def test_verifier_rejects_tampered_copy_and_inventory(self):
        first = self.build()
        path = self.copied(first)/"spectra/S000001.npz"
        raw = path.read_bytes()
        path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaisesRegex(ValueError,"checksum mismatch"):
            oc.verify_checkpoint(first)
        path.write_bytes(raw)
        (self.copied(first)/"events/E000002.npz").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError,"inventory mismatch"):
            oc.verify_checkpoint(first)

    def test_refuse_checkpoint_as_source(self):
        first = self.build()
        with self.assertRaisesRegex(ValueError,"not a checkpoint"):
            oc.build_checkpoint(self.copied(first),self.out,reserve_bytes=0)

    def test_linked_source_refused(self):
        path = self.source/"spectra/S000001.npz"
        other = self.root/"other.npz"
        path.rename(other)
        try:
            path.symlink_to(other)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assert_clean_failure("linked")

    def test_no_events_and_partial_csv_suffix(self):
        path = self.source/"health.jsonl"
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(lines[0])
        (self.source/"events/E000001.npz").unlink()
        csv_path = self.source/"events.csv"
        header = csv_path.read_bytes().splitlines(keepends=True)[0]
        csv_path.write_bytes(header+b"E000001,partial")
        self.add_spectrum(1,0)
        bundle = self.build()
        self.assertEqual(oc.verify_checkpoint(bundle)["acknowledged_events"],0)
        self.assertEqual((self.copied(bundle)/"events.csv").read_bytes(),header)

    def test_malformed_complete_health_line_fails(self):
        with (self.source/"health.jsonl").open("ab") as stream:
            stream.write(b'{"type":bad}\n')
        self.assert_clean_failure("Expecting value")

    def test_cli_create_and_verify(self):
        command = [sys.executable, str(Path(oc.__file__).resolve())]
        result = subprocess.run(command+["create","--session",str(self.source),
            "--output-root",str(self.out),"--reserve-mib","0"], capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        bundle, = self.out.iterdir()
        verified = subprocess.run(command+["verify","--bundle",str(bundle)],
                                  capture_output=True,text=True)
        self.assertEqual(verified.returncode,0,verified.stderr)
        self.assertEqual(json.loads(verified.stdout)["acknowledged_events"],1)

    def test_real_recorder_open_prefix(self):
        root = self.root/"synthetic"
        cfg = DEFAULTS.copy()
        cfg["min_free_gib"] = 0
        rec = Recorder(cfg,192000,root,True,async_writes=True)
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
        self.assertFalse(rec.hf.closed)
        with self.assertRaisesRegex(ValueError,"allow-simulation"):
            oc.build_checkpoint(rec.path,self.out,reserve_bytes=0)
        bundle = oc.build_checkpoint(rec.path,self.out,allow_simulation=True,reserve_bytes=0)
        m = oc.verify_checkpoint(bundle)
        self.assertTrue(m["simulation"])
        self.assertEqual(m["acknowledged_spectra"],1)
        self.assertEqual(m["acknowledged_events"],1)
        self.assertFalse(m["closed_session"])


if __name__ == "__main__":
    unittest.main()
