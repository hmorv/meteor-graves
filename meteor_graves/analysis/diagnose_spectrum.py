#!/usr/bin/env python3
"""Read-only diagnostic of frozen v0.2 decisions on stable closed copies."""
import argparse
from collections import Counter
import csv
import datetime as dt
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

import classify
import classify_combined as combined
import classify_v2 as v2
from observation import parse_utc

VERSION = "0.1.0"
CLEAN_GATES = (
    "peak_not_edge", "peak_on_grid", "pre_duration", "post_duration",
    "no_broadband_flag", "no_wide_frame", "all_context_valid",
    "localized_fraction", "total_strong_width",
)
OTHER_GATES = (
    "specific_context_absent", "no_nearby_candidates", "context_near_quiet",
    "local_pre_quiet", "short_frame_count", "all_maxima_localized",
    "short_peak", "local_post_quiet", "extended_frame_count",
    "extended_duration", "extended_peak", "tail_faded", "event_decay",
    "tail_decay",
)
GATES = CLEAN_GATES + OTHER_GATES
MEASUREMENTS = (
    "local_pre_frames", "local_post_frames", "local_invalid_frames",
    "local_broadband_frames", "local_wide_frames", "event_localized_fraction",
    "component_active_frames", "component_active_fraction",
    "component_median_bins", "component_max_bins", "component_median_width_hz",
    "outside_component_median_bins_active", "outside_component_max_bins_active",
    "component_seed_span_hz", "component_multiple_runs_fraction_active",
)
FIELDS = [*v2.FIELDS, "diagnostic_status", "eligible_v2", "context_reason",
          "context_pre_coverage", "context_post_coverage", "nearby_candidate_ids",
          "clean_gate_failures", *("gate_" + k for k in GATES), *MEASUREMENTS]


def gate_value(value):
    return "not_evaluable" if value is None else "pass" if value else "fail"


def component_features(excess, axis, k, spacing):
    """Measure a per-frame contiguous strong run around the local seed.

    The seed is the strongest bin within +/- the frozen peak neighborhood.
    Expand to the full contiguous above-threshold run, without bridging holes.
    This is not a time-linked ridge, fitted bandwidth, or source identification.
    """
    cfg = v2.PARAMETERS
    near = np.flatnonzero(np.abs(np.arange(len(axis)) - k) <= cfg["near_bins"])
    strong = excess >= cfg["strong_excess_db"]
    widths, outside, seeds, multiple = [], [], [], []
    for frame, mask in zip(excess, strong):
        seed = int(near[np.argmax(frame[near])])
        if not mask[seed]:
            continue
        lo = hi = seed
        while lo > 0 and mask[lo - 1]:
            lo -= 1
        while hi + 1 < len(mask) and mask[hi + 1]:
            hi += 1
        width = hi - lo + 1
        widths.append(width)
        outside.append(int(mask.sum()) - width)
        seeds.append(float(axis[seed]))
        multiple.append(outside[-1] > 0)
    active = len(widths)
    result = dict(component_active_frames=active,
                  component_active_fraction=active / len(excess))
    if active:
        result.update(component_median_bins=float(np.median(widths)),
                      component_max_bins=max(widths),
                      component_median_width_hz=float(np.median(widths)) * spacing,
                      outside_component_median_bins_active=float(np.median(outside)),
                      outside_component_max_bins_active=max(outside),
                      component_seed_span_hz=max(seeds) - min(seeds),
                      component_multiple_runs_fraction_active=sum(multiple) / active)
    return result


