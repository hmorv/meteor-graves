"""Validate explicitly selected v0.2 presentation artifacts against verified v0.1 runs."""
import csv
import io
import math
from pathlib import Path

from classify import read_small, sha
from classify_combined import IDENTITY, LABELS, counts, decode_json, digest
from classify_v2 import VERSION, PARAMETERS, FIELDS, FREQUENCY_FIELDS, EXTRA_FEATURES, frequency_statistics
from observation import parse_utc
from report_assets import contained_path

PROMOTIONS = {"strong_localized_very_short_transient", "localized_transient_with_decay"}
UNKNOWN_REASONS = {"insufficient_clean_evidence", "possible_persistence_or_fragmentation",
                   "ambiguous_extended_morphology"}


def csv_rows(data, fields):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != fields or not data.endswith(b"\n"):
        raise ValueError("invalid refinement CSV schema")
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("invalid refinement CSV record")
        yield row


def verify_row(row, baseline, original, recurrence):
    if (any(row[k] != baseline[k] for k in (*IDENTITY, "archive_status", "archive_sha256", "review_required"))
            or row["v1_suggestion"] != baseline["combined_suggestion"]
            or row["v1_reason"] != baseline["combined_reason"]
            or row["duration_s"] != original["duration_s"] or row["peak_hz"] != original["doppler_peak_hz"]
            or row["v2_suggestion"] not in LABELS
            or row["changed"] != ("yes" if row["v1_suggestion"] != row["v2_suggestion"] else "no")
            or tuple(row[k] for k in ("same_bin_session_count", "nearby_frequency_count_60s"))
            != tuple(str(n) for n in recurrence)):
        raise ValueError("refinement candidate does not match verified baseline")
    eligible = (row["v1_suggestion"] == "unknown" and row["v1_reason"] == "ambiguous_evidence"
                and row["archive_status"] == "ok")
    reason = row["v2_reason"]
    if row["changed"] == "yes":
        if (not eligible or row["v2_suggestion"] != "meteor_like" or reason not in PROMOTIONS
                or baseline["context_reason"] != "no_specific_context_pattern"
                or baseline["nearby_candidate_ids"]):
            raise ValueError("invalid refinement promotion")
    elif reason != "retained_v1" and (not eligible or reason not in UNKNOWN_REASONS):
        raise ValueError("invalid retained refinement reason")
    elif eligible and reason == "retained_v1":
        raise ValueError("missing refinement decision")
    for key in ["event_frames", *EXTRA_FEATURES]:
        if not row[key]:
            if key == "event_frames" and row["archive_status"] == "ok":
                raise ValueError("missing refinement event frames")
            if row["changed"] == "yes" and key in {"near_peak_db", "late_event_median_db",
                    "post_end_median_db", "peak_to_post_end_db", "local_pre_occupancy",
                    "local_post_occupancy", "median_strong_bins",
                    "context_pre_near_occupancy", "context_post_near_occupancy"}:
                raise ValueError("missing promotion evidence")
            continue
        x = float(row[key])
        if (not math.isfinite(x) or ("occupancy" in key and not 0 <= x <= 1)
                or (key in {"event_frames", "median_strong_bins", "localized_trace_span_hz"} and x < 0)
                or (key == "event_frames" and (not x.is_integer() or x < 1))):
            raise ValueError("invalid refinement feature")
    if row["changed"] == "yes":
        cfg = PARAMETERS
        n = int(row["event_frames"])
        peak, late, post, drop = (float(row[k]) for k in ("near_peak_db", "late_event_median_db",
                                                        "post_end_median_db", "peak_to_post_end_db"))
        if (float(row["local_pre_occupancy"]) > cfg["quiet_fraction"]
                or float(row["median_strong_bins"]) > cfg["max_median_strong_bins"]
                or any(float(row[k]) > cfg["max_context_near_occupancy"]
                       for k in ("context_pre_near_occupancy", "context_post_near_occupancy"))
                or not math.isclose(peak-post, drop, abs_tol=1e-6)):
            raise ValueError("inconsistent promotion evidence")
        if reason == "strong_localized_very_short_transient":
            valid = (cfg["short_min_frames"] <= n <= cfg["short_max_frames"]
                     and peak >= cfg["short_min_peak_db"]
                     and float(row["local_post_occupancy"]) <= cfg["quiet_fraction"])
        else:
            valid = (n >= cfg["extended_min_frames"] and float(row["duration_s"]) <= cfg["extended_max_s"]
                     and peak >= cfg["extended_min_peak_db"] and post < cfg["strong_excess_db"]
                     and drop >= cfg["decay_min_db"] and (peak-late >= cfg["decay_min_db"]
                         or float(row["local_post_occupancy"]) > cfg["quiet_fraction"]))
        if not valid:
            raise ValueError("inconsistent refinement rule evidence")


