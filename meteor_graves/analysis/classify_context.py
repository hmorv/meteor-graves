#!/usr/bin/env python3
"""Experimental continuous-spectrum context for existing candidates."""
import argparse
import csv
import datetime as dt
import io
import json
import math
from pathlib import Path
import re
import sys
import zipfile

import numpy as np

from classify import event_rows, load_arrays, read_small, sha, LIMIT_BYTES
from observation import parse_utc, reject_nonfinite

VERSION = "0.1.0"
PARAMETERS = {
    "window_s": 10.0, "strong_excess_db": 8.0, "track_excess_db": 12.0,
    "near_bins": 2, "minimum_clean_coverage": .8, "persistent_fraction": .6,
    "broad_fraction": .2, "neighbor_gap_s": 3.0, "neighbor_bins": 2,
    "track_window_hz": 200.0, "track_bucket_s": .5,
    "track_min_bucket_fraction": .5, "track_min_buckets_each_side": 8,
    "track_min_slope_hz_s": 3.0, "track_max_residual_bins": 2,
    "track_min_inlier_fraction": .8, "track_min_span_bins": 3,
    "track_max_event_s": 10.0,
}
FIELDS = [
    "session_id", "detector_version", "id", "utc_start", "quality",
    "context_suggestion", "reason", "expected_frames_per_side",
    "pre_clean_frames", "post_clean_frames", "pre_coverage", "post_coverage",
    "pre_near_occupancy", "post_near_occupancy",
    "shared_persistent_bin_hz", "shared_persistent_fraction",
    "track_slope_hz_s", "track_inlier_fraction", "track_buckets",
    "nearby_candidate_ids",
]


def candidate(row, session_id, version, hop):
    result = {k: row[k] for k in ("id", "utc_start", "quality")}
    result.update(session_id=session_id, detector_version=version,
                  context_suggestion="unknown", reason="insufficient_context")
    start, end = [parse_utc(row[k]).timestamp() for k in ("utc_start", "utc_end")]
    peak, duration = [float(row[k]) for k in ("doppler_peak_hz", "duration_s")]
    if (not all(math.isfinite(x) for x in (start, end, peak, duration))
            or end <= start or duration <= 0 or abs(end - start - duration) > .002):
        raise ValueError(f"{row['id']}: inconsistent event timestamps")
    n = math.floor(PARAMETERS["window_s"] / hop)
    if not 1 <= n <= 20000:
        raise ValueError("unsupported frame rate for bounded context")
    return dict(result=result, start=start, end=end, peak=peak,
                segment=int(row["segment"]), n=n, pre={}, post={}, conflict=False,
                axis=None)


def archive_header(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist()) > LIMIT_BYTES:
            raise ValueError("expanded archive exceeds 64 MiB limit")
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("duplicate archive member")
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        t = z["utc_unix"]
    if (t.ndim != 1 or not t.size or t.dtype.kind not in "fiu"
            or not np.isfinite(t).all() or np.any(np.diff(t) <= 0)):
        raise ValueError("invalid archive time axis")
    return t


def archive_arrays(raw, t, hop, bin_hz):
    a = load_arrays(raw)
    f, p = a["doppler_axis_hz"], a["power_db_x10"]
    if (f.ndim != 1 or len(f) < 5 or f.dtype.kind not in "fiu"
            or not np.isfinite(f).all()
            or not np.allclose(np.diff(f), bin_hz, atol=.001, rtol=0)
            or not np.array_equal(a["utc_unix"], t)
            or not np.allclose(np.diff(t), hop, atol=.0001, rtol=0)
            or p.shape != (len(t), len(f)) or p.dtype != np.int16
            or any(a[k].shape != t.shape for k in ("valid", "broadband", "segment", "noise_dbfs"))
            or a["valid"].dtype != np.bool_ or a["broadband"].dtype != np.bool_
            or a["segment"].dtype.kind not in "iu"
            or a["noise_dbfs"].dtype.kind not in "fiu"
            or not np.isfinite(a["noise_dbfs"]).all()):
        raise ValueError("incompatible archive arrays")
    return a


