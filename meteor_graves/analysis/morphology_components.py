#!/usr/bin/env python3
"""Experimental offline time-frequency support regions; no source classification."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import datetime as dt
from functools import lru_cache
import io
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

import morphology_features as mf
from classify import event_rows, read_small, sha
from classify_context import archive_arrays, archive_header
from observation import reject_nonfinite

VERSION = "0.1.0"
SCHEMA_VERSION = 1
PARAMETERS = {
    "max_step_bins": 4,
    "minimum_report_frames": 2,
    "maximum_run_nodes": 100_000,
    "maximum_output_regions": 250_000,
    "plateau_margin_db": 3.0,
}
CANDIDATE_FIELDS = mf.IDENTITY + [
    "feature_status", "component_status", "archive_paths",
    "expected_event_frames", "event_clean_frames", "pre_coverage", "post_coverage",
    "supported_run_nodes", "total_regions", "single_frame_regions",
    "reported_regions", "ambiguous_reported_regions",
    "reported_overlap_frames", "reported_overlap_fraction",
    "max_simultaneous_reported_regions",
]
REGION_FIELDS = ["session_id", "id", "region_id", "start_offset_s", "end_offset_s",
    "support_frames", "support_fraction", "run_nodes", "branch_nodes",
    "multi_run_frames", "max_runs_per_frame", "start_censored", "end_censored",
    "band_edge", "original_peak_near_frames", "original_peak_near_fraction",
    "min_supported_hz", "max_supported_hz", "peak_frequency_hz",
    "min_run_peak_hz", "max_run_peak_hz", "peak_contrast_db",
    "frame_peak_contrast_median_db", "frame_peak_contrast_iqr_db",
    "frame_peak_within_3db_of_median_fraction"]


@dataclass(slots=True)
class Node:
    frame: int
    lo: int
    hi: int  # exclusive
    peak: int
    strength: float
    parent: int
    rank: int = 0
    backward: int = 0
    forward: int = 0


def support_regions(event, background, axis, k, hop):
    """Return descriptive connected regions of the full clean event band.

    Each contiguous supported bin run is a graph node. Every admissible
    consecutive-frame link is retained. Connected regions may contain
    branches/crossings and are not independent physical sources.
    """
    n, bins = event.shape
    cfg = PARAMETERS
    require = (n > 0 and bins == len(axis) == len(background) and hop > 0
               and 0 <= k < bins)
    if not require:
        raise ValueError("invalid aligned event")
    nodes = []

    def root(i):
        while nodes[i].parent != i:
            nodes[i].parent = nodes[nodes[i].parent].parent
            i = nodes[i].parent
        return i

    def union(a, b):
        a,b = root(a),root(b)
        if a == b:
            return
        if nodes[a].rank < nodes[b].rank:
            a,b = b,a
        nodes[b].parent = a
        if nodes[a].rank == nodes[b].rank:
            nodes[a].rank += 1

    prev = []
    for frame, raw in enumerate(event):
        contrast = raw-background
        mask = (raw >= mf.PARAMETERS["strong_excess_db"]) & (contrast >= mf.PARAMETERS["contrast_db"])
        bounds = np.flatnonzero(np.diff(np.r_[False,mask,False]))
        starts = [nodes[i].peak for i in prev]
        current = []
        for lo,hi in zip(bounds[::2],bounds[1::2]):
            if len(nodes) == cfg["maximum_run_nodes"]:
                return {"component_status":"resource_limit"}, []
            peak = int(lo)+int(np.argmax(contrast[lo:hi]))
            i = len(nodes)
            nodes.append(Node(frame,int(lo),int(hi),peak,float(contrast[peak]),i))
            current.append(i)
            left = bisect_left(starts,peak-cfg["max_step_bins"])
            right = bisect_right(starts,peak+cfg["max_step_bins"])
            nodes[i].backward = right-left
            for j in prev[left:right]:
                nodes[j].forward += 1
                union(i,j)
        prev = current  # no link across even one empty frame

    groups = defaultdict(list)
    for i,node in enumerate(nodes):
        groups[root(i)].append(node)
    # Nodes were created in chronological frame/bin order; IDs are stable.
    ordered = sorted(groups.values(),key=lambda g:(g[0].frame,g[0].lo))
    rows = []
    overlap = np.zeros(n,dtype=np.int32)
    singles = 0
    for region in ordered:
        first,last = region[0].frame,region[-1].frame
        support = last-first+1
        if support < cfg["minimum_report_frames"]:
            singles += 1
            continue
        per_frame = defaultdict(list)
        for node in region:
            per_frame[node.frame].append(node)
        if len(per_frame) != support:
            raise RuntimeError("non-consecutive graph support")
        overlap[first:last+1] += 1
        strengths = np.array([max(node.strength for node in ns) for ns in per_frame.values()])
        median = float(np.median(strengths))
        q25,q75 = np.percentile(strengths,[25,75])
        peak_node = max(region,key=lambda node:node.strength)  # deterministic first tie
        near = sum(any(abs(node.peak-k)<=mf.PARAMETERS["near_bins"] for node in ns)
                   for ns in per_frame.values())
        rows.append(dict(region_id=f"R{len(rows)+1:06d}",
            start_offset_s=first*hop,end_offset_s=(last+1)*hop,
            support_frames=support,support_fraction=support/n,run_nodes=len(region),
            branch_nodes=sum(node.backward>1 or node.forward>1 for node in region),
            multi_run_frames=sum(len(ns)>1 for ns in per_frame.values()),
            max_runs_per_frame=max(map(len,per_frame.values())),
            start_censored=first==0,end_censored=last==n-1,
            band_edge=any(node.lo==0 or node.hi==bins for node in region),
            original_peak_near_frames=near,original_peak_near_fraction=near/support,
            min_supported_hz=float(axis[min(node.lo for node in region)]),
            max_supported_hz=float(axis[max(node.hi for node in region)-1]),
            peak_frequency_hz=float(axis[peak_node.peak]),
            min_run_peak_hz=float(axis[min(node.peak for node in region)]),
            max_run_peak_hz=float(axis[max(node.peak for node in region)]),
            peak_contrast_db=peak_node.strength,frame_peak_contrast_median_db=median,
            frame_peak_contrast_iqr_db=float(q75-q25),
            frame_peak_within_3db_of_median_fraction=float((abs(strengths-median)<=cfg["plateau_margin_db"]).mean())))
    coexistence = int((overlap>=2).sum())
    return dict(component_status="ok",supported_run_nodes=len(nodes),
                total_regions=len(ordered),single_frame_regions=singles,
                reported_regions=len(rows),
                ambiguous_reported_regions=sum(r["branch_nodes"]>0 or r["multi_run_frames"]>0 for r in rows),
                reported_overlap_frames=coexistence,reported_overlap_fraction=coexistence/n,
                max_simultaneous_reported_regions=int(overlap.max())), rows


def aligned_event(row, grid, hop, arrays, gate):
    """Recreate only the clean regions evaluated by the immutable quality gate.

    This independent reader rechecks axes, slots and coverage; it never
    changes the phase 2b measurement definitions or bridges missing data.
    """
    start,n,side,guard,peak,seg = grid
    count=n+2*(side+guard)
    offset=side+guard
    requested=np.ones(count,dtype=bool)
    requested[side:offset]=False
    requested[offset+n:offset+n+guard]=False
    clean=np.zeros(count,dtype=bool)
    seen=clean.copy()
    axis=matrix=None
    for a in arrays:
        t,f=a["utc_unix"],a["doppler_axis_hz"]
        rel=(t-(start+hop/2))/hop+offset
        positions=np.flatnonzero((rel>=-.5)&(rel<count-.5))
        slots=np.rint(rel[positions]).astype(int)
        positions,slots=positions[requested[slots]],slots[requested[slots]]
        if not len(slots):
            continue
        if axis is None:
            axis=f
            if count*len(f)*4>mf.PARAMETERS["maximum_window_bytes"]:
                raise ValueError("aligned window too large")
            matrix=np.empty((count,len(f)),dtype=np.float32)
        if (not np.array_equal(axis,f) or np.any(abs(rel[positions]-slots)*hop>min(.002,hop/4))
                or seen[slots].any() or len(set(slots))!=len(slots)):
            raise ValueError("aligned window conflicts with quality gate")
        seen[slots]=True
        R=a["power_db_x10"][positions].astype(np.float32)/10-a["noise_dbfs"][positions,None]
        if not np.isfinite(R).all():
            raise ValueError("nonfinite spectral excess")
        good=(a["valid"][positions]&~a["broadband"][positions]&(a["segment"][positions]==seg)
              &((R>=mf.PARAMETERS["strong_excess_db"]).mean(axis=1)<mf.PARAMETERS["broad_fraction"]))
        clean[slots[good]]=True
        matrix[slots[good]]=R[good]
    if axis is None:
        raise ValueError("quality gate lacks aligned spectra")
    pre=matrix[:side][clean[:side]]
    event=matrix[offset:offset+n]
    post=matrix[offset+n+guard:][clean[offset+n+guard:]]
    if (not clean[offset:offset+n].all() or len(pre)!=int(gate["pre_clean_frames"])
            or len(post)!=int(gate["post_clean_frames"])
            or len(pre)/side<mf.PARAMETERS["minimum_side_coverage"]
            or len(post)/side<mf.PARAMETERS["minimum_side_coverage"]):
        raise ValueError("coverage differs from quality gate")
    k=int(np.argmin(abs(axis-peak)))
    near=mf.PARAMETERS["near_bins"]
    if abs(axis[k]-peak)>.02 or not near<=k<len(axis)-near:
        raise ValueError("peak differs from quality gate")
    B=np.maximum(np.median(pre,axis=0),np.median(post,axis=0))
    local=slice(k-near,k+near+1)
    raw=event[:,local]
    contrast=raw-B[local]
    dual=((raw>=mf.PARAMETERS["strong_excess_db"])&(contrast>=mf.PARAMETERS["contrast_db"])).any(axis=1).mean()
    if (not np.isclose(dual,float(gate["event_dual_near_occupancy"]),rtol=0,atol=1e-12)
            or not np.isclose(np.median(contrast.max(axis=1)),float(gate["event_near_contrast_median_db"]),rtol=0,atol=1e-6)):
        raise ValueError("numerical agreement with quality gate failed")
    return event,B,axis,k


def csv_bytes(fields,rows):
    buffer=io.StringIO(newline="")
    writer=csv.DictWriter(buffer,fields,lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def run(session,output,allow_simulation=False,event_ids=None,include_review_long=False):
    """Run on a stable copy; original candidate gate and source bytes retained."""
    session,output=Path(session).resolve(),Path(output).resolve()
    if (not session.is_dir() or output.exists() or output==session
            or session in output.parents or output in session.parents):
        raise ValueError("require existing source and fresh separate output directory")
    # Call the exact existing extractor, not an independently relaxed gate.
    # Its temporary output is retained as provenance in the final package.
    with tempfile.TemporaryDirectory(prefix="morphology-components-") as tmp:
        gated=Path(tmp)/"gate"
        gate_manifest=mf.run(session,gated,allow_simulation,event_ids,include_review_long)
        gate_data=(gated/"morphology_features.csv").read_bytes()
        gate_json=(gated/"manifest.json").read_bytes()
        if sha(gate_data)!=gate_manifest["output_sha256"]["morphology_features.csv"]:
            raise ValueError("quality-gate output digest mismatch")
    meta_raw,events_raw=(read_small(session/n) for n in ("session.json","events.csv"))
    if {"session.json":sha(meta_raw),"events.csv":sha(events_raw)}!=gate_manifest["input_sha256"]:
        raise ValueError("source changed after quality gate")
    meta=json.loads(meta_raw,parse_constant=reject_nonfinite)
    hop,spacing=float(meta["hop_s"]),float(meta["bin_hz"])
    original={r["id"]:r for r in event_rows(events_raw)}
    paths=mf.inventory_paths(session/"spectra")
    signatures={p:mf.signature(p) for p in paths}
    hashes={a["path"]:a["sha256"] for a in gate_manifest["archive_inputs"]}
    if {"spectra/"+p.name for p in paths}!=set(hashes):
        raise ValueError("source inventory changed after quality gate")

    @lru_cache(maxsize=2)
    def load(relative):
        p=session/relative
        raw=read_small(p)
        if sha(raw)!=hashes[relative] or mf.signature(p)!=signatures[p]:
            raise ValueError("source archive changed: "+relative)
        return archive_arrays(raw,archive_header(raw),hop,spacing)

    candidates,regions=[],[]
    for gate in csv.DictReader(io.StringIO(gate_data.decode("utf-8"),newline="")):
        row=original[gate["id"]]
        result={f:gate[f] for f in CANDIDATE_FIELDS if f in gate}
        result["component_status"]="not_evaluated"
        if gate["feature_status"]=="ok":
            selected=gate["archive_paths"].split(";")
            event,B,axis,k=aligned_event(row,mf.event_grid(row,hop),hop,(load(p) for p in selected),gate)
            summary,measured=support_regions(event,B,axis,k,hop)
            result.update(summary)
            if len(regions)+len(measured)>PARAMETERS["maximum_output_regions"]:
                raise ValueError("session region output limit exceeded; use selected event IDs")
            regions.extend(dict(session_id=session.name,id=row["id"],**r) for r in measured)
        candidates.append(result)
    if (paths!=mf.inventory_paths(session/"spectra")
            or any(mf.signature(p)!=signatures[p] for p in paths)
            or read_small(session/"session.json")!=meta_raw or read_small(session/"events.csv")!=events_raw):
        raise ValueError("source changed during component analysis")
    # Verify even unselected files against the frozen inventory before publish.
    for p in paths:
        if sha(read_small(p))!=hashes["spectra/"+p.name] or mf.signature(p)!=signatures[p]:
            raise ValueError("source digest changed: "+p.name)
    files={"component_candidates.csv":csv_bytes(CANDIDATE_FIELDS,candidates),
           "component_regions.csv":csv_bytes(REGION_FIELDS,regions),
           "quality_gate_features.csv":gate_data,"quality_gate_manifest.json":gate_json}
    manifest=dict(schema_version=SCHEMA_VERSION,component_version=VERSION,
                  executed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  session_id=session.name,python_version=sys.version,numpy_version=np.__version__,
                  parameters=PARAMETERS,quality_gate_parameters=mf.PARAMETERS,
                  quality_gate_schema_version=mf.SCHEMA_VERSION,quality_gate_feature_version=mf.VERSION,
                  include_review_long=include_review_long,candidate_count=len(candidates),
                  reported_region_count=len(regions),
                  component_status_counts=dict(Counter(r["component_status"] for r in candidates)),
                  input_sha256=gate_manifest["input_sha256"],archive_inputs=gate_manifest["archive_inputs"],
                  code_sha256={**gate_manifest["code_sha256"],"morphology_components.py":sha(Path(__file__).read_bytes())},
                  output_sha256={name:sha(data) for name,data in files.items()},
                  scope="experimental support regions only; no source classification, meteor counts or acceptance")
    output.mkdir(parents=True,exist_ok=False)
    for name,data in files.items():
        (output/name).write_bytes(data)
    tmp=output/"manifest.json.tmp"
    tmp.write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(output/"manifest.json")
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session",required=True,type=Path)
    parser.add_argument("--output-dir",required=True,type=Path)
    parser.add_argument("--closed-copy",required=True,action="store_true")
    parser.add_argument("--allow-simulation",action="store_true")
    parser.add_argument("--include-review-long",action="store_true")
    parser.add_argument("--event-id",dest="event_ids",action="append")
    args=parser.parse_args()
    try:
        manifest=run(args.session,args.output_dir,args.allow_simulation,args.event_ids,args.include_review_long)
    except (OSError,ValueError) as exc:
        parser.exit(1,f"ERROR: {exc}\n")
    print(json.dumps(manifest["component_status_counts"],sort_keys=True))
    print("COMPLETE:",args.output_dir)


if __name__=="__main__":
    main()
