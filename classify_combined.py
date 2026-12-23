#!/usr/bin/env python3
"""Combine completed offline morphology and context runs without changing labels."""
import argparse
import csv
import datetime as dt
import io
import json
import math
from pathlib import Path
import re
import sys

from classify import event_rows, read_small, sha, FIELDS as MORPH_FIELDS, PARAMETERS as MORPH_PARAMS
from classify_context import FIELDS as CONTEXT_FIELDS, PARAMETERS as CONTEXT_PARAMS
from observation import reject_nonfinite

VERSION = "0.1.0"
MORPH_VERSION = CONTEXT_VERSION = "0.1.0"
LABELS = ("unknown", "meteor_like", "carrier_like", "broadband_like", "drifting_track_like")
IDENTITY = ("session_id", "detector_version", "id", "utc_start", "quality")
MORPH_REASONS = {
    "meteor_like": {"localized_short_transient"},
    "carrier_like": {"same_band_before_and_after"},
    "broadband_like": {"broad_event_frames"},
    "unknown": {"flagged_live_event", "insufficient_clean_context", "ambiguous_morphology"},
}
CONTEXT_REASONS = {
    "persistent_narrowband_like": {"shared_stationary_bin"},
    "drifting_track_like": {"coherent_drift_before_and_after"},
    "unknown": {"insufficient_context", "overlap_or_incompatible_axis", "flagged_live_event",
                "conflicting_context_evidence", "no_specific_context_pattern",
                "incomplete_archive_inventory"},
}
FIELDS = [*IDENTITY, "combined_suggestion", "combined_reason", "review_required",
          "morphology_suggestion", "morphology_reason", "archive_status", "archive_sha256",
          "context_suggestion", "context_reason", "pre_coverage", "post_coverage",
          "nearby_candidate_ids"]
MIN_COVERAGE = .8


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def counts(rows, field, labels):
    return {label: sum(row[field] == label for row in rows) for label in labels}


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def decode_json(data):
    parsed = json.loads(data, parse_constant=reject_nonfinite, object_pairs_hook=unique_json)
    if not isinstance(parsed, dict):
        raise ValueError("expected JSON object")
    return parsed


def read_run(path, filename, fields, version_key, version, expected, original, field, labels):
    files = {name: read_small(path/name) for name in ("manifest.json", filename)}
    manifest = decode_json(files["manifest.json"])
    if (type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1
            or manifest.get(version_key) != version
            or any(manifest.get(k) != v for k, v in expected.items())
            or type(manifest.get("simulation")) is not bool
            or manifest.get("output_sha256") != {filename: sha(files[filename])}
            or type(manifest.get("candidate_count")) is not int
            or manifest["candidate_count"] != len(original)
            or not isinstance(manifest.get("parameters"), dict)):
        raise ValueError(f"{filename}: incompatible manifest or source/output checksum")
    content = files[filename].decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
    if reader.fieldnames != fields or not content.endswith("\n"):
        raise ValueError(f"{filename}: incompatible CSV schema or truncated record")
    rows = {}
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f"{filename}: incomplete record")
        ident = row["id"]
        if (ident not in original or ident in rows
                or any(row[k] != original[ident][k] for k in IDENTITY)
                or row[field] not in labels):
            raise ValueError(f"{filename}: mismatched, duplicate or invalid candidate {ident}")
        rows[ident] = row
    if set(rows) != set(original) or manifest.get("suggestion_counts") != counts(rows.values(), field, labels):
        raise ValueError(f"{filename}: incomplete rows or inconsistent counts")
    return rows, manifest, {name: sha(data) for name, data in files.items()}


def validate_morph(row):
    suggestion, reason, status = (row[k] for k in ("suggestion", "reason", "archive_status"))
    if status == "unavailable":
        if (suggestion != "unknown" or not reason.startswith("archive_unavailable: ")
                or (row["archive_sha256"] and not digest(row["archive_sha256"]))):
            raise ValueError("inconsistent unavailable morphology")
    elif (status != "ok" or not digest(row["archive_sha256"])
          or reason not in MORPH_REASONS[suggestion]
          or (row["quality"] != "candidate") != (reason == "flagged_live_event")):
        raise ValueError("inconsistent morphology evidence")