def diagnose(row, arrays, hop, spacing, frozen, context):
    cfg = v2.PARAMETERS
    old, feat, clean, all_localized = v2.local_features(row, arrays, hop, spacing)
    t, f = arrays["utc_unix"], arrays["doppler_axis_hz"]
    start, end = (parse_utc(row[name]).timestamp() for name in ("utc_start", "utc_end"))
    k = int(np.argmin(np.abs(f - float(row["doppler_peak_hz"]))))
    inside = (t >= start) & (t < end)
    window = (t >= start - cfg["local_context_s"]) & (t < end + cfg["local_context_s"])
    pre = window & (t < start) & arrays["valid"]
    post = window & (t >= end) & arrays["valid"]
    selected = pre | inside | post
    excess = arrays["power_db_x10"].astype(np.float32)/10 - arrays["noise_dbfs"][:, None]
    wide = (excess >= cfg["strong_excess_db"]).mean(axis=1) >= cfg["broad_fraction"]
    gates = dict(
        peak_not_edge=k >= cfg["near_bins"] and k+cfg["near_bins"] < len(f),
        peak_on_grid=abs(f[k] - float(row["doppler_peak_hz"])) <= .02,
        pre_duration=pre.sum()*hop >= cfg["min_pre_s"],
        post_duration=post.sum()*hop >= cfg["min_post_s"],
        no_broadband_flag=not arrays["broadband"][selected].any(),
        no_wide_frame=not wide[selected].any(),
        all_context_valid=bool(arrays["valid"][window].all()),
        localized_fraction=old["localized_fraction"] >= cfg["min_localized_fraction"],
        total_strong_width=feat["median_strong_bins"] <= cfg["max_median_strong_bins"],
    )
    if bool(all(gates.values())) != clean:
        raise ValueError("diagnostic cleanliness gates disagree with frozen code")
    occupancies = [v2.finite_fraction(context[x]) for x in
                   ("pre_near_occupancy", "post_near_occupancy")]
    feat.update(context_pre_near_occupancy=occupancies[0],
                context_post_near_occupancy=occupancies[1])
    baseline = dict(combined_suggestion=frozen["v1_suggestion"],
                    combined_reason=frozen["v1_reason"])
    if v2.decide(row, baseline, context, old, feat, clean, all_localized) != (
            frozen["v2_suggestion"], frozen["v2_reason"]):
        raise ValueError("diagnostic replay decision differs from frozen result")
    n = old["event_frames"]
    post_end = feat["post_end_median_db"]
    tail_faded = None if post_end is None else (
        post_end < cfg["strong_excess_db"] and feat["peak_to_post_end_db"] >= cfg["decay_min_db"])
    def quiet(value):
        return None if value is None else value <= cfg["quiet_fraction"]
    gates.update(
        specific_context_absent=context["reason"] == "no_specific_context_pattern",
        no_nearby_candidates=not bool(context["nearby_candidate_ids"]),
        context_near_quiet=all(x is not None and x <= cfg["max_context_near_occupancy"] for x in occupancies),
        local_pre_quiet=quiet(feat["local_pre_occupancy"]),
        short_frame_count=cfg["short_min_frames"] <= n <= cfg["short_max_frames"],
        all_maxima_localized=all_localized,
        short_peak=feat["near_peak_db"] >= cfg["short_min_peak_db"],
        local_post_quiet=quiet(feat["local_post_occupancy"]),
        extended_frame_count=n >= cfg["extended_min_frames"],
        extended_duration=old["duration_s"] <= cfg["extended_max_s"],
        extended_peak=feat["near_peak_db"] >= cfg["extended_min_peak_db"],
        tail_faded=tail_faded,
        event_decay=feat["near_peak_db"]-feat["late_event_median_db"] >= cfg["decay_min_db"],
        tail_decay=None if feat["local_post_occupancy"] is None or tail_faded is None
        else feat["local_post_occupancy"] > cfg["quiet_fraction"] and tail_faded,
    )
    result = {"gate_"+name: gate_value(gates[name]) for name in GATES}
    result.update(clean_gate_failures=";".join(name for name in CLEAN_GATES if not gates[name]),
                  local_pre_frames=int(pre.sum()), local_post_frames=int(post.sum()),
                  local_invalid_frames=int((window & ~arrays["valid"]).sum()),
                  local_broadband_frames=int((selected & arrays["broadband"]).sum()),
                  local_wide_frames=int((selected & wide).sum()),
                  event_localized_fraction=old["localized_fraction"])
    result.update(component_features(excess[inside], f, k, spacing))
    return result


def read_table(raw, fields):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != fields or not raw.endswith(b"\n"):
        raise ValueError("unexpected CSV schema or incomplete table")
    rows = {}
    for row in reader:
        if None in row or any(x is None for x in row.values()) or row["id"] in rows:
            raise ValueError("incomplete or duplicate candidate record")
        rows[row["id"]] = row
    return rows


def verify_replay(stored, replay):
    if set(stored) != set(replay):
        raise ValueError("frozen and replay candidate inventories differ")
    # Cross-platform floating point fit/rounding can differ slightly; labels,
    # reasons, identities, missing values and exact discrete fields cannot.
    for ident, row in stored.items():
        for key in v2.FIELDS:
            a, b = row[key], replay[ident][key]
            if key in v2.EXTRA_FEATURES and key not in {
                    "same_bin_session_count", "nearby_frequency_count_60s"} and a and b:
                if math.isclose(float(a), float(b), rel_tol=1e-7, abs_tol=1e-6):
                    continue
            elif a == b:
                continue
            raise ValueError(f"{ident}: frozen replay mismatch in {key}")


