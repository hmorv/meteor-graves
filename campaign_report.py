#!/usr/bin/env python3
"""Build a multi-session experimental campaign report on closed desktop copies."""
import argparse
import bisect
from collections import Counter
import csv
import datetime as dt
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

import classify
import classify_combined as combined
import classify_context as context
import classify_v2 as v2
import classify_v3 as v3
import diagnose_spectrum as diagnostic
import observation
from daily_report import compatibility_metadata, compare_metadata, exposure_by_hour
from experimental_session import is_experimental_test
from observation import parse_utc, iso_timestamp, trustworthy_health_clock

LABELS = tuple(combined.LABELS)
MIN_COVERAGE = 2700
VERSION = 2
SUPPORTED = {"1.1.1", "1.2.0-dev"}
# Exact code of the experimental chain, including the version-admission update.
# Scientific rules are unchanged; prior run hashes remain historical provenance.
FROZEN = {
    "classify.py": "2ec50f48498b9e243889e0302c77c8aa24403f9b20c3cb3ca823221379a46f55",
    "classify_combined.py": "0307895852a5a38945a54b0eefb9d2306184c181ed22d2f42511ea6782c020fb",
    "classify_context.py": "09f41a49ab867f572d99b2c241062a00ec7099a6ce7f0de737f61aa111ad5b0c",
    "classify_v2.py": "09896e170b0ac8843ca4734dea89d49d152f35a65056f2b813bab3a914d08c5d",
    "classify_v3.py": "38a47e38a600cd0939bb890bb85e7d1482892c08888f5913c13486077568d3be",
    "diagnose_spectrum.py": "169f5df8ac3dd497d81dc661de5edf09f903295d23b9e7b6f5565f228cca1055",
    "observation.py": "8924d80bb4720179c63ec4b90781b8370f6af4d4c95d0a88039296685c6cba26",
}


def stamp(value):
    return parse_utc(value).timestamp()


def sha(path):
    return classify.sha(path.read_bytes())


def check_code():
    modules = (classify, combined, context, v2, v3, diagnostic, observation)
    sources = {Path(module.__file__).name: Path(module.__file__) for module in modules}
    if set(sources) != set(FROZEN) or any(sha(sources[n]) != h for n, h in FROZEN.items()):
        raise ValueError("Frozen classifier code differs; do not silently mix versions")


def fingerprint(session):
    """Stat inventory, including metadata, event and continuous archive files."""
    files = [session / n for n in ("session.json", "events.csv", "health.jsonl")]
    for name in ("spectra", "events"):
        folder = session / name
        if folder.resolve() != folder or not folder.is_dir():
            raise ValueError("Missing or linked archive directory: " + str(folder))
        files.extend(sorted(folder.glob("*.npz")))
    result = {}
    for p in files:
        if p.resolve() != p or not p.is_file():
            raise ValueError("Missing or linked input: " + str(p))
        st = p.stat()
        result[p.relative_to(session).as_posix()] = (st.st_size, st.st_mtime_ns)
    return result


