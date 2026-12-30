import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import morphology_components as mc
import morphology_features as mf


class ComponentGraphTests(unittest.TestCase):
    def make(self,n=12,bins=101):
        return np.zeros((n,bins),dtype=np.float32),np.zeros(bins,dtype=np.float32),np.arange(bins)*11.71875

    def analyze(self,e,b,f,k=50):
        return mc.support_regions(e,b,f,k,.02)

    def test_isolated_transient(self):
        e,b,f=self.make()
        e[3:7,50]=20
        s,rs=self.analyze(e,b,f)
        self.assertEqual(s["reported_regions"],1)
        self.assertEqual(s["reported_overlap_frames"],0)
        r,=rs
        self.assertEqual((r["start_offset_s"],r["end_offset_s"],r["support_frames"]),(.06,.14,4))
        self.assertEqual(r["original_peak_near_fraction"],1)
        self.assertEqual(r["frame_peak_contrast_median_db"],20)
        self.assertEqual(r["frame_peak_within_3db_of_median_fraction"],1)
        self.assertFalse(r["start_censored"])
        self.assertFalse(r["end_censored"])

    def test_superposed_tone_and_transient(self):
        e,b,f=self.make(100)
        e[:,20:22]=20
        e[33:39,80]=26
        s,rs=self.analyze(e,b,f,20)
        self.assertEqual(s["reported_regions"],2)
        self.assertEqual(s["reported_overlap_frames"],6)
        self.assertEqual(s["max_simultaneous_reported_regions"],2)
        self.assertEqual([r["support_frames"] for r in rs],[100,6])
        self.assertEqual([r["original_peak_near_frames"] for r in rs],[100,0])
        self.assertEqual([r["peak_frequency_hz"] for r in rs],[f[20],f[80]])
        self.assertEqual(rs[0]["branch_nodes"],0)
        self.assertTrue(rs[0]["start_censored"] and rs[0]["end_censored"])

    def test_no_bridge_over_empty_frame(self):
        e,b,f=self.make()
        e[1:4,50]=20
        e[5:8,50]=20
        s,rs=self.analyze(e,b,f)
        self.assertEqual([r["support_frames"] for r in rs],[3,3])
        self.assertEqual(s["reported_overlap_frames"],0)

    def test_unambiguous_sweep(self):
        e,b,f=self.make(8)
        for i in range(len(e)):
            e[i,30+4*i]=20
        s,rs=self.analyze(e,b,f)
        r,=rs
        self.assertEqual(r["support_frames"],8)
        self.assertEqual(r["min_run_peak_hz"],f[30])
        self.assertEqual(r["max_run_peak_hz"],f[58])
        self.assertEqual(r["branch_nodes"],0)

    def test_links_outside_bound_not_joined(self):
        e,b,f=self.make(6)
        e[:3,50]=20
        e[3:,55]=20
        s,rs=self.analyze(e,b,f)
        self.assertEqual(s["reported_regions"],2)

    def test_branch_retained_as_one_ambiguous_region(self):
        e,b,f=self.make(6)
        e[:3,50]=20
        e[3:,47]=22
        e[3:,53]=20
        s,rs=self.analyze(e,b,f)
        r,=rs
        self.assertEqual(r["support_frames"],6)
        self.assertEqual(r["branch_nodes"],1)
        self.assertEqual(r["multi_run_frames"],3)
        self.assertEqual(r["max_runs_per_frame"],2)
        self.assertEqual(s["ambiguous_reported_regions"],1)
        self.assertEqual(s["reported_overlap_frames"],0)  # unresolved not split

    def test_merge_retained_as_one_ambiguous_region(self):
        e,b,f=self.make(6)
        e[:3,47]=20
        e[:3,53]=20
        e[3:,50]=20
        s,rs=self.analyze(e,b,f)
        self.assertEqual(len(rs),1)
        self.assertEqual(rs[0]["branch_nodes"],1)
        self.assertEqual(rs[0]["multi_run_frames"],3)

    def test_adjacent_bins_single_run(self):
        e,b,f=self.make()
        e[:,49:52]=20
        s,rs=self.analyze(e,b,f)
        r,=rs
        self.assertEqual(r["run_nodes"],12)
        self.assertEqual(r["min_supported_hz"],f[49])
        self.assertEqual(r["max_supported_hz"],f[51])
        self.assertEqual(r["peak_frequency_hz"],f[49])  # lower bin tie

    def test_same_cell_dual_cutoff(self):
        e,b,f=self.make()
        e[:,50]=9
        b[50]=7
        e[:,51]=7
        b[51]=0
        s,rs=self.analyze(e,b,f)
        self.assertEqual(s["total_regions"],0)
        self.assertEqual(rs,[])

    def test_steady_context_cancels(self):
        e,b,f=self.make()
        e[:,50]=20
        b[50]=20
        s,rs=self.analyze(e,b,f)
        self.assertEqual(s["supported_run_nodes"],0)
        self.assertEqual(rs,[])

    def test_single_frame_retained_in_counts_not_table(self):
        e,b,f=self.make()
        e[1,10]=22
        e[2:4,80]=22
        s,rs=self.analyze(e,b,f)
        self.assertEqual((s["total_regions"],s["single_frame_regions"],s["reported_regions"]),(2,1,1))
        self.assertEqual(rs[0]["region_id"],"R000001")

    def test_band_edge_and_censoring(self):
        e,b,f=self.make()
        e[-2:,0]=25
        s,rs=self.analyze(e,b,f)
        r,=rs
        self.assertTrue(r["band_edge"] and r["end_censored"])
        self.assertFalse(r["start_censored"])

    def test_graph_limit_no_partial_output(self):
        e,b,f=self.make()
        e[:,20]=20
        with patch.dict(mc.PARAMETERS,maximum_run_nodes=3):
            s,rs=self.analyze(e,b,f)
        self.assertEqual(s,{"component_status":"resource_limit"})
        self.assertEqual(rs,[])

    def test_stable_region_order_and_frequency_translation(self):
        e,b,f=self.make()
        e[0:4,20]=20
        e[0:4,80]=20
        s,a=self.analyze(e,b,f)
        t,c=self.analyze(e,b,f+1000)
        self.assertEqual(s,t)
        self.assertEqual([r["region_id"] for r in a],["R000001","R000002"])
        self.assertEqual([r["peak_frequency_hz"]+1000 for r in a],[r["peak_frequency_hz"] for r in c])


class ComponentIntegrationTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.session=self.root/"source"
        (self.session/"spectra").mkdir(parents=True)
        self.output=self.root/"output"
        self.hop=1024/48000
        self.bin_hz=11.71875
        self.axis=np.arange(-50,51)*self.bin_hz
        self.n=20
        self.start=1800000000.123
        self.side=int(mf.PARAMETERS["context_s"]/self.hop)
        self.guard=int(np.ceil(mf.PARAMETERS["guard_s"]/self.hop))
        self.offset=self.side+self.guard
        self.meta=dict(version="1.2.0-dev",hop_s=self.hop,bin_hz=self.bin_hz)
        (self.session/"session.json").write_text(json.dumps(self.meta),encoding="utf-8")
        self.fixture()

    def fixture(self,quality="candidate",bad_event=False,missing_context=False):
        if quality=="review_long":
            self.n=714
        indices=np.arange(-self.offset,self.n+self.offset)
        t=self.start+(indices+.5)*self.hop
        n=len(t)
        def utc(timestamp):
            return dt.datetime.fromtimestamp(timestamp,dt.timezone.utc).isoformat(timespec="milliseconds")
        row=dict(id="E000001",utc_start=utc(self.start),utc_end=utc(self.start+self.n*self.hop),
                 duration_s=str(self.n*self.hop),doppler_peak_hz="0",segment="0",
                 quality=quality,spectrogram="events/E000001.npz")
        with (self.session/"events.csv").open("w",newline="",encoding="utf-8") as file:
            writer=csv.DictWriter(file,list(row))
            writer.writeheader()
            writer.writerow(row)
        p=np.full((n,len(self.axis)),-1000,dtype=np.int16)
        p[self.offset:self.offset+self.n,50]=-800
        p[self.offset+5:self.offset+9,80]=-730
        valid=np.ones(n,dtype=bool)
        if bad_event:
            valid[self.offset]=False
        if missing_context:
            valid[:self.side]=False
        bundle=dict(utc_unix=t,doppler_axis_hz=self.axis,power_db_x10=p,
                    noise_dbfs=np.full(n,-100.,dtype=np.float32),valid=valid,
                    broadband=np.zeros(n,dtype=bool),segment=np.zeros(n,dtype=int))
        # Deliberately split through the event: links continue across files.
        for i,sl in enumerate((slice(None,self.offset+7),slice(self.offset+7,None)),1):
            np.savez_compressed(self.session/"spectra"/f"S{i:06d}.npz",
                              **{k:v if k=="doppler_axis_hz" else v[sl] for k,v in bundle.items()})

    def read_rows(self,name):
        return list(csv.DictReader((self.output/name).read_text(encoding="utf-8").splitlines()))

    def test_full_workflow_and_provenance(self):
        source_before={p:p.read_bytes() for p in self.session.rglob("*") if p.is_file()}
        m=mc.run(self.session,self.output,event_ids=["E000001"])
        candidate,=self.read_rows("component_candidates.csv")
        rs=self.read_rows("component_regions.csv")
        self.assertEqual(candidate["feature_status"],"ok")
        self.assertEqual(candidate["component_status"],"ok")
        self.assertEqual(candidate["reported_regions"],"2")
        self.assertEqual(candidate["reported_overlap_frames"],"4")
        self.assertEqual([int(x["support_frames"]) for x in rs],[20,4])
        self.assertEqual(m["candidate_count"],1)
        self.assertEqual(m["reported_region_count"],2)
        self.assertEqual(m["quality_gate_schema_version"],mf.SCHEMA_VERSION)
        self.assertEqual({name:hashlib.sha256((self.output/name).read_bytes()).hexdigest()
                          for name in m["output_sha256"]},m["output_sha256"])
        self.assertEqual({p:p.read_bytes() for p in source_before},source_before)
        self.assertTrue((self.output/"quality_gate_manifest.json").is_file())

    def test_long_flag_default_withheld(self):
        self.fixture(quality="review_long")
        m=mc.run(self.session,self.output)
        r,=self.read_rows("component_candidates.csv")
        self.assertEqual(r["feature_status"],"flagged_live_event")
        self.assertEqual(r["component_status"],"not_evaluated")
        self.assertEqual(self.read_rows("component_regions.csv"),[])

    def test_long_opt_in_keeps_original_flag(self):
        self.fixture(quality="review_long")
        m=mc.run(self.session,self.output,include_review_long=True)
        r,=self.read_rows("component_candidates.csv")
        self.assertEqual(r["quality"],"review_long")
        self.assertEqual(r["component_status"],"ok")
        self.assertEqual(m["reported_region_count"],2)

    def test_bad_event_not_measured(self):
        self.fixture(bad_event=True)
        mc.run(self.session,self.output)
        r,=self.read_rows("component_candidates.csv")
        self.assertEqual(r["feature_status"],"incomplete_event")
        self.assertEqual(r["component_status"],"not_evaluated")
        self.assertEqual(self.read_rows("component_regions.csv"),[])

    def test_missing_context_not_measured(self):
        self.fixture(missing_context=True)
        mc.run(self.session,self.output)
        r,=self.read_rows("component_candidates.csv")
        self.assertEqual(r["feature_status"],"insufficient_context")
        self.assertEqual(r["component_status"],"not_evaluated")

    def test_output_must_be_separate(self):
        with self.assertRaises(ValueError):
            mc.run(self.session,self.session/"output")
        self.assertFalse((self.session/"output").exists())

    def test_session_output_limit_is_fail_closed(self):
        with patch.dict(mc.PARAMETERS,maximum_output_regions=1):
            with self.assertRaisesRegex(ValueError,"session region output limit"):
                mc.run(self.session,self.output)
        self.assertFalse(self.output.exists())

    def test_changed_source_after_gate_fails(self):
        original_run=mf.run
        def changed(*args):
            result=original_run(*args)
            p=self.session/"spectra"/"S000001.npz"
            p.write_bytes(p.read_bytes()+b"changed")
            return result
        with patch.object(mf,"run",side_effect=changed):
            with self.assertRaisesRegex(ValueError,"source archive changed|source digest changed"):
                mc.run(self.session,self.output)
        self.assertFalse(self.output.exists())

    def test_no_partial_region_output_at_limit(self):
        with patch.dict(mc.PARAMETERS,maximum_run_nodes=2):
            mc.run(self.session,self.output)
        r,=self.read_rows("component_candidates.csv")
        self.assertEqual(r["component_status"],"resource_limit")
        self.assertEqual(r["reported_regions"],"")
        self.assertEqual(self.read_rows("component_regions.csv"),[])


if __name__=="__main__":
    unittest.main()
