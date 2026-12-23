#!/usr/bin/env python3
"""Verify explicitly selected combined runs for presentation only."""
import csv
import io
from pathlib import Path

from classify import event_rows, read_small, sha
from classify_combined import (
    VERSION, FIELDS, LABELS, MORPH_VERSION, CONTEXT_VERSION, decode_json,
    digest, counts, decide, validate_morph, validate_context, MORPH_REASONS, CONTEXT_REASONS,
)
from observation import parse_utc
from report_assets import contained_path


def load_suggestions(report, data_dir, destination, run_dirs, refinement_dirs=(), v3_dirs=()):
    """Return isolated HTML data; reject a malformed/stale requested run."""
    root, destination = Path(data_dir).resolve(), Path(destination).resolve()
    sessions = {s["session_id"]: s for s in report["sessions"]}
    results, provenance = {}, {}
    paths = []
    baselines = {}
    async_inputs = []
    for directory in run_dirs:
        directory = Path(directory).resolve()
        if (directory == root or root in directory.parents or directory in root.parents
                or directory == destination or directory in destination.parents
                or destination in directory.parents):
            raise ValueError("combined run, report destination and observation tree must be separate")
        mp = contained_path(directory, "manifest.json")
        cp = contained_path(directory, "combined.csv")
        raw, data = read_small(mp), read_small(cp)
        man = decode_json(raw)
        sid = man.get("session_id")
        if not isinstance(sid, str) or sid not in sessions or sid in provenance:
            raise ValueError("combined run must match one unique session in the report")
        session = contained_path(root, sid)
        meta_path, rows_path = (contained_path(session, name) for name in ("session.json", "events.csv"))
        meta_raw, rows_raw = read_small(meta_path), read_small(rows_path)
        meta = decode_json(meta_raw)
        source = {"session.json": sha(meta_raw), "events.csv": sha(rows_raw)}
        if (type(man.get("schema_version")) is not int or man["schema_version"] != 1
                or man.get("combined_version") != VERSION or man.get("simulation") is not False
                or meta.get("simulation", False) or sid.endswith("_SIM")
                or man.get("detector_version") != meta.get("version")
                or meta.get("version") != sessions[sid].get("detector_version")
                or meta.get("version") not in {"1.0.0", "1.1.0", "1.1.1", "1.2.0-dev"}
                or man.get("input_sha256") != source
                or man.get("output_sha256") != {"combined.csv": sha(data)}
                or man.get("parameters") != {"minimum_context_coverage": .8,
                                             "policy": "conservative_ordered_rules", "all_require_review": True}):
            raise ValueError(f"{sid}: incompatible combined manifest or stale source/output")
        async_provenance = {}
        if meta["version"] == "1.2.0-dev":
            # Use the same strict closed-copy admission as campaign analysis.
            # Ordinary live/historical reports do not run this expensive check.
            from campaign_report import inspect_session
            import campaign_report
            inspected = inspect_session(session.resolve())
            if any(inspected["hashes"][n] != h for n, h in source.items()):
                raise ValueError(f"{sid}: async source changed during inspection")
            recorded = sessions[sid].get("health", {}).get("recorded_archive_writer", {})
            if (recorded.get("terminal_accounting") != inspected["stop"]["async_archive"]
                    or recorded.get("terminal_utc") != inspected["stop"].get("utc")
                    or recorded.get("terminal_reason") != inspected["stop"].get("reason")
                    or recorded.get("configuration") != meta["archive_writer"]):
                raise ValueError(f"{sid}: report lacks matching closed async accounting; rebuild report")
            async_inputs.append(inspected)
            async_provenance = {
                "async_closed_copy": {
                    "health_sha256": inspected["hashes"]["health.jsonl"],
                    "admission_code_sha256": sha(Path(campaign_report.__file__).read_bytes()),
                    "archive_count": inspected["archive_count"],
                    "writer_mode": meta["archive_writer"]["mode"],
                    "terminal_utc": inspected["stop"]["utc"],
                    "terminal_reason": inspected["stop"]["reason"],
                    "validated_publication_and_index_accounting": True,
                }
            }
        elif "archive_writer" in meta:
            raise ValueError(f"{sid}: unexpected writer metadata for historical detector")
        parse_utc(man["executed_utc"])
        code = man.get("code_sha256")
        if (not isinstance(code, dict) or set(code) != {"classify_combined.py", "classify.py",
                         "classify_context.py", "observation.py"} or not all(digest(v) for v in code.values())):
            raise ValueError(f"{sid}: invalid combined code provenance")
        upstream = man.get("upstream")
        if not isinstance(upstream, dict) or set(upstream) != {"morphology", "context"}:
            raise ValueError(f"{sid}: missing upstream provenance")
        for key, version, csv_name in (("morphology", MORPH_VERSION, "suggestions.csv"),
                                       ("context", CONTEXT_VERSION, "context.csv")):
            item = upstream[key]
            if (not isinstance(item, dict) or item.get("version") != version
                    or not isinstance(item.get("file_sha256"), dict)
                    or set(item["file_sha256"]) != {"manifest.json", csv_name}
                    or not all(digest(v) for v in item["file_sha256"].values())):
                raise ValueError(f"{sid}: invalid upstream provenance")
        original = {r["id"]: r for r in event_rows(rows_raw)}
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if reader.fieldnames != FIELDS or not data.endswith(b"\n"):
            raise ValueError(f"{sid}: invalid combined CSV schema")
        rows, links = {}, {}
        incomplete = None
        for row in reader:
            ident = row["id"]
            if (None in row or any(v is None for v in row.values())
                    or ident not in original or ident in rows
                    or row["session_id"] != sid or row["detector_version"] != meta["version"]
                    or any(row[k] != original[ident][k] for k in ("utc_start", "quality"))
                    or row["review_required"] != "yes"
                    or row["combined_suggestion"] not in LABELS
                    or row["morphology_suggestion"] not in MORPH_REASONS
                    or row["context_suggestion"] not in CONTEXT_REASONS):
                raise ValueError(f"{sid}: mismatched combined candidate")
            m = dict(row, suggestion=row["morphology_suggestion"], reason=row["morphology_reason"])
            c = dict(row, reason=row["context_reason"])
            now_incomplete = c["reason"] == "incomplete_archive_inventory"
            if incomplete is not None and incomplete != now_incomplete:
                raise ValueError(f"{sid}: inconsistent context inventory status")
            incomplete = now_incomplete
            validate_morph(m)
            links[ident] = validate_context(c, incomplete, original.keys())
            if decide(m, c) != (row["combined_suggestion"], row["combined_reason"]):
                raise ValueError(f"{sid}: inconsistent combined suggestion")
            rows[ident] = row
        if (set(rows) != set(original) or type(man.get("candidate_count")) is not int
                or man["candidate_count"] != len(rows)
                or man.get("suggestion_counts") != counts(rows.values(), "combined_suggestion", LABELS)
                or man.get("reason_counts") != {reason: sum(r["combined_reason"] == reason for r in rows.values())
                                               for reason in {r["combined_reason"] for r in rows.values()}}
                or any(ident not in links[other] for ident, neighbors in links.items() for other in neighbors)):
            raise ValueError(f"{sid}: inconsistent combined candidate inventory")
        reported = [e for e in report["events"] if e["session_id"] == sid]
        selected = {i for i, r in original.items()
                    if parse_utc(r["utc_start"]).date().isoformat() == report["date_utc"]}
        if {e["event_id"] for e in reported} != selected or len(reported) != len(selected):
            raise ValueError(f"{sid}: report and combined run candidate sets differ")
        for event in reported:
            ident = event["event_id"]
            row = rows[ident]
            if (event["candidate_id"] != f"{sid}/{ident}"
                    or row["quality"] != event["quality"] or row["utc_start"] != event["utc_start"]):
                raise ValueError(f"{sid}: report candidate identity mismatch")
            results[event["candidate_id"]] = row
        provenance[sid] = {"combined_version": VERSION, "executed_utc": man["executed_utc"],
                           "manifest_sha256": sha(raw), "combined_csv_sha256": sha(data),
                           "input_sha256": source, "code_sha256": code, "upstream": upstream,
                           **async_provenance}
        if refinement_dirs:
            baselines[sid] = (rows, original, meta, directory, provenance[sid])
        paths.extend(((mp, sha(raw)), (cp, sha(data)), (meta_path, sha(meta_raw)), (rows_path, sha(rows_raw))))
    refinement = None
    whole_runs = {}
    if refinement_dirs:
        from report_refinement import load_refinement
        refinement = load_refinement(root, destination, refinement_dirs, baselines, results, paths, whole_runs)
    v3 = None
    if v3_dirs:
        from report_v3 import load_v3
        v3 = load_v3(root, destination, v3_dirs, baselines, whole_runs, results, paths)
    if any(sha(read_small(path)) != checksum for path, checksum in paths):
        raise ValueError("combined run or source changed while verifying report suggestions")
    if async_inputs:
        from campaign_report import verify_unchanged
        verify_unchanged(async_inputs)
    result = {"schema_version": 1, "rows": results, "runs": provenance,
              "labels": list(LABELS), "loader_sha256": sha(Path(__file__).read_bytes())}
    if refinement is not None:
        result["refinement"] = refinement
    if v3 is not None:
        result["v3"] = v3
    return result