def verify_async(session, meta, records, events, archives):
    """Fail closed on incomplete or failed asynchronous publication.

    Counts establish recorded acknowledgement conservation, not proof of
    uninterrupted RF coverage. Sub-threshold pending hits are not events.
    """
    stop = records[-1]
    summary = stop.get("async_archive")
    mode = meta.get("archive_writer")
    if not isinstance(mode, dict) or not isinstance(summary, dict):
        raise ValueError("Missing async writer metadata or terminal accounting")
    writer = summary.get("writer")
    if not isinstance(writer, dict):
        raise ValueError("Missing async writer terminal state")

    def require(obj, key, expected):
        value = obj.get(key)
        if key not in obj or type(value) is not type(expected) or value != expected:
            raise ValueError("Invalid async accounting: " + key)

    def positive(obj, key):
        value = obj.get(key) if isinstance(obj, dict) else None
        if type(value) is not int or value <= 0:
            raise ValueError("Invalid async limit: " + key)
        return value

    require(mode, "schema_version", 1)
    require(mode, "mode", "async_experimental")
    jobs, size = positive(mode, "max_jobs"), positive(mode, "max_bytes")
    require(writer, "max_jobs", jobs)
    require(writer, "max_bytes", size)
    require(summary, "metadata_limit", jobs)
    if stop.get("reason") not in {"completed", "requested", "duration_limit"}:
        raise ValueError("Async session did not stop cleanly")
    if any(r.get("type") in {"error", "receiver_stop_failure", "stop"}
           for r in records[:-1]):
        raise ValueError("Async session contains terminal failure or earlier stop")
    require(writer, "state", "closed")
    require(stop, "events", len(events))
    count = len(events) + len(archives)
    for key in ("accepted", "completed", "last_completed_sequence"):
        require(writer, key, count)
    for key in ("failed", "cancelled", "rejected_capacity", "rejected_state",
                "queued", "in_flight", "pending_bytes", "active_bytes"):
        require(writer, key, 0)
    for key in ("active_sequence", "active_target", "cancelled_sequence_range", "failure"):
        require(writer, key, None)
    for key, limit in (("peak_jobs", jobs), ("peak_bytes", size)):
        value = writer.get(key)
        if type(value) is not int or not 0 < value <= limit:
            raise ValueError("Invalid async peak: " + key)
    for key, value in (("indexed", count), ("indexed_events", len(events)),
                       ("indexed_spectra", len(archives)), ("unindexed_completed", 0),
                       ("pending_metadata", []), ("rejected", None),
                       ("metadata_failure", None), ("buffered_spectral_frames", 0),
                       ("buffered_event_frames", 0)):
        require(summary, key, value)
    pending = summary.get("pending_hit_frames")
    min_hits = positive(meta.get("config", {}), "min_hits")
    if type(pending) is not int or not 0 <= pending < min_hits:
        raise ValueError("Invalid async pending hit accounting")
    for key in ("internal_discarded_samples", "pending_samples_discarded_at_shutdown"):
        require(stop, key, 0)
    ids = [e["id"] for e in events]
    if ids != [f"E{i:06d}" for i in range(1, len(ids)+1)] or ids != [
            r.get("event_id") for r in records if r.get("type") == "event_archive"]:
        raise ValueError("Async event acknowledgement inventory mismatch")
    for folder in ("events", "spectra"):
        if any(p.suffix != ".npz" or not p.is_file() for p in (session/folder).iterdir()):
            raise ValueError("Unexpected async archive artifact: " + folder)


def inspect_session(session):
    inventory = fingerprint(session)
    meta = combined.decode_json((session / "session.json").read_bytes())
    raw = (session / "health.jsonl").read_bytes()
    if not raw.endswith(b"\n"):
        raise ValueError("Incomplete health log")
    records = [combined.decode_json(line) for line in raw.splitlines()]
    events = classify.event_rows((session / "events.csv").read_bytes())
    if (meta.get("simulation") is not False or session.name.endswith("_SIM")
            or is_experimental_test(session, meta)
            or meta.get("version") not in SUPPORTED
            or not records or records[-1].get("type") != "stop"
            or records[-1].get("events") != len(events)
            or not trustworthy_health_clock(records)):
        raise ValueError("Require closed, non-synthetic supported session with complete clock and event metadata")
    hop = float(meta["hop_s"])
    if not math.isfinite(hop) or hop <= 0:
        raise ValueError("Invalid hop")
    archived = [r for r in records if r.get("type") == "archive"]
    names = [r["file"] for r in archived]
    if (not names or names != [f"S{i:06d}.npz" for i in range(1,len(names)+1)]
            or {"spectra/"+n for n in names} != {n for n in inventory if n.startswith("spectra/")}
            or {"events/"+r["id"]+".npz" for r in events} != {n for n in inventory if n.startswith("events/")}):
        raise ValueError("Incomplete or unexpected archive inventory")
    if meta["version"] == "1.2.0-dev":
        verify_async(session, meta, records, events, archived)
    elif "archive_writer" in meta or "async_archive" in records[-1]:
        raise ValueError("Unexpected async metadata in synchronous session")
    intervals = []
    previous_end = None
    for r in archived:
        path = session / "spectra" / r["file"]
        with np.load(path, allow_pickle=False) as a:
            t, valid, broad = (np.asarray(a[k]) for k in ("utc_unix","valid","broadband"))
        if (t.ndim != 1 or valid.shape != t.shape or broad.shape != t.shape or not len(t)
                or t.dtype.kind not in "fi" or valid.dtype.kind not in "biu" or broad.dtype.kind not in "biu"
                or not np.all(np.isfinite(t)) or not np.all(np.diff(t) > 0)
                or not np.all((valid == 0) | (valid == 1)) or not np.all((broad == 0) | (broad == 1))
                or len(t) != r["frames"] or int(valid.sum()) != r["valid_frames"]
                or int(broad.sum()) != r["broadband_frames"]
                or not math.isclose(float(r["valid_seconds"]), int(valid.sum())*hop, abs_tol=1e-6)
                or abs(float(t[0])-stamp(r["first_utc"])) > .0011
                or abs(float(t[-1])-stamp(r["last_utc"])) > .0011):
            raise ValueError("Archive timing/validity differs from health log: "+path.name)
        tol = max(1e-6, hop*1e-5)
        # Reject overlapping frame-centred intervals; tiny floating-point error is harmless.
        if (np.any(np.diff(t) < hop-tol)
                or previous_end is not None and float(t[0])-hop/2 < previous_end-tol):
            raise ValueError("Overlapping archive frame coverage")
        previous_end = float(t[-1])+hop/2
        breaks = (np.abs(np.diff(t)-hop)>tol) | (valid[1:]!=valid[:-1]) | (broad[1:]!=broad[:-1])
        idx = np.r_[0,np.flatnonzero(breaks)+1,len(t)]
        for l,h in zip(idx[:-1],idx[1:]):
            intervals.append((float(t[l])-hop/2,float(t[h-1])+hop/2,bool(valid[l]),bool(broad[l]),session.name))
    # Candidate timestamps refer to the first qualifying frame; allow 1ms rounding.
    valid_intervals = [(l,h) for l,h,ok,_,_ in intervals if ok]
    starts = [l for l,_ in valid_intervals]
    for e in events:
        when = stamp(e["utc_start"])
        i = bisect.bisect_right(starts,when+.001)-1
        if i < 0 or when > valid_intervals[i][1]+.001:
            raise ValueError("Candidate not covered by valid archived frames: "+e["id"])
    hashes = {n:sha(session/n) for n in ("session.json","events.csv","health.jsonl")}
    return dict(session=session,meta=meta,events=events,intervals=intervals,
                inventory=inventory,hashes=hashes,archive_count=len(archived),stop=records[-1],
                interruptions=[r for r in records if r.get("type") in
                               ("acquisition_loss","gap","clock_discontinuity","error","stop")])


