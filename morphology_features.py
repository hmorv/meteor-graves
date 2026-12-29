#!/usr/bin/env python3
"""Experimental continuous-spectrum measurements, without classification."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
import datetime as dt
from functools import lru_cache
import io
import json
import math
from pathlib import Path
import re
import sys
import zipfile

import numpy as np

from classify import event_rows, read_small, sha, LIMIT_BYTES
from classify_context import archive_header, archive_arrays
from observation import parse_utc, reject_nonfinite
import morphology_ridge

VERSION = "0.3.0"
SCHEMA_VERSION = 3
PARAMETERS = {
    "context_s": 15.0, "guard_s": .25, "minimum_side_coverage": .95,
    "strong_excess_db": 8.0, "contrast_db": 6.0, "near_bins": 2,
    "persistent_fraction": .6, "broad_fraction": .2,
    "maximum_window_frames": 20000, "maximum_window_bytes": LIMIT_BYTES,
}
IDENTITY = ["session_id", "detector_version", "id", "utc_start", "quality",
            "duration_s", "doppler_peak_hz", "segment"]
COVERAGE = ["expected_event_frames", "expected_side_frames",
            "event_clean_frames", "pre_clean_frames", "post_clean_frames",
            "event_coverage", "pre_coverage", "post_coverage"]
MEASUREMENTS = [
    "pre_near_occupancy", "post_near_occupancy", "shared_near_bin_fraction",
    "shared_persistent_band_count", "persistent_band_spacing_median_hz",
    "persistent_band_spacing_mad_hz", "pre_multiband_occupancy",
    "post_multiband_occupancy", "event_near_excess_peak_db",
    "event_near_excess_occupancy", "event_near_contrast_peak_db",
    "event_near_contrast_occupancy", "event_near_contrast_median_db",
    "event_near_contrast_iqr_db", "event_near_contrast_first_quarter_db",
    "event_near_contrast_last_quarter_db",
]
MEASUREMENTS += morphology_ridge.FIELDS
FIELDS = IDENTITY + ["feature_status", "archive_paths"] + COVERAGE + MEASUREMENTS


def event_grid(row, hop):
    start, end = (parse_utc(row[k]).timestamp() for k in ("utc_start", "utc_end"))
    duration, peak = (float(row[k]) for k in ("duration_s", "doppler_peak_hz"))
    if (not all(math.isfinite(x) for x in (start, end, duration, peak))
            or duration <= 0 or end <= start or abs(end - start - duration) > .002):
        raise ValueError(f"{row['id']}: inconsistent event timestamps")
    n = round((end - start) / hop)
    side = math.floor(PARAMETERS["context_s"] / hop)
    guard = math.ceil(PARAMETERS["guard_s"] / hop)
    if n < 1 or abs(n * hop - (end - start)) > min(.002, hop / 4):
        raise ValueError(f"{row['id']}: event duration not aligned to hop")
    if side < 1 or n + 2 * (side + guard) > PARAMETERS["maximum_window_frames"]:
        raise ValueError(f"{row['id']}: window exceeds supported frame count")
    return start, n, side, guard, peak, int(row["segment"])


def measure(pre, event, post, axis, k, hop):
    """All inputs are clean, noise-referenced dB matrices, in UTC order.

    Context may contain missing frames (omitted, not interpolated). Event
    frames must be complete. No classification or physical identification.
    """
    cfg = PARAMETERS
    near = slice(k - cfg["near_bins"], k + cfg["near_bins"] + 1)
    strong_pre, strong_post = (a >= cfg["strong_excess_db"] for a in (pre, post))
    shared = np.minimum(strong_pre.mean(axis=0), strong_post.mean(axis=0))
    persistent = shared >= cfg["persistent_fraction"]
    # Adjacent persistent FFT bins are one band, not separate carriers.
    edges = np.flatnonzero(np.diff(np.r_[False, persistent, False]))
    bands = list(zip(edges[::2], edges[1::2]))
    centers = [float(axis[lo + int(np.argmax(shared[lo:hi]))]) for lo, hi in bands]
    result = dict(
        pre_near_occupancy=float(strong_pre[:, near].any(axis=1).mean()),
        post_near_occupancy=float(strong_post[:, near].any(axis=1).mean()),
        shared_near_bin_fraction=float(shared[near].max()),
        shared_persistent_band_count=len(bands),
    )
    if len(bands) >= 2:
        for name, mask in (("pre", strong_pre), ("post", strong_post)):
            simultaneous = np.zeros(len(mask), dtype=int)
            for lo, hi in bands:
                simultaneous += mask[:, lo:hi].any(axis=1)
            result[name + "_multiband_occupancy"] = float((simultaneous >= 2).mean())
    if len(bands) >= 3:
        spacing = np.diff(centers)
        median = np.median(spacing)
        result.update(persistent_band_spacing_median_hz=float(median),
                      persistent_band_spacing_mad_hz=float(np.median(np.abs(spacing - median))))
    # Compare against both sides independently; use the larger median per
    # bin, so a change in background is not automatically a transient.
    background = np.maximum(np.median(pre, axis=0), np.median(post, axis=0))
    raw_near = event[:, near].max(axis=1)
    contrast_near = (event[:, near] - background[near]).max(axis=1)
    q25, q75 = np.percentile(contrast_near, [25, 75])
    result.update(event_near_excess_peak_db=float(raw_near.max()),
                  event_near_excess_occupancy=float((raw_near >= cfg["strong_excess_db"]).mean()),
                  event_near_contrast_peak_db=float(contrast_near.max()),
                  event_near_contrast_occupancy=float((contrast_near >= cfg["contrast_db"]).mean()),
                  event_near_contrast_median_db=float(np.median(contrast_near)),
                  event_near_contrast_iqr_db=float(q75 - q25))
    if len(event) >= 4:
        quarter = len(event) // 4
        result.update(event_near_contrast_first_quarter_db=float(np.median(contrast_near[:quarter])),
                      event_near_contrast_last_quarter_db=float(np.median(contrast_near[-quarter:])))
    result.update(morphology_ridge.measure(event, background, axis, k, hop,
                                           cfg["strong_excess_db"], cfg["contrast_db"],
                                           cfg["near_bins"]))
    return result


def window_features(row, grid, hop, arrays, include_review_long=False):
    """Align continuous chunks to the event-centred grid without filling gaps."""
    start, n, side, guard, peak, segment = grid
    cfg = PARAMETERS
    count = n + 2 * (side + guard)
    offset = side + guard
    result = dict(expected_event_frames=n, expected_side_frames=side,
                  feature_status="no_archive")
    requested = np.ones(count, dtype=bool)
    requested[side:offset] = False
    requested[offset+n:offset+n+guard] = False
    axis = matrix = None
    seen = np.zeros(count, dtype=bool)
    clean = np.zeros(count, dtype=bool)
    anchor = start + hop / 2
    tolerance = min(.002, hop / 4)
    conflict = None
    for a in arrays:
        f, t = a["doppler_axis_hz"], a["utc_unix"]
        rel = (t - anchor) / hop + offset
        positions = np.flatnonzero((rel >= -.5) & (rel < count - .5))
        slots = np.rint(rel[positions]).astype(int)
        positions, slots = positions[requested[slots]], slots[requested[slots]]
        if not len(slots):
            continue
        if axis is None:
            axis = f
            if count * len(f) * np.dtype(np.float32).itemsize > cfg["maximum_window_bytes"]:
                return dict(result, feature_status="window_too_large")
            matrix = np.zeros((count, len(f)), dtype=np.float32)
        elif not np.array_equal(axis, f):
            conflict = "incompatible_frequency_axis"
            break
        if np.any(np.abs(rel[positions] - slots) * hop > tolerance):
            conflict = "unaligned_time_grid"
            break
        if seen[slots].any() or len(np.unique(slots)) != len(slots):
            conflict = "overlapping_archive_frames"
            break
        seen[slots] = True
        excess = a["power_db_x10"][positions].astype(np.float32)/10 - a["noise_dbfs"][positions, None]
        if not np.isfinite(excess).all():
            conflict = "nonfinite_spectral_excess"
            break
        good = (a["valid"][positions] & ~a["broadband"][positions]
                & (a["segment"][positions] == segment)
                & ((excess >= cfg["strong_excess_db"]).mean(axis=1) < cfg["broad_fraction"]))
        clean[slots[good]] = True
        matrix[slots[good]] = excess[good]
    if conflict:
        return dict(result, feature_status=conflict)
    slices = {"pre": slice(0, side), "event": slice(offset, offset+n),
              "post": slice(offset+n+guard, count)}
    for name, bounds in slices.items():
        valid = clean[bounds]
        result[name + "_clean_frames"] = int(valid.sum())
        result[name + "_coverage"] = float(valid.mean())
    if axis is None:
        return result
    # review_long is a duration-based live review flag, not a frame-validity
    # statement. Only explicit offline measurement opt-in admits that flag;
    # all original data-quality gates below still apply and quality is kept.
    if row["quality"] != "candidate" and not (include_review_long and row["quality"] == "review_long"):
        return dict(result, feature_status="flagged_live_event")
    if result["event_coverage"] != 1:
        return dict(result, feature_status="incomplete_event")
    if min(result["pre_coverage"], result["post_coverage"]) < cfg["minimum_side_coverage"]:
        return dict(result, feature_status="insufficient_context")
    k = int(np.argmin(np.abs(axis - peak)))
    if (abs(axis[k] - peak) > .02 or k < cfg["near_bins"]
            or k + cfg["near_bins"] >= len(axis)):
        return dict(result, feature_status="peak_off_grid_or_edge")
    result.update(measure(*(matrix[slices[name]][clean[slices[name]]]
                            for name in ("pre", "event", "post")), axis, k, hop),
                  feature_status="ok")
    return result


def inventory_paths(spectra):
    return sorted(p for p in spectra.iterdir() if re.fullmatch(r"S[0-9]+\.npz", p.name))


def signature(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError("archive missing or symlinked: " + path.name)
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns, stat.st_ino


def run(session, output, allow_simulation=False, event_ids=None, include_review_long=False):
    session, output = Path(session).resolve(), Path(output).resolve()
    if (not session.is_dir() or output.exists() or output == session
            or session in output.parents or output in session.parents):
        raise ValueError("require existing source and fresh separate output directory")
    meta_raw, events_raw = (read_small(session / k) for k in ("session.json", "events.csv"))
    meta = json.loads(meta_raw, parse_constant=reject_nonfinite)
    if not isinstance(meta, dict) or meta.get("version") not in {"1.0.0", "1.1.0", "1.1.1", "1.2.0-dev"}:
        raise ValueError("unsupported detector version")
    simulation = bool(meta.get("simulation", False)) or session.name.endswith(("_SIM", "_TEST"))
    if simulation and not allow_simulation:
        raise ValueError("synthetic/test session requires --allow-simulation")
    hop, spacing = (float(meta[k]) for k in ("hop_s", "bin_hz"))
    if not all(math.isfinite(x) and x > 0 for x in (hop, spacing)):
        raise ValueError("invalid hop or bin spacing")
    rows = event_rows(events_raw)
    if event_ids is not None:
        ids = set(event_ids)
        if not ids or not ids.issubset({r["id"] for r in rows}) or len(ids) != len(event_ids):
            raise ValueError("unknown, empty or duplicate selected event IDs")
        rows = [r for r in rows if r["id"] in ids]
    candidates = [(r, event_grid(r, hop)) for r in rows]
    spectra = session / "spectra"
    if spectra.resolve() != spectra or not spectra.is_dir():
        raise ValueError("continuous spectra directory missing or symlinked")
    paths = inventory_paths(spectra)
    inputs, signatures = [], {}
    # Unknown time bounds in unreadable headers can invalidate any window;
    # abort instead of silently publishing misleading feature values.
    for path in paths:
        sig = signature(path)
        raw = read_small(path)
        t = archive_header(raw)
        if signature(path) != sig:
            raise ValueError("source changed while indexing: " + path.name)
        signatures[path] = sig
        inputs.append(dict(path="spectra/" + path.name, sha256=sha(raw),
                           first_utc_unix=float(t[0]), last_utc_unix=float(t[-1]), frames=len(t)))
    indexed = sorted(inputs, key=lambda e: e["first_utc_unix"])
    starts = [e["first_utc_unix"] for e in indexed]
    ends = []
    for e in indexed:
        ends.append(max(ends[-1] if ends else -math.inf, e["last_utc_unix"]))
    hashes = {e["path"]: e["sha256"] for e in inputs}

    @lru_cache(maxsize=2)
    def load(relative):
        path = session / relative
        raw = read_small(path)
        if signature(path) != signatures[path] or sha(raw) != hashes[relative]:
            raise ValueError("source archive changed: " + relative)
        return archive_arrays(raw, archive_header(raw), hop, spacing)

    results = []
    for row, grid in sorted(candidates, key=lambda pair: pair[1][0]):
        start, n, side, guard, _, _ = grid
        lo = start - (side + guard) * hop - .002
        hi = start + (n + side + guard) * hop + .002
        candidates_in_window = indexed[bisect_left(ends, lo):bisect_right(starts, hi)]
        selected = [e["path"] for e in candidates_in_window if e["last_utc_unix"] >= lo]
        result = {k: row[k] for k in IDENTITY if k in row}
        result.update(session_id=session.name, detector_version=meta["version"],
                      archive_paths=";".join(selected))
        result.update(window_features(row, grid, hop, (load(p) for p in selected), include_review_long))
        results.append(result)
    if (paths != inventory_paths(spectra) or any(signature(p) != signatures[p] for p in paths)
            or read_small(session/"session.json") != meta_raw or read_small(session/"events.csv") != events_raw):
        raise ValueError("source changed during analysis")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(results)
    data = buffer.getvalue().encode("utf-8")
    manifest = dict(schema_version=SCHEMA_VERSION, feature_version=VERSION,
                    executed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                    session_id=session.name, detector_version=meta["version"], simulation=simulation,
                    python_version=sys.version, numpy_version=np.__version__, parameters=PARAMETERS,
                    ridge_parameters=morphology_ridge.PARAMETERS,
                    include_review_long=include_review_long,
                    allowed_live_qualities=["candidate", "review_long"] if include_review_long else ["candidate"],
                    review_long_selected_count=sum(r["quality"] == "review_long" for r in results),
                    review_long_measured_count=sum(r["quality"] == "review_long" and r["feature_status"] == "ok" for r in results),
                    hop_s=hop, bin_hz=spacing, candidate_count=len(results),
                    selected_event_ids=None if event_ids is None else sorted(event_ids),
                    feature_status_counts=dict(Counter(r["feature_status"] for r in results)),
                    ridge_status_counts=dict(Counter(r.get("ridge_status", "not_evaluated") for r in results)),
                    input_sha256={"session.json": sha(meta_raw), "events.csv": sha(events_raw)},
                    archive_inputs=inputs,
                    code_sha256={name: sha(Path(__file__).with_name(name).read_bytes()) for name in
                                 ("morphology_features.py", "morphology_ridge.py", "classify.py", "classify_context.py", "observation.py")},
                    output_sha256={"morphology_features.csv": sha(data)},
                    scope="experimental measurements only; no classifications or physical confirmation")
    output.mkdir(parents=True, exist_ok=False)
    (output/"morphology_features.csv").write_bytes(data)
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
    parser.add_argument("--include-review-long", action="store_true",
                        help="Opt in to offline measurements of clean review_long events; preserve live flags")
    parser.add_argument("--event-id", action="append", dest="event_ids",
                        help="Select a candidate; repeat for multiple IDs (default: all)")
    args = parser.parse_args()
    try:
        manifest = run(args.session, args.output_dir, args.allow_simulation, args.event_ids, args.include_review_long)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, OverflowError,
            zipfile.BadZipFile, EOFError) as error:
        parser.exit(1, f"Morphology measurement failed: {error}\n")
    print(json.dumps(manifest["feature_status_counts"], sort_keys=True))
    print(json.dumps(manifest["ridge_status_counts"], sort_keys=True))
    print("Measurements only; no classification changes.")


if __name__ == "__main__":
    main()