def collect(c, a, hop):
    """Gather only aligned context frames; never interpolate across gaps."""
    cfg = PARAMETERS
    t, f = a["utc_unix"], a["doppler_axis_hz"]
    k = int(np.argmin(np.abs(f - c["peak"])))
    if (abs(f[k] - c["peak"]) > .02 or k < cfg["near_bins"]
            or k + cfg["near_bins"] >= len(f)):
        c["conflict"] = True
        return
    if c["axis"] is None:
        c["axis"] = f.copy()
    elif not np.array_equal(c["axis"], f):
        c["conflict"] = True
        return
    near = slice(k - cfg["near_bins"], k + cfg["near_bins"] + 1)
    tolerance = min(.002, hop / 4)
    for side, anchor, direction in (("pre", c["start"] - hop/2, -1),
                                    ("post", c["end"] + hop/2, 1)):
        indices = np.rint((t - anchor) / hop * direction)
        aligned = np.abs(t - anchor - direction * indices * hop) <= tolerance
        in_window = ((t-anchor)*direction >= -hop/2) & ((t-anchor)*direction < (c["n"]-.5)*hop)
        if np.any(in_window & ~aligned):
            c["conflict"] = True
        selected = np.flatnonzero((indices >= 0) & (indices < c["n"]) & aligned)
        if not len(selected):
            continue
        excess = a["power_db_x10"][selected].astype(np.float32)/10 - a["noise_dbfs"][selected, None]
        if not np.isfinite(excess).all():
            raise ValueError("nonfinite spectral excess")
        strong = excess >= cfg["strong_excess_db"]
        maxima = excess.argmax(axis=1)
        for j, i in enumerate(selected):
            key = int(indices[i])
            if key in c[side]:
                c["conflict"] = True
                continue
            clean = bool(a["valid"][i] and not a["broadband"][i]
                         and a["segment"][i] == c["segment"]
                         and strong[j].mean() < cfg["broad_fraction"])
            trace = None
            m = maxima[j]
            if (clean and abs(f[m] - c["peak"]) <= cfg["track_window_hz"]
                    and excess[j, m] >= cfg["track_excess_db"]):
                trace = float(f[m])
            c[side][key] = (clean, strong[j, near].copy(), trace)


def track(c, hop, bin_hz):
    cfg = PARAMETERS
    if c["end"] - c["start"] > cfg["track_max_event_s"]:
        return None
    samples = []
    for side, direction, offset in (("pre", -1, 0.),
                                    ("post", 1, c["end"] - c["start"])):
        buckets = {}
        for i, (clean, _, frequency) in c[side].items():
            if clean:
                buckets.setdefault(math.floor(i * hop / cfg["track_bucket_s"]), []).append((i, frequency))
        local = []
        for entries in buckets.values():
            good = [(i, f) for i, f in entries if f is not None]
            if len(good) < max(1, math.ceil(cfg["track_min_bucket_fraction"] * cfg["track_bucket_s"] / hop)):
                continue
            local.append((offset + direction * (np.median([i for i, _ in good]) + .5)*hop,
                          np.median([f for _, f in good])))
        if len(local) < cfg["track_min_buckets_each_side"]:
            return None
        samples.extend(local)
    xy = np.array(samples)
    x, y = xy[:, 0], xy[:, 1]
    slope, intercept = np.polyfit(x, y, 1)
    inlier = np.abs(y - (slope*x + intercept)) <= cfg["track_max_residual_bins"]*bin_hz
    fraction = float(inlier.mean())
    # These are descriptive regression statistics, not a velocity estimate.
    predicted_at_event = intercept + slope*(c["end"]-c["start"])/2
    matches = (abs(slope) >= cfg["track_min_slope_hz_s"]
               and fraction >= cfg["track_min_inlier_fraction"]
               and abs(slope)*np.ptp(x) >= cfg["track_min_span_bins"]*bin_hz
               and abs(predicted_at_event-c["peak"]) <= cfg["track_max_residual_bins"]*bin_hz)
    return float(slope), fraction, len(samples), bool(matches)