def classify_session(s, output):
    path=s["session"]
    output.mkdir()
    m,c,b,f,v=(output/n for n in ("morphology","context","combined","refinement","v03"))
    classify.run(path,m)
    context.run(path,c)
    combined.run(path,m,c,b)
    v2.run(path,m,c,f)
    man=v3.run(path,m,c,f,v)
    raw=(v/"comparison_v03.csv").read_bytes()
    if (man["code_sha256"] != FROZEN or man["refinement_version"] != "0.3.0"
            or man["output_sha256"]["comparison_v03.csv"] != classify.sha(raw)):
        raise ValueError("Unexpected frozen classifier output")
    rows=diagnostic.read_table(raw,v3.FIELDS)
    if set(rows)!={e["id"] for e in s["events"]}:
        raise ValueError("Classifier candidate inventory mismatch")
    result=[]
    for e in s["events"]:
        r=rows[e["id"]]
        if (r["session_id"]!=path.name or r["detector_version"]!=s["meta"]["version"]
                or r["utc_start"]!=e["utc_start"]
                or r["quality"]!=e["quality"] or r["archive_status"]!="ok"
                or r["v3_suggestion"] not in LABELS):
            raise ValueError("Candidate cannot be safely included: "+e["id"])
        result.append(dict(session_id=path.name,event_id=e["id"],utc_start=e["utc_start"],
            quality=e["quality"],duration_s=e["duration_s"],peak_bin_snr_db=e.get("peak_bin_snr_db",""),
            doppler_peak_hz=e["doppler_peak_hz"],v1_suggestion=r["v1_suggestion"],
            v2_suggestion=r["v2_suggestion"],v3_suggestion=r["v3_suggestion"],
            v3_reason=r["v3_reason"]))
    return result,sha(v/"manifest.json")


