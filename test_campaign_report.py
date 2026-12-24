import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import campaign_report as cr
import classify_v2 as v2
from test_classify_v2 import fixture
from observation import iso_timestamp


class CampaignTests(unittest.TestCase):
    def make_session(self, root, name="20270115T075950Z_abcdef"):
        p=root/name
        (p/"events").mkdir(parents=True)
        (p/"spectra").mkdir()
        row, arrays, event, hop, spacing=fixture()
        np.savez_compressed(p/"events/E000001.npz",**event)
        np.savez_compressed(p/"spectra/S000001.npz",**arrays)
        meta=dict(version="1.1.1",simulation=False,hop_s=hop,bin_hz=spacing,
                  config={"threshold_db":13},sample_rate=192000,fft_size=16384,window="Hann",
                  source={"type":"airspyhf","firmware":"test","controls":{"agc":0}})
        (p/"session.json").write_text(json.dumps(meta))
        (p/"events.csv").write_bytes(v2.table_bytes([row],list(row)))
        t=arrays["utc_unix"]
        records=[dict(type="start",utc=iso_timestamp(t[0])),
                 dict(type="archive",utc=iso_timestamp(t[-1]+1),file="S000001.npz",
                      first_utc=iso_timestamp(t[0]),last_utc=iso_timestamp(t[-1]),
                      frames=len(t),valid_frames=len(t),broadband_frames=0,valid_seconds=len(t)*hop),
                 dict(type="stop",utc=iso_timestamp(t[-1]+2),events=1)]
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