def run(session, morphology, context, refinement, output, allow_simulation=False):
    session, morphology, context, refinement, output = (
        Path(p).resolve() for p in (session, morphology, context, refinement, output))
    sources = (session, morphology, context, refinement)
    if (len(set(sources)) != 4 or any(p in q.parents for p in sources for q in sources)
            or not all(p.is_dir() for p in sources) or output.exists()
            or any(output == p or p in output.parents or output in p.parents for p in sources)):
        raise ValueError("require separate inputs and a fresh output directory")
    files = ("manifest.json", "comparison.csv", "frequency_bins.csv")
    raw = {name: classify.read_small(refinement/name) for name in files}
    man = combined.decode_json(raw["manifest.json"])
    if man.get("output_sha256") != {n: classify.sha(raw[n]) for n in files[1:]}:
        raise ValueError("frozen refinement output checksum mismatch")
    stored = read_table(raw["comparison.csv"], v2.FIELDS)

    # Run the unchanged v0.2 implementation in scratch. It verifies upstream,
    # archive inventory and event hashes before yielding a complete replay.
    with tempfile.TemporaryDirectory(prefix="meteor-diagnostic-") as tmp:
        target = Path(tmp)/"replay"
        replay_man = v2.run(session, morphology, context, target, allow_simulation)
        for key, value in replay_man.items():
            if key not in {"executed_utc", "python_version", "numpy_version", "output_sha256"}:
                if man.get(key) != value:
                    raise ValueError("frozen refinement provenance mismatch: "+key)
        if raw["frequency_bins.csv"] != classify.read_small(target/"frequency_bins.csv"):
            raise ValueError("frozen frequency statistics differ from replay")
        replay = read_table(classify.read_small(target/"comparison.csv"), v2.FIELDS)
        verify_replay(stored, replay)

    meta = combined.decode_json(classify.read_small(session/"session.json"))
    hop, spacing = float(meta["hop_s"]), float(meta["bin_hz"])
    original = classify.event_rows(classify.read_small(session/"events.csv"))
    contexts = read_table(classify.read_small(context/"context.csv"), combined.CONTEXT_FIELDS)
    results = []
    for row in original:
        ident = row["id"]
        frozen, c = stored[ident], contexts[ident]
        result = dict(frozen, diagnostic_status="archive_unavailable",
                      eligible_v2="no", context_reason=c["reason"],
                      context_pre_coverage=c["pre_coverage"], context_post_coverage=c["post_coverage"],
                      nearby_candidate_ids=c["nearby_candidate_ids"])
        if frozen["archive_status"] == "ok":
            p = session/"events"/(ident+".npz")
            if p.resolve() != p or not p.is_file():
                raise ValueError("event archive moved or symlinked: "+ident)
            data = classify.read_small(p)
            if classify.sha(data) != frozen["archive_sha256"]:
                raise ValueError("event archive changed: "+ident)
            result.update(diagnose(row, classify.load_arrays(data), hop, spacing, frozen, c),
                          diagnostic_status="ok", eligible_v2="yes" if (
                              frozen["v1_suggestion"] == "unknown" and
                              frozen["v1_reason"] == "ambiguous_evidence") else "no")
        else:
            result.update({"gate_"+name: "not_evaluable" for name in GATES})
        results.append(result)

    checks = [(session, man["input_sha256"]),
              (morphology, man["upstream"]["morphology"]["file_sha256"]),
              (context, man["upstream"]["context"]["file_sha256"]),
              (refinement, {n: classify.sha(raw[n]) for n in files})]
    for directory, hashes in checks:
        if any(classify.sha(classify.read_small(directory/name)) != value for name,value in hashes.items()):
            raise ValueError("input changed during diagnostic")
    table = v2.table_bytes(results, FIELDS)
    eligible = [r for r in results if r["eligible_v2"] == "yes"]
    manifest = dict(schema_version=1, diagnostic_version=VERSION,
                    executed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                    python_version=sys.version, numpy_version=np.__version__,
                    session_id=session.name, detector_version=meta["version"],
                    simulation=man["simulation"], candidate_count=len(results),
                    diagnostic_counts=dict(Counter(r["diagnostic_status"] for r in results)),
                    eligible_count=len(eligible),
                    eligible_clean_gate_failure_counts={g:sum(r["gate_"+g]=="fail" for r in eligible)
                                                        for g in CLEAN_GATES},
                    frozen_refinement_sha256=classify.sha(raw["manifest.json"]),
                    frozen_comparison_sha256=classify.sha(raw["comparison.csv"]),
                    input_sha256=man["input_sha256"], upstream=man["upstream"],
                    frozen_code_sha256=man["code_sha256"],
                    diagnostic_code_sha256=classify.sha(Path(__file__).read_bytes()),
                    parameters=v2.PARAMETERS,
                    component_policy="strongest bin within frozen peak neighborhood; contiguous run per frame",
                    output_sha256={"spectral_diagnostics.csv":classify.sha(table)},
                    scope="diagnostic only; no new suggestions or manual decisions")
    output.mkdir(parents=True, exist_ok=False)
    (output/"spectral_diagnostics.csv").write_bytes(table)
    temp = output/"manifest.json.tmp"
    temp.write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    temp.replace(output/"manifest.json")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("session", "morphology-dir", "context-dir", "refinement-dir", "output-dir"):
        parser.add_argument("--"+name, required=True, type=Path)
    parser.add_argument("--closed-copy", required=True, action="store_true")
    parser.add_argument("--allow-simulation", action="store_true")
    args = parser.parse_args()
    try:
        m = run(args.session, args.morphology_dir, args.context_dir, args.refinement_dir,
                args.output_dir, args.allow_simulation)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, OverflowError,
            zipfile.BadZipFile, EOFError) as error:
        parser.exit(1, f"Spectral diagnostic failed: {error}\n")
    print(json.dumps({k:m[k] for k in ("candidate_count", "diagnostic_counts", "eligible_count",
                                      "eligible_clean_gate_failure_counts")}, sort_keys=True))
    print("Diagnostic only; frozen suggestions are unchanged.")


if __name__ == "__main__":
    main()