def aggregate(intervals, candidates):
    start=math.floor(min(i[0] for i in intervals)/3600)*3600
    end=math.ceil(max(i[1] for i in intervals)/3600)*3600
    by_hour={}
    for e in candidates:
        by_hour.setdefault(math.floor(stamp(e["utc_start"])/3600)*3600,[]).append(e)
    hourly=[]
    day=math.floor(start/86400)*86400
    while day<end:
        clipped=[(max(l,day),min(h,day+86400),ok,broad,sid)
                 for l,h,ok,broad,sid in intervals if l<day+86400 and h>day]
        for k,r in enumerate(exposure_by_hour(clipped,day)):
            hour=day+k*3600
            if not start<=hour<end:
                continue
            if r["overlap_s"]>1e-6:
                raise ValueError("Overlapping sessions")
            ev=by_hour.get(hour,[])
            counts=Counter(e["v3_suggestion"] for e in ev)
            valid=r["valid_s"]; eligible=valid>=MIN_COVERAGE-1e-6
            hourly.append(dict(hour_utc=iso_timestamp(hour),recorded_s=r["recorded_s"],
                valid_s=valid,broadband_veto_s=r["broadband_veto_s"],candidate_count=len(ev),
                flagged_count=sum(e["quality"]!="candidate" for e in ev),
                **{label:counts[label] for label in LABELS},
                coverage_45min=eligible,
                candidates_per_valid_hour=len(ev)*3600/valid if eligible else None,
                meteor_like_per_valid_hour=counts["meteor_like"]*3600/valid if eligible else None,
                unknown_per_valid_hour=counts["unknown"]*3600/valid if eligible else None))
        day+=86400
    if sum(r["candidate_count"] for r in hourly)!=len(candidates):
        raise ValueError("Candidate count not conserved")
    daily=[]
    for date in sorted({r["hour_utc"][:10] for r in hourly}):
        rows=[r for r in hourly if r["hour_utc"].startswith(date)]
        totals={k:sum(r[k] for r in rows) for k in
                ("recorded_s","valid_s","broadband_veto_s","candidate_count","flagged_count",*LABELS)}
        valid=totals["valid_s"]
        daily.append(dict(date_utc=date,**totals,
                          candidates_per_valid_hour=totals["candidate_count"]*3600/valid if valid else None,
                          meteor_like_per_valid_hour=totals["meteor_like"]*3600/valid if valid else None))
    return hourly,daily