def validate_context(row, incomplete, identities):
    suggestion, reason = row["context_suggestion"], row["reason"]
    coverage = [float(row[k]) for k in ("pre_coverage", "post_coverage")]
    if (not all(math.isfinite(x) and 0 <= x <= 1 for x in coverage)
            or reason not in CONTEXT_REASONS[suggestion]
            or incomplete != (reason == "incomplete_archive_inventory")
            or (not incomplete and row["quality"] != "candidate"
                and reason not in {"flagged_live_event", "overlap_or_incompatible_axis"})
            or (row["quality"] == "candidate" and reason == "flagged_live_event")
            or (reason in {"shared_stationary_bin", "coherent_drift_before_and_after",
                           "conflicting_context_evidence", "no_specific_context_pattern"}
                and min(coverage) < MIN_COVERAGE)):
        raise ValueError("inconsistent context evidence")
    neighbors = row["nearby_candidate_ids"].split(";") if row["nearby_candidate_ids"] else []
    if (len(set(neighbors)) != len(neighbors) or row["id"] in neighbors
            or not set(neighbors).issubset(identities)):
        raise ValueError("invalid nearby candidate IDs")
    return set(neighbors)


def decide(m, c):
    """Fixed ordered rules; absence of a context pattern is not positive evidence."""
    morph, context = m["suggestion"], c["context_suggestion"]
    if m["quality"] != "candidate":
        return "unknown", "flagged_live_event"
    if m["archive_status"] != "ok":
        return "unknown", "event_archive_unavailable"
    if c["reason"] == "conflicting_context_evidence":
        return "unknown", "conflicting_context_evidence"
    if c["reason"] not in {"no_specific_context_pattern", "shared_stationary_bin",
                           "coherent_drift_before_and_after"}:
        return "unknown", "context_unusable"
    if context == "persistent_narrowband_like":
        if morph in {"meteor_like", "broadband_like"}:
            return "unknown", "conflicting_morphology_context"
        return "carrier_like", ("local_and_continuous_persistence" if morph == "carrier_like"
                                else "continuous_persistence_only")
    if context == "drifting_track_like":
        if morph != "unknown":
            return "unknown", "conflicting_morphology_context"
        return "drifting_track_like", "continuous_drift_only"
    if morph == "meteor_like":
        return "meteor_like", "localized_transient_no_specific_context_pattern"
    if morph == "carrier_like":
        return "carrier_like", "local_persistence_only"
    if morph == "broadband_like":
        return "broadband_like", "broad_event_no_specific_context_pattern"
    return "unknown", "ambiguous_evidence"