def summarize(c, hop, bin_hz):
    cfg = PARAMETERS
    r = c["result"]
    valid = {s: [entry[1] for entry in c[s].values() if entry[0]]
             for s in ("pre", "post")}
    r["expected_frames_per_side"] = c["n"]
    for s, frames in valid.items():
        r[s+"_clean_frames"] = len(frames)
        r[s+"_coverage"] = len(frames)/c["n"]
        if frames:
            r[s+"_near_occupancy"] = float(np.any(frames, axis=1).mean())
    if c["conflict"]:
        r["reason"] = "overlap_or_incompatible_axis"
    elif r["quality"] != "candidate":
        r["reason"] = "flagged_live_event"
    elif min(r["pre_coverage"], r["post_coverage"]) >= cfg["minimum_clean_coverage"]:
        both = np.minimum(np.mean(valid["pre"], axis=0), np.mean(valid["post"], axis=0))
        i = int(np.argmax(both))
        k = int(np.argmin(np.abs(c["axis"] - c["peak"])))
        r.update(shared_persistent_bin_hz=float(c["axis"][k-cfg["near_bins"]+i]),
                 shared_persistent_fraction=float(both[i]))
        t = track(c, hop, bin_hz)
        if t:
            r.update(track_slope_hz_s=t[0], track_inlier_fraction=t[1], track_buckets=t[2])
        persistent = both[i] >= cfg["persistent_fraction"]
        drifting = t is not None and t[3]
        if persistent and drifting:
            r["reason"] = "conflicting_context_evidence"
        elif persistent:
            r.update(context_suggestion="persistent_narrowband_like", reason="shared_stationary_bin")
        elif drifting:
            r.update(context_suggestion="drifting_track_like", reason="coherent_drift_before_and_after")
        else:
            r["reason"] = "no_specific_context_pattern"
    return r


def associate(candidates, bin_hz):
    """Descriptive nearby IDs; never merge, count, or identify events."""
    groups = sorted(candidates, key=lambda c: (c["segment"], c["start"], c["end"]))
    for i, a in enumerate(groups):
        neighbors = []
        for b in groups[i+1:]:
            if b["segment"] != a["segment"] or b["start"]-a["end"] > PARAMETERS["neighbor_gap_s"]:
                break
            if (b["start"] >= a["end"]
                    and abs(b["peak"]-a["peak"]) <= PARAMETERS["neighbor_bins"]*bin_hz + .02):
                neighbors.append(b)
        for b in neighbors:
            a.setdefault("nearby", []).append(b["result"]["id"])
            b.setdefault("nearby", []).append(a["result"]["id"])
    for c in groups:
        c["result"]["nearby_candidate_ids"] = ";".join(sorted(c.get("nearby", [])))