def write_csv(path, rows, fields=None):
    with path.open("x",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plot(path, rows, version):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    times=[parse_utc(r["hour_utc"]) for r in rows]
    fig,(ax,bx)=plt.subplots(2,1,figsize=(13,7),sharex=True,layout="constrained",
                              gridspec_kw={"height_ratios":[3,1]})
    for key,label,color in (("candidates_per_valid_hour","All candidates","#356b99"),
                            ("meteor_like_per_valid_hour","v0.3 meteor-like","#188452"),
                            ("unknown_per_valid_hour","v0.3 unknown","#a36d24")):
        ax.plot(times,[r[key] if r[key] is not None else np.nan for r in rows],label=label,color=color,marker=".",lw=1.4)
    ax.set(ylabel="Candidates / valid hour",title=f"Detector {version} — experimental suggestions, not confirmed meteors")
    ax.legend();ax.grid(alpha=.2)
    bx.bar(times,[r["valid_s"]/60 for r in rows],width=.032,color="#8fa3b8")
    bx.axhline(45,color="#a36d24",ls="--",lw=1);bx.set(ylabel="Valid minutes",ylim=(0,61),xlabel="UTC")
    bx.xaxis.set_major_locator(mdates.AutoDateLocator())
    bx.xaxis.set_major_formatter(mdates.ConciseDateFormatter(bx.xaxis.get_major_locator(),tz=dt.timezone.utc))
    fig.savefig(path,dpi=150)
    plt.close(fig)


def run(sessions, output):
    check_code()
    sessions=[Path(p).resolve() for p in sessions]
    output=Path(output).resolve()
    if (not sessions or len({p.name for p in sessions})!=len(sessions)
            or output.exists() or any(output==p or p in output.parents or output in p.parents for p in sessions)
            or any(p in q.parents for p in sessions for q in sessions)):
        raise ValueError("Require unique, separate session copies and fresh output directory")
    inspected=[inspect_session(s) for s in sessions]
    groups = {}
    for s in inspected:
        groups.setdefault(s["meta"]["version"], []).append(s)
    signatures = {version: compatibility_metadata(group[0]["meta"])
                  for version, group in groups.items()}
    for version, group in groups.items():
        sig = signatures[version]
        if any(compare_metadata(sig, compatibility_metadata(s["meta"])) != "compatible"
               for s in group):
            raise ValueError("Mixed or unknown acquisition configuration")
        if version == "1.2.0-dev" and any(
                s["meta"]["archive_writer"] != group[0]["meta"]["archive_writer"] for s in group):
            raise ValueError("Mixed async writer configuration")
    # Require consistent scientific/source configuration across strata as well.
    common = [{k: v for k, v in sig.items() if k != "version"}
              for sig in signatures.values()]
    if any(compare_metadata(common[0], sig) != "compatible" for sig in common):
        raise ValueError("Mixed or unknown acquisition configuration across versions")
    inspected.sort(key=lambda s:s["intervals"][0][0])
    for group in groups.values():
        group.sort(key=lambda s:s["intervals"][0][0])
    if any(a["intervals"][-1][1]>b["intervals"][0][0] for a,b in zip(inspected,inspected[1:])):
        raise ValueError("Overlapping session spans")
    output.mkdir(parents=True,exist_ok=False)
    mixed = len(groups) > 1
    results = {}
    for version, group in sorted(groups.items()):
        destination = output/version if mixed else output
        if mixed:
            destination.mkdir()
        results[version] = run_stratum(group, destination, signatures[version], version)
    if mixed:
        verify_unchanged(inspected)
        manifest = dict(schema_version=VERSION, scope="version-stratified campaign; no pooled rates or totals",
                        strata={v: dict(path=v, manifest_sha256=sha(output/v/"manifest.json"),
                                        totals=t) for v, t in results.items()},
                        report_sha256=sha(Path(__file__)))
        (output/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        return results
    return next(iter(results.values()))


def verify_unchanged(inspected):
    for s in inspected:
        path = s["session"]
        if (fingerprint(path) != s["inventory"] or
                any(sha(path/n) != h for n,h in s["hashes"].items())):
            raise ValueError("Source changed during analysis; discard incomplete output")
        if s["meta"]["version"] == "1.2.0-dev":
            for folder in ("events", "spectra"):
                if any(p.suffix != ".npz" or not p.is_file() for p in (path/folder).iterdir()):
                    raise ValueError("Unexpected async archive artifact during analysis")


def run_stratum(inspected, output, sig, version):
    derived=output/"classifiers";derived.mkdir()
    candidates=[]; provenance=[]; intervals=[]
    for s in inspected:
        print("Processing "+s["session"].name,flush=True)
        rows,digest=classify_session(s,derived/s["session"].name)
        candidates.extend(rows);intervals.extend(s["intervals"])
        provenance.append(dict(session_id=s["session"].name,source=str(s["session"]),
            input_sha256=s["hashes"],v03_manifest_sha256=digest,archive_count=s["archive_count"],
            stop=s["stop"],interruptions=s["interruptions"]))
    verify_unchanged(inspected)
    hourly,daily=aggregate(intervals,candidates)
    write_csv(output/"hourly.csv",hourly);write_csv(output/"daily.csv",daily)
    write_csv(output/"candidates.csv",candidates,
        ["session_id","event_id","utc_start","quality","duration_s","peak_bin_snr_db",
         "doppler_peak_hz","v1_suggestion","v2_suggestion","v3_suggestion","v3_reason"])
    plot(output/"campaign_activity.png",hourly,version)
    total={k:sum(r[k] for r in daily) for k in ("recorded_s","valid_s","candidate_count","flagged_count",*LABELS)}
    manifest=dict(schema_version=VERSION,executed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        classifier_version=v3.VERSION,code_sha256=FROZEN,report_sha256=sha(Path(__file__)),
        exposure_method="union of archived frame-centred hop intervals; hourly rates require at least 2700 valid seconds",
        scope="experimental candidate triage; suggestions are not confirmed meteors or shower membership",
        detector_version=version,configuration=sig,sessions=provenance,totals=total,
        archive_writer=inspected[0]["meta"].get("archive_writer"),
        output_sha256={n:sha(output/n) for n in ("hourly.csv","daily.csv","candidates.csv","campaign_activity.png")})
    verify_unchanged(inspected)
    # Completion marker: no manifest on failed runs; never overwrite output.
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return total


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session",required=True,action="append",type=Path)
    parser.add_argument("--output-dir",required=True,type=Path)
    parser.add_argument("--closed-copy",required=True,action="store_true")
    args=parser.parse_args()
    try:
        totals=run(args.session,args.output_dir)
    except (OSError,ValueError,TypeError,KeyError,OverflowError,csv.Error) as e:
        parser.exit(1,f"Campaign report failed: {e}\n")
    print(json.dumps(totals,sort_keys=True))
    print("Experimental candidate suggestions only; not confirmed meteors.")


if __name__=="__main__":
    main()
