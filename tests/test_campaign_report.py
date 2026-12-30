import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import campaign_report as cr
import classify_v2 as v2
from tests.test_classify_v2 import fixture
from observation import iso_timestamp


class CampaignTests(unittest.TestCase):
    def make_session(self, root, name="20270115T075950Z_abcdef", offset=0, asynchronous=False, empty=False):
        p=root.resolve()/name
        (p/"events").mkdir(parents=True)
        (p/"spectra").mkdir()
        row, arrays, event, hop, spacing=fixture()
        for data in (arrays, event):
            data["utc_unix"] = data["utc_unix"] + offset
        for key in ("utc_start", "utc_end"):
            row[key] = iso_timestamp(cr.stamp(row[key])+offset)
        if not empty:
            np.savez_compressed(p/"events/E000001.npz",**event)
        np.savez_compressed(p/"spectra/S000001.npz",**arrays)
        meta=dict(version="1.1.1",simulation=False,hop_s=hop,bin_hz=spacing,
                  config={"threshold_db":13,"min_hits":2},sample_rate=192000,fft_size=16384,window="Hann",
                  source={"type":"airspyhf","firmware":"test","controls":{"agc":0}})
        if asynchronous:
            meta.update(version="1.2.0-dev", archive_writer=dict(
                schema_version=1, mode="async_experimental", max_jobs=8, max_bytes=33554432))
        (p/"session.json").write_text(json.dumps(meta))
        (p/"events.csv").write_bytes(v2.table_bytes([] if empty else [row],list(row)))
        t=arrays["utc_unix"]
        records=[dict(type="start",utc=iso_timestamp(t[0])),
                 dict(type="archive",utc=iso_timestamp(t[-1]+1),file="S000001.npz",
                      first_utc=iso_timestamp(t[0]),last_utc=iso_timestamp(t[-1]),
                      frames=len(t),valid_frames=len(t),broadband_frames=0,valid_seconds=len(t)*hop),
                 dict(type="stop",utc=iso_timestamp(t[-1]+2),events=0 if empty else 1)]
        if asynchronous:
            n = 1 if empty else 2
            if not empty:
                records.insert(-1,dict(type="event_archive",event_id="E000001",utc=iso_timestamp(t[-1]+1)))
            records[-1].update(reason="requested", internal_discarded_samples=0,
                pending_samples_discarded_at_shutdown=0, async_archive=dict(
                writer=dict(state="closed",max_jobs=8,max_bytes=33554432,accepted=n,completed=n,
                    failed=0,cancelled=0,rejected_capacity=0,rejected_state=0,queued=0,in_flight=0,
                    pending_bytes=0,peak_jobs=1,peak_bytes=1000,active_sequence=None,
                    active_target=None,active_bytes=0,last_completed_sequence=n,
                    cancelled_sequence_range=None,failure=None),
                metadata_limit=8,indexed=n,indexed_events=n-1,indexed_spectra=1,
                pending_metadata=[],unindexed_completed=0,rejected=None,metadata_failure=None,
                buffered_spectral_frames=0,buffered_event_frames=0,pending_hit_frames=1))
        (p/"health.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
        return p

    def test_end_to_end_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=self.make_session(root); out=root/"report"
            before={x:x.read_bytes() for x in p.rglob("*") if x.is_file()}
            total=cr.run([p],out)
            self.assertEqual(total["candidate_count"],1)
            self.assertAlmostEqual(total["valid_s"],20.04,places=4)
            self.assertEqual(sum(total[label] for label in cr.LABELS),1)
            self.assertEqual({x:x.read_bytes() for x in before},before)
            self.assertTrue((out/"manifest.json").is_file())
            self.assertTrue((out/"campaign_activity.png").is_file())
            with self.assertRaises(ValueError):cr.run([p],out)

    def test_async_and_sync_same_fixture_science_and_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=self.make_session(root,"sync")
            q=self.make_session(root,"async",asynchronous=True)
            out1,out2=root/"report1",root/"report2"
            before={x:x.read_bytes() for x in q.rglob("*") if x.is_file()}
            self.assertEqual(cr.run([p],out1),cr.run([q],out2))
            self.assertEqual((out1/"hourly.csv").read_bytes(),(out2/"hourly.csv").read_bytes())
            self.assertEqual((out1/"daily.csv").read_bytes(),(out2/"daily.csv").read_bytes())
            import csv
            with (out1/"candidates.csv").open(newline="") as a, (out2/"candidates.csv").open(newline="") as b:
                left,right=next(csv.DictReader(a)),next(csv.DictReader(b))
                left.pop("session_id");right.pop("session_id")
                self.assertEqual(left,right)
            m=json.loads((out2/"manifest.json").read_text())
            self.assertEqual(m["detector_version"],"1.2.0-dev")
            self.assertEqual(m["schema_version"],2)
            v=json.loads((out2/"classifiers/async/v03/manifest.json").read_text())
            self.assertEqual(v["detector_version"],"1.2.0-dev")
            self.assertEqual(v["code_sha256"],cr.FROZEN)
            self.assertEqual({x:x.read_bytes() for x in before},before)

    def test_mixed_versions_separate_even_within_same_hour(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=self.make_session(root,"sync")
            q=self.make_session(root,"async",offset=30,asynchronous=True)
            out=root/"report"
            totals=cr.run([q,p],out)
            m=json.loads((out/"manifest.json").read_text())
            self.assertEqual(set(totals),cr.SUPPORTED)
            self.assertNotIn("totals",m)
            self.assertFalse((out/"hourly.csv").exists())
            for version in cr.SUPPORTED:
                self.assertEqual(totals[version]["candidate_count"],1)
                self.assertAlmostEqual(totals[version]["valid_s"],20.04,places=4)
                self.assertEqual(m["strata"][version]["manifest_sha256"],
                                 cr.sha(out/version/"manifest.json"))

    def test_async_empty_candidates(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=self.make_session(root,asynchronous=True,empty=True)
            t=cr.run([p],root/"out")
            self.assertEqual(t["candidate_count"],0)
            self.assertAlmostEqual(t["valid_s"],20.04,places=4)

    def test_async_failed_or_inconsistent_accounting(self):
        cases=[
            ("reason","error"),("internal_discarded_samples",2048),
            ("pending_samples_discarded_at_shutdown",2048),("events",True),
            ("async_archive",None),
            ("async_archive.indexed",1),("async_archive.indexed_events",0),
            ("async_archive.indexed_spectra",0),("async_archive.metadata_limit",7),
            ("async_archive.pending_metadata",[{}]),("async_archive.unindexed_completed",1),
            ("async_archive.rejected",{}),("async_archive.metadata_failure",{}),
            ("async_archive.buffered_spectral_frames",1),("async_archive.buffered_event_frames",1),
            ("async_archive.pending_hit_frames",2),("async_archive.writer.state","failed"),
            ("async_archive.writer.accepted",3),("async_archive.writer.completed",1),
            ("async_archive.writer.failed",1),("async_archive.writer.cancelled",1),
            ("async_archive.writer.rejected_capacity",1),("async_archive.writer.rejected_state",1),
            ("async_archive.writer.queued",1),("async_archive.writer.in_flight",1),
            ("async_archive.writer.pending_bytes",1),("async_archive.writer.failure",{}),
            ("async_archive.writer.last_completed_sequence",1),
            ("async_archive.writer.max_bytes",123),("async_archive.writer.peak_jobs",9),
            ("async_archive.writer.peak_bytes",33554433),("async_archive.writer.active_target","x"),
            ("async_archive.writer.active_bytes",1)]
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d),asynchronous=True)
            log=p/"health.jsonl";original=log.read_text()
            for field,value in cases:
                with self.subTest(field=field):
                    records=[json.loads(line) for line in original.splitlines()]
                    obj=records[-1]
                    *parents,key=field.split(".")
                    for parent in parents:obj=obj[parent]
                    obj[key]=value
                    log.write_text("".join(json.dumps(r)+"\n" for r in records))
                    with self.assertRaises(ValueError):cr.inspect_session(p)
            log.write_text(original)
            self.assertEqual(len(cr.inspect_session(p)["events"]),1)

    def test_async_missing_or_duplicate_event_ack(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d),asynchronous=True)
            log=p/"health.jsonl";rows=log.read_text().splitlines()
            for changed in (rows[:2]+rows[3:],rows[:3]+[rows[2]]+rows[3:]):
                log.write_text("\n".join(changed)+"\n")
                with self.assertRaisesRegex(ValueError,"acknowledgement"):cr.inspect_session(p)

    def test_async_temporary_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d),asynchronous=True)
            (p/"spectra/.S000002.tmp").write_bytes(b"partial")
            with self.assertRaisesRegex(ValueError,"artifact"):cr.inspect_session(p)

    def test_mixed_versions_overlap_and_settings_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=self.make_session(root,"sync")
            q=self.make_session(root,"async",asynchronous=True)
            with self.assertRaisesRegex(ValueError,"Overlapping"):cr.run([p,q],root/"out")
            f=q/"session.json";m=json.loads(f.read_text());m["config"]["threshold_db"]=14
            f.write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,"configuration"):cr.run([p,q],root/"out")

    def test_async_wrong_schema_and_spoofed_sync_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d),asynchronous=True)
            f=p/"session.json";m=json.loads(f.read_text())
            for version,mode in (("1.2.0-dev",2),("1.1.1",1),("1.2.0",1)):
                m["version"]=version;m["archive_writer"]["schema_version"]=mode
                f.write_text(json.dumps(m))
                with self.assertRaises(ValueError):cr.inspect_session(p)

    def test_incomplete_or_active_input_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d))
            log=p/"health.jsonl"
            log.write_text("\n".join(log.read_text().splitlines()[:-1])+"\n")
            with self.assertRaises(ValueError):cr.inspect_session(p)

    def test_missing_archive_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d))
            (p/"spectra/S000001.npz").unlink()
            with self.assertRaises(ValueError):cr.inspect_session(p)

    def test_duplicate_and_overlapping_sessions_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=self.make_session(root);q=self.make_session(root,"other")
            with self.assertRaises(ValueError):cr.run([p,p],root/"out")
            with self.assertRaisesRegex(ValueError,"Overlapping"):cr.run([p,q],root/"out")

    def test_differing_config_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=self.make_session(root);q=self.make_session(root,"other")
            f=q/"session.json";m=json.loads(f.read_text());m["config"]["threshold_db"]=14;f.write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,"configuration"):cr.run([p,q],root/"out")

    def test_midnight_and_empty_hours(self):
        day=86400*20000
        intervals=[(day-1800,day+3600,True,False,"a"),(day+7200,day+9900,True,False,"b")]
        candidates=[dict(utc_start=iso_timestamp(day+1),quality="candidate",v3_suggestion="meteor_like")]
        hours,days=cr.aggregate(intervals,candidates)
        self.assertEqual(len(hours),4)
        self.assertEqual([x["valid_s"] for x in hours],[1800,3600,0,2700])
        self.assertEqual([x["coverage_45min"] for x in hours],[False,True,False,True])
        self.assertEqual([x["candidates_per_valid_hour"] for x in hours],[None,1,None,0])
        self.assertEqual([x["candidate_count"] for x in days],[0,1])

    def test_destination_inside_copy_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.make_session(Path(d))
            with self.assertRaises(ValueError):cr.run([p],p/"out")


if __name__=="__main__":
    unittest.main()