def load_refinement(root, destination, directories, baselines, selected, paths, whole_runs=None):
    results, runs = {}, {}
    for directory in directories:
        directory = Path(directory).resolve()
        for other in (root, destination, *(b[3] for b in baselines.values())):
            if directory == other or directory in other.parents or other in directory.parents:
                raise ValueError("refinement run, baseline runs, observation tree and report must be separate")
        files = {name: contained_path(directory, name) for name in
                 ("manifest.json", "comparison.csv", "frequency_bins.csv")}
        raw = {name: read_small(path) for name, path in files.items()}
        man = decode_json(raw["manifest.json"])
        sid = man.get("session_id")
        if not isinstance(sid, str) or sid not in baselines or sid in runs:
            raise ValueError("refinement requires one matching verified combined run per session")
        baseline, original, meta, _, provenance = baselines[sid]
        output_hashes = {name: sha(raw[name]) for name in ("comparison.csv", "frequency_bins.csv")}
        code = man.get("code_sha256")
        if (type(man.get("schema_version")) is not int or man["schema_version"] != 1
                or man.get("refinement_version") != VERSION or man.get("simulation") is not False
                or man.get("detector_version") != meta["version"]
                or man.get("parameters") != PARAMETERS
                or man.get("input_sha256") != provenance["input_sha256"]
                or man.get("upstream") != provenance["upstream"]
                or man.get("baseline_combined_sha256") != provenance["combined_csv_sha256"]
                or man.get("output_sha256") != output_hashes
                or man.get("scope") != "experimental comparative triage only; all candidates require review"
                or not isinstance(code, dict) or set(code) != {*provenance["code_sha256"], "classify_v2.py"}
                or not all(digest(v) for v in code.values())
                or any(code[k] != v for k, v in provenance["code_sha256"].items())):
            raise ValueError(f"{sid}: incompatible refinement manifest, baseline or output")
        parse_utc(man["executed_utc"])
        spacing = float(meta["bin_hz"])
        if not math.isfinite(spacing) or spacing <= 0:
            raise ValueError("invalid refinement frequency spacing")
        recurrence, frequencies = frequency_statistics(list(original.values()), spacing)
        rows = {}
        for row in csv_rows(raw["comparison.csv"], FIELDS):
            ident = row["id"]
            if ident not in baseline or ident in rows:
                raise ValueError("invalid refinement candidate inventory")
            verify_row(row, baseline[ident], original[ident], recurrence[ident])
            rows[ident] = row
        bins = [(float(r["frequency_hz"]), int(r["candidate_count"]))
                for r in csv_rows(raw["frequency_bins.csv"], FREQUENCY_FIELDS)]
        if (set(rows) != set(baseline)
                or type(man.get("candidate_count")) is not int or man["candidate_count"] != len(rows)
                or type(man.get("changed_count")) is not int
                or man["changed_count"] != sum(r["changed"] == "yes" for r in rows.values())
                or any(man.get(f"{v}_counts") != counts(rows.values(), f"{v}_suggestion", LABELS)
                       for v in ("v1", "v2"))
                or bins != [(r["frequency_hz"], r["candidate_count"]) for r in frequencies]):
            raise ValueError("inconsistent refinement inventory or counts")
        results.update({f"{sid}/{i}": r for i, r in rows.items() if f"{sid}/{i}" in selected})
        runs[sid] = dict(man, manifest_sha256=sha(raw["manifest.json"]))
        if whole_runs is not None:
            whole_runs[sid] = (rows, man, directory, sha(raw["manifest.json"]), sha(raw["comparison.csv"]))
        paths.extend((path, sha(raw[name])) for name, path in files.items())
    return {"rows": results, "runs": runs, "loader_sha256": sha(Path(__file__).read_bytes())}
