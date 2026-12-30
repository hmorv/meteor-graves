#!/usr/bin/env python3
"""Independent v0.2 experimental refinement of v0.1 candidate triage."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
import datetime as dt
import io
import json
import math
from pathlib import Path
import re
import sys
import tempfile

import numpy as np

import classify
import classify_combined as combined
from observation import parse_utc

VERSION = "0.2.0"
PARAMETERS = {
    "short_min_frames": 2, "short_max_frames": 3, "short_min_peak_db": 20.,
    "extended_max_s": 10., "extended_min_frames": 4,
    "extended_min_peak_db": 20., "decay_min_db": 4.,
    "min_localized_fraction": .8, "max_median_strong_bins": 5.,
    "quiet_fraction": .2, "max_context_near_occupancy": .2,
    "near_bins": 2, "recurrence_window_s": 60.,
    "local_context_s": .5, "min_pre_s": .4, "min_post_s": .15,
    "strong_excess_db": 8., "broad_fraction": .2,
}
EXTRA_FEATURES = [
    "near_peak_db", "late_event_median_db", "post_end_median_db",
    "peak_to_post_end_db", "localized_trace_span_hz", "localized_trace_slope_hz_s",
    "local_pre_occupancy", "local_post_occupancy", "median_strong_bins",
    "context_pre_near_occupancy", "context_post_near_occupancy",
    "same_bin_session_count", "nearby_frequency_count_60s",
]
FIELDS = [*combined.IDENTITY, "v1_suggestion", "v1_reason", "v2_suggestion",
          "v2_reason", "changed", "review_required", "archive_status",
          "archive_sha256", "duration_s", "event_frames", "peak_hz", *EXTRA_FEATURES]
FREQUENCY_FIELDS = ["frequency_hz", "candidate_count"]


def table_bytes(rows, fields):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def rows_from(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True))


def finite_fraction(value):
    if value in ("", None):
        return None
    x = float(value)
    if not math.isfinite(x) or not 0 <= x <= 1:
        raise ValueError("invalid context occupancy")
    return x


def local_features(row, arrays, hop, bin_hz):
    """Reuse v0.1 archive validation; derive additional descriptive features."""
    old, _, _ = classify.analyze(row, arrays, hop, bin_hz)
    cfg = PARAMETERS
    t, f = arrays["utc_unix"], arrays["doppler_axis_hz"]
    start, end = (parse_utc(row[k]).timestamp() for k in ("utc_start", "utc_end"))
    k = int(np.argmin(np.abs(f-float(row["doppler_peak_hz"]))))
    near = np.abs(np.arange(len(f))-k) <= cfg["near_bins"]
    inside = (t >= start) & (t < end)
    pre = (t < start) & (t >= start-cfg["local_context_s"]) & arrays["valid"]
    post = (t >= end) & (t < end+cfg["local_context_s"]) & arrays["valid"]
    excess = arrays["power_db_x10"].astype(np.float32)/10 - arrays["noise_dbfs"][:, None]
    strong = excess >= cfg["strong_excess_db"]
    band = np.max(excess[:, near], axis=1)
    event = band[inside]
    maxima = np.argmax(excess[inside], axis=1)
    good = near[maxima] & (event >= cfg["strong_excess_db"])
    freq = f[maxima[good]]
    times = t[inside][good]
    slope = None
    if len(freq) >= 3 and np.ptp(times) > 0:
        slope = float(np.polyfit(times-times[0], freq, 1)[0])
    post_vals = band[post]
    last_post = float(np.median(post_vals[-max(1, math.ceil(len(post_vals)/3)):])) if len(post_vals) else None
    late = float(np.median(event[-max(1, math.ceil(len(event)/3)):]))
    features = {
        "near_peak_db": float(np.max(event)),
        "late_event_median_db": late,
        "post_end_median_db": last_post,
        "peak_to_post_end_db": float(np.max(event))-last_post if last_post is not None else None,
        "localized_trace_span_hz": float(np.ptp(freq)) if len(freq) else None,
        "localized_trace_slope_hz_s": slope,
        "local_pre_occupancy": old["pre_occupancy"],
        "local_post_occupancy": old["post_occupancy"],
        "median_strong_bins": float(np.median(strong[inside].sum(axis=1))),
    }
    # Require adequate truly contiguous clean event context. A missing slice or
    # broadband disturbance must not be interpreted as disappearance.
    clean = (
        k >= cfg["near_bins"] and k+cfg["near_bins"] < len(f)
        and abs(f[k]-float(row["doppler_peak_hz"])) <= .02
        and pre.sum()*hop >= cfg["min_pre_s"] and post.sum()*hop >= cfg["min_post_s"]
        and not arrays["broadband"][pre | inside | post].any()
        and not (strong[pre | inside | post].mean(axis=1) >= cfg["broad_fraction"]).any()
        and arrays["valid"][(t >= start-cfg["local_context_s"]) & (t < end+cfg["local_context_s"])].all()
        and old["localized_fraction"] >= cfg["min_localized_fraction"]
        and features["median_strong_bins"] <= cfg["max_median_strong_bins"]
    )
    return old, features, bool(clean), bool(good.all())


def decide(row, baseline, context, old, f, clean, all_localized):
    """Only refine ambiguous v0.1 rows; leave incompatible evidence unchanged."""
    cfg = PARAMETERS
    label = baseline["combined_suggestion"]
    if label != "unknown" or baseline["combined_reason"] != "ambiguous_evidence":
        return label, "retained_v1"
    if not clean or context["reason"] != "no_specific_context_pattern":
        return label, "insufficient_clean_evidence"
    if (context["nearby_candidate_ids"]
            or any(f[k] is None or f[k] > cfg["max_context_near_occupancy"]
                   for k in ("context_pre_near_occupancy", "context_post_near_occupancy"))):
        return label, "possible_persistence_or_fragmentation"
    if f["local_pre_occupancy"] > cfg["quiet_fraction"]:
        return label, "possible_persistence_or_fragmentation"
    n, duration = old["event_frames"], old["duration_s"]
    if (cfg["short_min_frames"] <= n <= cfg["short_max_frames"]
            and all_localized and f["near_peak_db"] >= cfg["short_min_peak_db"]
            and f["local_post_occupancy"] <= cfg["quiet_fraction"]):
        return "meteor_like", "strong_localized_very_short_transient"
    # The additional rule requires a distinct onset and a measurable fade in
    # the event or its immediate tail. A flat bright line that simply ends is
    # not sufficient for this extension.
    tail_faded = (f["post_end_median_db"] < cfg["strong_excess_db"]
                  and f["peak_to_post_end_db"] >= cfg["decay_min_db"])
    event_decay = f["near_peak_db"]-f["late_event_median_db"] >= cfg["decay_min_db"]
    tail_decay = (f["local_post_occupancy"] > cfg["quiet_fraction"] and tail_faded)
    if (n >= cfg["extended_min_frames"] and duration <= cfg["extended_max_s"]
            and f["near_peak_db"] >= cfg["extended_min_peak_db"]
            and tail_faded and (event_decay or tail_decay)):
        return "meteor_like", "localized_transient_with_decay"
    return label, "ambiguous_extended_morphology"


def frequency_statistics(rows, bin_hz):
    """Frequency recurrence is descriptive, not an automatic rejection rule."""
    entries = []
    for row in rows:
        t = parse_utc(row["utc_start"]).timestamp()
        freq = float(row["doppler_peak_hz"])
        if not math.isfinite(freq):
            raise ValueError("nonfinite event frequency")
        entries.append((t, freq, row["id"]))
    bins = Counter(k for _, k, _ in entries)
    times = {}
    for t, k, _ in sorted(entries):
        times.setdefault(k, []).append(t)
    frequencies = sorted(times)
    radius = PARAMETERS["near_bins"]*bin_hz + .02
    info = {}
    for t, k, ident in entries:
        near_count = 0
        for other in frequencies[bisect_left(frequencies, k-radius):bisect_right(frequencies, k+radius)]:
            values = times.get(other, [])
            near_count += (bisect_right(values, t+PARAMETERS["recurrence_window_s"])
                           - bisect_left(values, t-PARAMETERS["recurrence_window_s"]))
        info[ident] = (bins[k], near_count-1)
    rows = [dict(frequency_hz=k, candidate_count=n)
            for k, n in sorted(bins.items())]
    return info, rows


def verify_inventory(session, cm):
    entries = cm.get("archive_inputs")
    if not isinstance(entries, list):
        raise ValueError("missing context archive inventory")
    paths = {}
    for entry in entries:
        name = entry.get("path", "")
        if (not re.fullmatch(r"spectra/S[0-9]+\.npz", name)
                or name in paths or entry.get("status") not in {"read", "header_only", "unavailable"}):
            raise ValueError("invalid context inventory")
        paths[name] = entry
    spectra = session/"spectra"
    if spectra.resolve() != spectra or not spectra.is_dir():
        raise ValueError("missing or symlinked spectra directory")
    actual = {"spectra/"+p.name for p in spectra.iterdir() if re.fullmatch(r"S[0-9]+\.npz", p.name)}
    if actual != set(paths):
        raise ValueError("context archive inventory changed")
    for name, entry in paths.items():
        p = session/name
        # Unavailable inputs cannot support a v0.2 promotion. Fail closed if
        # their presence/content cannot be verified; regenerate upstream runs.
        if (p.resolve() != p or not p.is_file() or entry["status"] == "unavailable"
                or classify.sha(classify.read_small(p)) != entry.get("sha256")):
            raise ValueError("context archive missing, unavailable or changed: "+name)
    return paths


def run(session, morphology, context, output, allow_simulation=False):
    session, morphology, context, output = (Path(p).resolve() for p in (session, morphology, context, output))
    sources = (session, morphology, context)
    if (output.exists() or any(output == p or p in output.parents or output in p.parents for p in sources)):
        raise ValueError("require fresh output separate from all inputs")
    with tempfile.TemporaryDirectory(prefix="meteor-v2-") as tmp:
        base_dir = Path(tmp)/"baseline"
        bm = combined.run(session, morphology, context, base_dir, allow_simulation)
        baseline_raw = classify.read_small(base_dir/"combined.csv")
    raw = {name: classify.read_small(session/name) for name in ("session.json", "events.csv")}
    if {k: classify.sha(v) for k,v in raw.items()} != bm["input_sha256"]:
        raise ValueError("source changed after baseline verification")
    meta = combined.decode_json(raw["session.json"])
    hop, bin_hz = float(meta["hop_s"]), float(meta["bin_hz"])
    if not all(math.isfinite(x) and x > 0 for x in (hop, bin_hz)):
        raise ValueError("invalid hop or bin spacing")
    original = classify.event_rows(raw["events.csv"])
    base = {r["id"]: r for r in rows_from(baseline_raw)}
    context_raw = {name: classify.read_small(context/name) for name in ("manifest.json", "context.csv")}
    if {k: classify.sha(v) for k,v in context_raw.items()} != bm["upstream"]["context"]["file_sha256"]:
        raise ValueError("context changed after baseline verification")
    cm = combined.decode_json(context_raw["manifest.json"])
    local_context_code = {name: classify.sha(Path(__file__).with_name(name).read_bytes())
                          for name in ("classify.py", "classify_context.py", "observation.py")}
    if cm.get("code_sha256") != local_context_code:
        raise ValueError("upstream code differs from the v0.1 checkout; regenerate its runs")
    contexts = {r["id"]: r for r in rows_from(context_raw["context.csv"])}
    verify_inventory(session, cm)
    recurrence, frequency_rows = frequency_statistics(original, bin_hz)
    results = []
    for row in original:
        ident = row["id"]
        b, c = base[ident], contexts[ident]
        result = {k: b[k] for k in combined.IDENTITY}
        result.update(v1_suggestion=b["combined_suggestion"], v1_reason=b["combined_reason"],
                      archive_status=b["archive_status"], archive_sha256=b["archive_sha256"],
                      duration_s=row["duration_s"], peak_hz=row["doppler_peak_hz"], review_required="yes")
        result["same_bin_session_count"], result["nearby_frequency_count_60s"] = recurrence[ident]
        result["context_pre_near_occupancy"] = finite_fraction(c["pre_near_occupancy"])
        result["context_post_near_occupancy"] = finite_fraction(c["post_near_occupancy"])
        label, reason = b["combined_suggestion"], "retained_v1"
        if b["archive_status"] == "ok":
            p = session/"events"/(ident+".npz")
            if p.resolve() != p or not p.is_file():
                raise ValueError("event archive moved or symlinked: "+ident)
            data = classify.read_small(p)
            if classify.sha(data) != b["archive_sha256"]:
                raise ValueError("event archive changed: "+ident)
            old, features, clean, localized = local_features(row, classify.load_arrays(data), hop, bin_hz)
            result.update(features, event_frames=old["event_frames"])
            label, reason = decide(row, b, c, old, result, clean, localized)
        result.update(v2_suggestion=label, v2_reason=reason, changed="yes" if label != b["combined_suggestion"] else "no")
        results.append(result)
    # Detect changes in metadata and upstream CSV/manifest during analysis.
    for directory, hashes in ((session, bm["input_sha256"]),
                              (morphology, bm["upstream"]["morphology"]["file_sha256"]),
                              (context, bm["upstream"]["context"]["file_sha256"])):
        if any(classify.sha(classify.read_small(directory/name)) != value for name,value in hashes.items()):
            raise ValueError("input changed during refinement")
    artifacts = {"comparison.csv": table_bytes(results, FIELDS),
                 "frequency_bins.csv": table_bytes(frequency_rows, FREQUENCY_FIELDS)}
    manifest = {
        "schema_version": 1, "refinement_version": VERSION,
        "executed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "code_sha256": {name: classify.sha(Path(__file__).with_name(name).read_bytes())
                        for name in ("classify_v2.py", "classify.py", "classify_combined.py",
                                     "classify_context.py", "observation.py")},
        "python_version": sys.version, "numpy_version": np.__version__,
        "session_id": session.name, "detector_version": meta["version"],
        "simulation": bm["simulation"], "parameters": PARAMETERS,
        "input_sha256": bm["input_sha256"], "upstream": bm["upstream"],
        "baseline_combined_sha256": classify.sha(baseline_raw),
        "candidate_count": len(results),
        "v1_counts": combined.counts(results, "v1_suggestion", combined.LABELS),
        "v2_counts": combined.counts(results, "v2_suggestion", combined.LABELS),
        "changed_count": sum(r["changed"] == "yes" for r in results),
        "output_sha256": {name: classify.sha(data) for name,data in artifacts.items()},
        "scope": "experimental comparative triage only; all candidates require review",
    }
    output.mkdir(parents=True, exist_ok=False)
    for name, data in artifacts.items():
        (output/name).write_bytes(data)
    temp = output/"manifest.json.tmp"
    temp.write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    temp.replace(output/"manifest.json")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=Path)
    parser.add_argument("--morphology-dir", required=True, type=Path)
    parser.add_argument("--context-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--closed-copy", required=True, action="store_true")
    parser.add_argument("--allow-simulation", action="store_true")
    args = parser.parse_args()
    try:
        m = run(args.session, args.morphology_dir, args.context_dir, args.output_dir, args.allow_simulation)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, OverflowError) as error:
        parser.exit(1, f"Refinement failed: {error}\n")
    print(json.dumps({k:m[k] for k in ("v1_counts", "v2_counts", "changed_count")}, sort_keys=True))
    print("Experimental comparison only; review independently.")


if __name__ == "__main__":
    main()