def run(session, output, allow_simulation=False):
    session, output = Path(session).resolve(), Path(output).resolve()
    if not session.is_dir() or output == session or session in output.parents or output.exists():
        raise ValueError("require existing source and a fresh output directory outside it")
    meta_raw, events_raw = (read_small(session / k) for k in ("session.json", "events.csv"))
    meta = json.loads(meta_raw, parse_constant=reject_nonfinite)
    if not isinstance(meta, dict) or meta.get("version") not in {"1.0.0", "1.1.0", "1.1.1", "1.2.0-dev"}:
        raise ValueError("unsupported detector metadata version")
    simulation = bool(meta.get("simulation", False)) or session.name.endswith("_SIM")
    if simulation and not allow_simulation:
        raise ValueError("synthetic session requires --allow-simulation")
    hop, bin_hz = (float(meta[k]) for k in ("hop_s", "bin_hz"))
    if not all(math.isfinite(x) and x > 0 for x in (hop, bin_hz)):
        raise ValueError("invalid hop or bin spacing")
    candidates = [candidate(row, session.name, meta["version"], hop) for row in event_rows(events_raw)]
    spectra = session / "spectra"
    if spectra.resolve() != spectra or not spectra.is_dir():
        raise ValueError("continuous spectra directory missing or symlinked")
    inputs = []
    paths = sorted(p for p in spectra.iterdir() if re.fullmatch(r"S[0-9]+\.npz", p.name))
    for path in paths:
        entry = {"path": "spectra/"+path.name, "status": "unavailable"}
        affected = []
        try:
            if path.resolve() != path or not path.is_file():
                raise ValueError("archive symlinked or missing")
            raw = read_small(path)
            entry["sha256"] = sha(raw)
            t = archive_header(raw)
            affected = [c for c in candidates if
                        t[-1] >= c["start"]-PARAMETERS["window_s"]-.002
                        and t[0] <= c["end"]+PARAMETERS["window_s"]+.002]
            if affected:
                a = archive_arrays(raw, t, hop, bin_hz)
                for c in affected:
                    collect(c, a, hop)
            entry["status"] = "read" if affected else "header_only"
        except (OSError, ValueError, TypeError, KeyError, OverflowError, zipfile.BadZipFile, EOFError) as error:
            entry["reason"] = str(error)
            for c in affected:
                c["conflict"] = True
        inputs.append(entry)
    # Unknown time bounds in corrupt inputs could overlap any candidate.
    # Do not publish positive hints when any archive is unavailable.
    incomplete = any(e["status"] == "unavailable" for e in inputs)
    associate(candidates, bin_hz)
    rows = [summarize(c, hop, bin_hz) for c in candidates]
    if incomplete:
        for r in rows:
            r.update(context_suggestion="unknown", reason="incomplete_archive_inventory")
    if (read_small(session/"session.json") != meta_raw or read_small(session/"events.csv") != events_raw
            or paths != sorted(p for p in spectra.iterdir() if re.fullmatch(r"S[0-9]+\.npz", p.name))):
        raise ValueError("source inventory changed during analysis")
    output.mkdir(parents=True, exist_ok=False)
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = buffer.getvalue().encode("utf-8")
    (output/"context.csv").write_bytes(data)
    manifest = {
        "schema_version": 1, "context_version": VERSION,
        "code_sha256": {name: sha(Path(__file__).with_name(name).read_bytes())
                        for name in ("classify_context.py", "classify.py", "observation.py")},
        "executed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "session_id": session.name, "detector_version": meta["version"],
        "simulation": simulation, "python_version": sys.version, "numpy_version": np.__version__,
        "parameters": PARAMETERS, "candidate_count": len(rows),
        "input_sha256": {"session.json": sha(meta_raw), "events.csv": sha(events_raw)},
        "archive_inputs": inputs, "inventory_incomplete": incomplete,
        "output_sha256": {"context.csv": sha(data)},
        "suggestion_counts": {label: sum(r["context_suggestion"] == label for r in rows)
                              for label in ("unknown", "persistent_narrowband_like", "drifting_track_like")},
        "scope": "experimental context only; no event merging, manual labels or physical confirmation",
    }
    tmp = output/"manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    tmp.replace(output/"manifest.json")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--closed-copy", required=True, action="store_true")
    parser.add_argument("--allow-simulation", action="store_true")
    args = parser.parse_args()
    try:
        manifest = run(args.session, args.output_dir, args.allow_simulation)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        parser.exit(1, f"Context analysis failed: {error}\n")
    print(json.dumps(manifest["suggestion_counts"], sort_keys=True))
    print("Experimental context hints only; no event merging or confirmed meteors.")


if __name__ == "__main__":
    main()
