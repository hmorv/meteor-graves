#!/usr/bin/env python3
"""Experimental v0.3 width-only refinement of frozen v0.2 suggestions."""
import argparse
import csv
import datetime as dt
import json
import math
from pathlib import Path
import sys
import tempfile
import zipfile

import classify
import classify_combined as combined
import classify_v2 as v2
import diagnose_spectrum as diagnostic

VERSION = "0.3.0"
MAX_COMPONENT_MEDIAN_BINS = 5.0
FIELDS = [*diagnostic.FIELDS, "v3_suggestion", "v3_reason", "v3_changed",
          "gate_local_component_width"]


def component_gate(row):
    """Missing local components are not zero-width observations."""
    width = row.get("component_median_bins")
    active = row.get("component_active_frames")
    if row["diagnostic_status"] != "ok" or width in (None, "") or active in (None, ""):
        return "not_evaluable"
    width, active = float(width), int(active)
    if not math.isfinite(width) or width < 1 or active <= 0:
        return "not_evaluable"
    return "pass" if width <= MAX_COMPONENT_MEDIAN_BINS else "fail"


def decide(row):
    """Only add a promotion when replacing width alone passes frozen gates."""
    label = row["v2_suggestion"]
    if label != "unknown" or row["eligible_v2"] != "yes":
        return label, "retained_v2"
    if (row["diagnostic_status"] != "ok" or
            row["archive_status"] != "ok" or
            row["v1_suggestion"] != "unknown" or
            row["v1_reason"] != "ambiguous_evidence"):
        return label, "retained_v2"

    def passed(*names):
        return all(row["gate_" + n] == "pass" for n in names)

    if (row["gate_total_strong_width"] != "fail" or
            not passed(*(g for g in diagnostic.CLEAN_GATES if g != "total_strong_width")) or
            component_gate(row) != "pass"):
        return label, "retained_v2"
    if not passed("specific_context_absent", "no_nearby_candidates",
                  "context_near_quiet", "local_pre_quiet"):
        return label, "retained_v2"
    if passed("short_frame_count", "all_maxima_localized", "short_peak", "local_post_quiet"):
        return "meteor_like", "local_component_very_short_transient"
    if (passed("extended_frame_count", "extended_duration", "extended_peak", "tail_faded")
            and (passed("event_decay") or passed("tail_decay"))):
        return "meteor_like", "local_component_transient_with_decay"
    return label, "retained_v2"


def compare(rows):
    results = []
    for row in rows:
        label, reason = decide(row)
        results.append(dict(row, v3_suggestion=label, v3_reason=reason,
                            v3_changed="yes" if label != row["v2_suggestion"] else "no",
                            gate_local_component_width=component_gate(row)))
    return results


def run(session, morphology, context, refinement, output, allow_simulation=False):
    session, morphology, context, refinement, output = (
        Path(p).resolve() for p in (session, morphology, context, refinement, output))
    sources = (session, morphology, context, refinement)
    if (len(set(sources)) != 4 or any(p in q.parents for p in sources for q in sources)
            or not all(p.is_dir() for p in sources) or output.exists()
            or any(output == p or p in output.parents or output in p.parents for p in sources)):
        raise ValueError("require separate inputs and a fresh output directory")
    # Regenerate diagnostics from source rather than trust editable gate tables.
    # This includes an unchanged v0.2 replay and all its provenance checks.
    with tempfile.TemporaryDirectory(prefix="meteor-v3-") as tmp:
        target = Path(tmp)/"diagnostic"
        dm = diagnostic.run(session, morphology, context, refinement, target, allow_simulation)
        raw = classify.read_small(target/"spectral_diagnostics.csv")
        if dm["output_sha256"]["spectral_diagnostics.csv"] != classify.sha(raw):
            raise ValueError("diagnostic checksum mismatch")
        rows = diagnostic.read_table(raw, diagnostic.FIELDS)
        if len(rows) != dm["candidate_count"]:
            raise ValueError("diagnostic candidate count mismatch")
        results = compare(rows.values())
        diagnostic_manifest_raw = classify.read_small(target/"manifest.json")
    table = v2.table_bytes(results, FIELDS)
    manifest = dict(
        schema_version=1, refinement_version=VERSION,
        executed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        python_version=sys.version, numpy_version=dm["numpy_version"],
        session_id=dm["session_id"], detector_version=dm["detector_version"],
        simulation=dm["simulation"], candidate_count=len(results),
        parameters={"frozen_v2": v2.PARAMETERS,
                    "max_component_median_bins": MAX_COMPONENT_MEDIAN_BINS,
                    "component_policy": dm["component_policy"]},
        code_sha256={**dm["frozen_code_sha256"],
                     "diagnose_spectrum.py": dm["diagnostic_code_sha256"],
                     "classify_v3.py": classify.sha(Path(__file__).read_bytes())},
        input_sha256=dm["input_sha256"], upstream=dm["upstream"],
        frozen_refinement_sha256=dm["frozen_refinement_sha256"],
        frozen_comparison_sha256=dm["frozen_comparison_sha256"],
        diagnostic_manifest_sha256=classify.sha(diagnostic_manifest_raw),
        diagnostic_table_sha256=classify.sha(raw),
        v1_counts=combined.counts(results, "v1_suggestion", combined.LABELS),
        v2_counts=combined.counts(results, "v2_suggestion", combined.LABELS),
        v3_counts=combined.counts(results, "v3_suggestion", combined.LABELS),
        changed_count=sum(r["v3_changed"] == "yes" for r in results),
        output_sha256={"comparison_v03.csv": classify.sha(table),
                       "diagnostic_manifest.json": classify.sha(diagnostic_manifest_raw)},
        scope="experimental width-only comparative triage; all candidates require review")
    output.mkdir(parents=True, exist_ok=False)
    (output/"comparison_v03.csv").write_bytes(table)
    (output/"diagnostic_manifest.json").write_bytes(diagnostic_manifest_raw)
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
        parser.exit(1, f"v0.3 refinement failed: {error}\n")
    print(json.dumps({k:m[k] for k in ("v1_counts", "v2_counts", "v3_counts",
                                      "changed_count")}, sort_keys=True))
    print("Experimental comparison only; review independently.")


if __name__ == "__main__":
    main()