def run(session, morphology, context, output, allow_simulation=False):
    session, morphology, context, output = (Path(p).resolve()
                                            for p in (session, morphology, context, output))
    sources = (session, morphology, context)
    if (len(set(sources)) != 3 or not all(p.is_dir() for p in sources)
            or any(p in q.parents for p in sources for q in sources)
            or output.exists() or any(output == p or p in output.parents for p in sources)):
        raise ValueError("require separate source/run directories and a fresh output outside them")
    meta_raw, events_raw = (read_small(session/k) for k in ("session.json", "events.csv"))
    meta = decode_json(meta_raw)
    if meta.get("version") not in {"1.0.0", "1.1.0", "1.1.1", "1.2.0-dev"}:
        raise ValueError("unsupported detector version")
    simulation = bool(meta.get("simulation", False)) or session.name.endswith("_SIM")
    if simulation and not allow_simulation:
        raise ValueError("synthetic session requires --allow-simulation")
    source_hashes = {"session.json": sha(meta_raw), "events.csv": sha(events_raw)}
    expected = dict(session_id=session.name, detector_version=meta["version"],
                    simulation=simulation, input_sha256=source_hashes)
    original = {r["id"]: dict(r, session_id=session.name, detector_version=meta["version"])
                for r in event_rows(events_raw)}
    m, mm, mh = read_run(morphology, "suggestions.csv", MORPH_FIELDS, "classifier_version",
                         MORPH_VERSION, expected, original, "suggestion", MORPH_REASONS)
    c, cm, ch = read_run(context, "context.csv", CONTEXT_FIELDS, "context_version",
                         CONTEXT_VERSION, expected, original, "context_suggestion", CONTEXT_REASONS)
    code = cm.get("code_sha256")
    if (mm["parameters"] != MORPH_PARAMS or cm["parameters"] != CONTEXT_PARAMS
            or not isinstance(code, dict) or set(code) != {"classify.py", "classify_context.py", "observation.py"}
            or not all(digest(v) for v in code.values())
            or mm.get("classifier_sha256") != code["classify.py"]
            or type(cm.get("inventory_incomplete")) is not bool
            or mm.get("unavailable_count") != sum(r["archive_status"] != "ok" for r in m.values())):
        raise ValueError("inconsistent upstream provenance; use matching classifier checkout")
    neighbors = {}
    results = []
    for ident, original_row in original.items():
        mr, cr = m[ident], c[ident]
        validate_morph(mr)
        neighbors[ident] = validate_context(cr, cm["inventory_incomplete"], original.keys())
        label, reason = decide(mr, cr)
        result = {k: original_row[k] for k in IDENTITY}
        result.update(combined_suggestion=label, combined_reason=reason, review_required="yes",
                      morphology_suggestion=mr["suggestion"], morphology_reason=mr["reason"],
                      archive_status=mr["archive_status"], archive_sha256=mr["archive_sha256"],
                      context_suggestion=cr["context_suggestion"], context_reason=cr["reason"],
                      pre_coverage=cr["pre_coverage"], post_coverage=cr["post_coverage"],
                      nearby_candidate_ids=cr["nearby_candidate_ids"])
        results.append(result)
    if any(ident not in neighbors[other] for ident, links in neighbors.items() for other in links):
        raise ValueError("asymmetric nearby candidate links")
    for directory, hashes in ((session, source_hashes), (morphology, mh), (context, ch)):
        if any(sha(read_small(directory/name)) != value for name, value in hashes.items()):
            raise ValueError("input changed during combination")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(results)
    csv_bytes = buffer.getvalue().encode("utf-8")
    manifest = {
        "schema_version": 1, "combined_version": VERSION,
        "code_sha256": {name: sha(Path(__file__).with_name(name).read_bytes())
                        for name in ("classify_combined.py", "classify.py",
                                     "classify_context.py", "observation.py")},
        "executed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "python_version": sys.version, **expected,
        "upstream": {"morphology": {"version": MORPH_VERSION, "file_sha256": mh},
                     "context": {"version": CONTEXT_VERSION, "file_sha256": ch}},
        "parameters": {"minimum_context_coverage": MIN_COVERAGE,
                       "policy": "conservative_ordered_rules", "all_require_review": True},
        "candidate_count": len(results),
        "suggestion_counts": counts(results, "combined_suggestion", LABELS),
        "reason_counts": {reason: sum(r["combined_reason"] == reason for r in results)
                          for reason in sorted({r["combined_reason"] for r in results})},
        "output_sha256": {"combined.csv": sha(csv_bytes)},
        "scope": "experimental candidate triage; not manual review or confirmed meteor counts",
    }
    output.mkdir(parents=True, exist_ok=False)
    (output/"combined.csv").write_bytes(csv_bytes)
    tmp = output/"manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    tmp.replace(output/"manifest.json")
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
        manifest = run(args.session, args.morphology_dir, args.context_dir,
                       args.output_dir, args.allow_simulation)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        parser.exit(1, f"Combination failed: {error}\n")
    print(json.dumps(manifest["suggestion_counts"], sort_keys=True))
    print("Experimental suggestions only. All candidates require independent review.")


if __name__ == "__main__":
    main()
