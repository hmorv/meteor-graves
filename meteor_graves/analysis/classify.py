#!/usr/bin/env python3
"""Experimental offline morphology suggestions for recorded candidates."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import zipfile

import numpy as np

from observation import parse_utc, reject_nonfinite

VERSION = "0.1.0"
PARAMETERS = {
    "strong_excess_db": 8.0,
    "context_window_s": 0.5,
    "min_pre_s": 0.4,
    "min_post_s": 0.15,
    "min_event_frames": 4,
    "near_peak_bins": 2,
    "persistent_fraction": 0.6,
    "quiet_fraction": 0.2,
    "broad_fraction": 0.2,
    "localized_fraction": 0.8,
    "max_transient_s": 1.0,
}
REQUIRED = {"id", "utc_start", "utc_end", "duration_s", "quality",
            "segment", "spectrogram", "doppler_peak_hz"}
LIMIT_BYTES = 64 * 1024**2
FEATURES = [
    "duration_s", "event_frames", "pre_frames", "post_frames",
    "peak_excess_db", "pre_occupancy", "post_occupancy",
    "localized_fraction", "broad_frame_fraction", "median_strong_occupied_hz",
    "frame_maxima_span_hz",
]
FIELDS = ["session_id", "detector_version", "id", "utc_start", "quality",
          "suggestion", "reason", "archive_status", "archive_sha256", *FEATURES]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_small(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT_BYTES + 1)
    if len(data) > LIMIT_BYTES:
        raise ValueError("input file exceeds 64 MiB limit")
    return data


def event_rows(raw):
    text = raw.decode("utf-8-sig")
    if not text.endswith(("\n", "\r")):
        raise ValueError("events.csv has an incomplete trailing record")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if (not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames))
            or not REQUIRED.issubset(reader.fieldnames)):
        raise ValueError("events.csv missing required columns")
    rows = list(reader)
    ids = set()
    for row in rows:
        ident = row.get("id")
        if (None in row or any(v is None for v in row.values())
                or not ident or not re.fullmatch(r"E[0-9]+", ident)
                or ident in ids):
            raise ValueError("invalid or duplicate event ID or incomplete row")
        ids.add(ident)
    return rows


def load_arrays(raw):
    # Bound expanded array bytes as well as compressed input size.
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(item.file_size for item in archive.infolist()) > LIMIT_BYTES:
            raise ValueError("expanded archive exceeds 64 MiB limit")
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("duplicate archive member")
    keys = ("utc_unix", "doppler_axis_hz", "power_db_x10",
            "noise_dbfs", "valid", "broadband", "segment")
    with np.load(io.BytesIO(raw), allow_pickle=False) as archive:
        return {key: archive[key] for key in keys}


def analyze(row, arrays, hop, bin_hz):
    """Return descriptive features and a conservative rule-based suggestion."""
    cfg = PARAMETERS
    t, f, p, noise, valid, broad, seg = (
        arrays[key] for key in ("utc_unix", "doppler_axis_hz", "power_db_x10",
                               "noise_dbfs", "valid", "broadband", "segment"))
    if (t.ndim != 1 or f.ndim != 1 or not len(t) or len(f) < 5
            or p.shape != (len(t), len(f))
            or p.dtype != np.int16
            or any(a.shape != t.shape for a in (noise, valid, broad, seg))
            or valid.dtype != np.bool_ or broad.dtype != np.bool_
            or seg.dtype.kind not in "iu"
            or any(a.dtype.kind not in "fiu" or not np.isfinite(a).all()
                   for a in (t, f, noise))
            or not np.allclose(np.diff(t), hop, rtol=0, atol=0.0001)
            or not np.allclose(np.diff(f), bin_hz, rtol=0, atol=0.001)):
        raise ValueError("incompatible array shapes, types, axes or frame continuity")
    start = parse_utc(row["utc_start"]).timestamp()
    end = parse_utc(row["utc_end"]).timestamp()
    duration = float(row["duration_s"])
    peak = float(row["doppler_peak_hz"])
    segment = int(row["segment"])
    if (not all(math.isfinite(x) for x in (start, end, duration, peak))
            or duration <= 0 or end <= start or abs(end - start - duration) > .002
            or not np.all(seg == segment)
            or peak < f[0] - .02 or peak > f[-1] + .02):
        raise ValueError("event metadata inconsistent with spectral archive")
    inside = (t >= start) & (t < end)
    if (not inside.any() or not valid[inside].all()
            or abs(t[inside][0] - (start + hop / 2)) > .002
            or abs(t[inside][-1] - (end - hop / 2)) > .002):
        raise ValueError("event interval missing or contains invalid frames")

    # This is excess above archived global noise, not the live per-bin SNR.
    excess = p.astype(np.float32) / 10 - noise[:, None]
    if not np.isfinite(excess).all():
        raise ValueError("nonfinite spectral excess")
    strong = excess >= cfg["strong_excess_db"]
    k = int(np.argmin(np.abs(f - peak)))
    near = np.abs(np.arange(len(f)) - k) <= cfg["near_peak_bins"]
    pre = (t < start) & (t >= start - cfg["context_window_s"]) & valid
    post = (t >= end) & (t < end + cfg["context_window_s"]) & valid
    here = strong[:, near].any(axis=1)
    maxima = np.argmax(excess[inside], axis=1)
    localized = float(np.mean(near[maxima] & here[inside]))
    wide = (np.mean(strong[inside], axis=1) >= cfg["broad_fraction"]) | broad[inside]

    def occupancy(mask):
        return float(np.mean(here[mask])) if mask.any() else None

    pre_occ, post_occ = occupancy(pre), occupancy(post)
    values = {
        "duration_s": duration,
        "event_frames": int(inside.sum()),
        "pre_frames": int(pre.sum()),
        "post_frames": int(post.sum()),
        "peak_excess_db": float(np.max(excess[inside])),
        "pre_occupancy": pre_occ,
        "post_occupancy": post_occ,
        "localized_fraction": localized,
        "broad_frame_fraction": float(np.mean(wide)),
        "median_strong_occupied_hz": float(np.median(strong[inside].sum(axis=1))) * bin_hz,
        "frame_maxima_span_hz": float(np.ptp(f[maxima])),
    }
    context = (pre.sum() * hop >= cfg["min_pre_s"]
               and post.sum() * hop >= cfg["min_post_s"]
               and not broad[pre | post].any())
    if row["quality"] != "candidate":
        suggestion, reason = "unknown", "flagged_live_event"
    elif values["broad_frame_fraction"] >= .5:
        suggestion, reason = "broadband_like", "broad_event_frames"
    elif not context:
        suggestion, reason = "unknown", "insufficient_clean_context"
    elif (pre_occ >= cfg["persistent_fraction"]
          and post_occ >= cfg["persistent_fraction"]
          and localized >= cfg["localized_fraction"]):
        suggestion, reason = "carrier_like", "same_band_before_and_after"
    elif (inside.sum() >= cfg["min_event_frames"]
          and duration <= cfg["max_transient_s"]
          and pre_occ <= cfg["quiet_fraction"]
          and post_occ <= cfg["quiet_fraction"]
          and localized >= cfg["localized_fraction"]
          and not wide.any()
          and k >= cfg["near_peak_bins"]
          and k < len(f) - cfg["near_peak_bins"]):
        suggestion, reason = "meteor_like", "localized_short_transient"
    else:
        suggestion, reason = "unknown", "ambiguous_morphology"
    return values, suggestion, reason


def run(session, output, allow_simulation=False):
    """Read an explicitly closed copy; produce a new, independent run directory."""
    session, output = Path(session).resolve(), Path(output).resolve()
    if not session.is_dir() or output == session or session in output.parents:
        raise ValueError("output must be outside an existing source session")
    if output.exists():
        raise ValueError("output already exists; choose a fresh analysis directory")
    meta_raw = read_small(session / "session.json")
    event_raw = read_small(session / "events.csv")
    meta = json.loads(meta_raw, parse_constant=reject_nonfinite)
    if not isinstance(meta, dict) or meta.get("version") not in {"1.0.0", "1.1.0", "1.1.1", "1.2.0-dev"}:
        raise ValueError("unsupported detector metadata version")
    simulation = bool(meta.get("simulation", False)) or session.name.endswith("_SIM")
    if simulation and not allow_simulation:
        raise ValueError("synthetic session requires --allow-simulation")
    hop, bin_hz = (float(meta[key]) for key in ("hop_s", "bin_hz"))
    if not all(math.isfinite(x) and x > 0 for x in (hop, bin_hz)):
        raise ValueError("invalid hop or bin spacing")
    rows = event_rows(event_raw)
    results = []
    for row in rows:
        result = dict(session_id=session.name, detector_version=meta["version"],
                      id=row["id"], utc_start=row["utc_start"], quality=row["quality"],
                      suggestion="unknown", archive_status="unavailable")
        try:
            expected = "events/" + row["id"] + ".npz"
            if row["spectrogram"].replace("\\", "/") != expected:
                raise ValueError("unexpected archive reference")
            path = session / expected
            if path.resolve() != path or not path.is_file():
                raise ValueError("archive missing or symlinked")
            raw = read_small(path)
            result["archive_sha256"] = sha(raw)
            features, suggestion, reason = analyze(row, load_arrays(raw), hop, bin_hz)
            result.update(features, suggestion=suggestion, reason=reason, archive_status="ok")
        except (OSError, ValueError, KeyError, TypeError, OverflowError,
                zipfile.BadZipFile, EOFError) as error:
            result["reason"] = f"archive_unavailable: {error}"
        results.append(result)

    if read_small(session / "session.json") != meta_raw or read_small(session / "events.csv") != event_raw:
        raise ValueError("source metadata or events changed during analysis")
    # Exclusive creation; the manifest is the completion marker, written last.
    output.mkdir(parents=True, exist_ok=False)
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(results)
    csv_bytes = buffer.getvalue().encode("utf-8")
    (output / "suggestions.csv").write_bytes(csv_bytes)
    manifest = {
        "schema_version": 1, "classifier_version": VERSION,
        "classifier_sha256": sha(Path(__file__).read_bytes()),
        "executed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "session_id": session.name, "detector_version": meta["version"],
        "simulation": simulation, "numpy_version": np.__version__,
        "python_version": sys.version, "parameters": PARAMETERS,
        "input_sha256": {"session.json": sha(meta_raw), "events.csv": sha(event_raw)},
        "output_sha256": {"suggestions.csv": sha(csv_bytes)},
        "candidate_count": len(results),
        "unavailable_count": sum(r["archive_status"] != "ok" for r in results),
        "suggestion_counts": {label: sum(r["suggestion"] == label for r in results)
                              for label in ("unknown", "meteor_like", "carrier_like", "broadband_like")},
        "scope": "event archive only; not manual review or confirmed meteor counts",
    }
    temporary = output / "manifest.json.tmp"
    temporary.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n",
                         encoding="utf-8")
    temporary.replace(output / "manifest.json")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=Path, help="copy of a closed session")
    parser.add_argument("--output-dir", required=True, type=Path, help="new directory outside input")
    parser.add_argument("--closed-copy", required=True, action="store_true",
                        help="confirm input is a stable copy, not a live session")
    parser.add_argument("--allow-simulation", action="store_true")
    args = parser.parse_args()
    try:
        manifest = run(args.session, args.output_dir, args.allow_simulation)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        parser.exit(1, f"Classification failed: {error}\n")
    print(json.dumps(manifest["suggestion_counts"], sort_keys=True))
    print("Experimental suggestions only; review independently.")


if __name__ == "__main__":
    main()
