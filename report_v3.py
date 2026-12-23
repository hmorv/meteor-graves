"""Verify opt-in v0.3 presentation artifacts against frozen v0.2 comparisons."""
import math
from collections import Counter
from pathlib import Path

from classify import read_small, sha
from classify_combined import LABELS, counts, decode_json
import classify_v2 as v2
import classify_v3 as v3
import diagnose_spectrum as diagnostic
from observation import parse_utc
from report_assets import contained_path


def verify_evidence(row, baseline):
    """Check exported rule evidence; this is not a replay of archived spectra."""
    available = row["archive_status"] == "ok"
    eligible = available and row["v1_suggestion"] == "unknown" and row["v1_reason"] == "ambiguous_evidence"
    if (row["diagnostic_status"] != ("ok" if available else "archive_unavailable")
            or row["eligible_v2"] != ("yes" if eligible else "no")
            or row["context_reason"] != baseline["context_reason"]
            or row["nearby_candidate_ids"] != baseline["nearby_candidate_ids"]):
        raise ValueError("inconsistent v0.3 diagnostic identity")
    for g in diagnostic.GATES:
        if row["gate_"+g] not in {"pass","fail","not_evaluable"}:
            raise ValueError("invalid diagnostic gate state")
        if not available and row["gate_"+g] != "not_evaluable":
            raise ValueError("unavailable archive has evaluable gates")
    if available:
        failed = ";".join(g for g in diagnostic.CLEAN_GATES if row["gate_"+g] == "fail")
        if row["clean_gate_failures"] != failed:
            raise ValueError("inconsistent failed cleanliness gates")
        cfg = v2.PARAMETERS
        def num(k):
            x = float(row[k])
            if not math.isfinite(x):
                raise ValueError("invalid numeric diagnostic evidence")
            return x
        def gate(g, expected):
            if row["gate_"+g] != ("pass" if expected else "fail"):
                raise ValueError("inconsistent diagnostic gate: "+g)
        gate("total_strong_width", num("median_strong_bins") <= cfg["max_median_strong_bins"])
        gate("specific_context_absent", row["context_reason"] == "no_specific_context_pattern")
        gate("no_nearby_candidates", not row["nearby_candidate_ids"])
        gate("context_near_quiet", all(row[k] and num(k) <= cfg["max_context_near_occupancy"]
                                        for k in ("context_pre_near_occupancy","context_post_near_occupancy")))
        for g,k in (("local_pre_quiet","local_pre_occupancy"),("local_post_quiet","local_post_occupancy")):
            if row[k]:
                gate(g,num(k) <= cfg["quiet_fraction"])
            elif row["gate_"+g] != "not_evaluable":
                raise ValueError("missing local occupancy")
        n = num("event_frames")
        gate("short_frame_count", cfg["short_min_frames"] <= n <= cfg["short_max_frames"])
        gate("extended_frame_count", n >= cfg["extended_min_frames"])
        gate("extended_duration", num("duration_s") <= cfg["extended_max_s"])
        peak = num("near_peak_db")
        gate("short_peak", peak >= cfg["short_min_peak_db"])
        gate("extended_peak", peak >= cfg["extended_min_peak_db"])
        gate("event_decay", peak-num("late_event_median_db") >= cfg["decay_min_db"])
        gate("localized_fraction", num("event_localized_fraction") >= cfg["min_localized_fraction"])
        for g,k in (("all_context_valid","local_invalid_frames"),("no_broadband_flag","local_broadband_frames"),
                    ("no_wide_frame","local_wide_frames")):
            gate(g,num(k)==0)
        if row["post_end_median_db"]:
            fade = num("post_end_median_db") < cfg["strong_excess_db"] and num("peak_to_post_end_db") >= cfg["decay_min_db"]
            gate("tail_faded",fade)
            if row["local_post_occupancy"]:
                gate("tail_decay",num("local_post_occupancy") > cfg["quiet_fraction"] and fade)
            elif row["gate_tail_decay"] != "not_evaluable":
                raise ValueError("missing tail occupancy")
        active = num("component_active_frames")
        if not active.is_integer() or not 0 <= active <= n or not math.isclose(num("component_active_fraction"),active/n):
            raise ValueError("invalid local component active count")
        if active:
            if not 1 <= num("component_median_bins") <= num("component_max_bins"):
                raise ValueError("invalid component width")
        elif row["component_median_bins"] or row["component_max_bins"]:
            raise ValueError("absent component has width")
    expected = v3.compare([row])[0]
    if any(row[k] != expected[k] for k in ("v3_suggestion","v3_reason","v3_changed","gate_local_component_width")):
        raise ValueError("inconsistent v0.3 decision")


def load_v3(root, destination, directories, baselines, whole_runs, selected, paths):
    results, runs = {}, {}
    for directory in directories:
        directory = Path(directory).resolve()
        for other in (root, destination, *(b[3] for b in baselines.values()),
                      *(r[2] for r in whole_runs.values())):
            if directory == other or directory in other.parents or other in directory.parents:
                raise ValueError("v0.3 run must be separate from inputs and report")
        files = {n:contained_path(directory,n) for n in
                 ("manifest.json","comparison_v03.csv","diagnostic_manifest.json")}
        raw = {n:read_small(p) for n,p in files.items()}
        man, dm = (decode_json(raw[n]) for n in ("manifest.json","diagnostic_manifest.json"))
        sid = man.get("session_id")
        if not isinstance(sid,str) or sid not in whole_runs or sid in runs:
            raise ValueError("v0.3 requires one matching verified v0.2 run per session")
        frozen, fm, _, fmh, fch = whole_runs[sid]
        baseline = baselines[sid][0]
        code = {**fm["code_sha256"],
                "diagnose_spectrum.py":sha(Path(diagnostic.__file__).read_bytes()),
                "classify_v3.py":sha(Path(v3.__file__).read_bytes())}
        params = dict(frozen_v2=v2.PARAMETERS,max_component_median_bins=v3.MAX_COMPONENT_MEDIAN_BINS,
                      component_policy="strongest bin within frozen peak neighborhood; contiguous run per frame")
        hashes = {n:sha(raw[n]) for n in ("comparison_v03.csv","diagnostic_manifest.json")}
        if (type(man.get("schema_version")) is not int or man["schema_version"] != 1
                or man.get("refinement_version") != v3.VERSION or man.get("simulation") is not False
                or man.get("detector_version") != fm["detector_version"]
                or man.get("input_sha256") != fm["input_sha256"] or man.get("upstream") != fm["upstream"]
                or man.get("code_sha256") != code or man.get("parameters") != params
                or man.get("frozen_refinement_sha256") != fmh or man.get("frozen_comparison_sha256") != fch
                or man.get("output_sha256") != hashes or man.get("diagnostic_manifest_sha256") != hashes["diagnostic_manifest.json"]
                or man.get("scope") != "experimental width-only comparative triage; all candidates require review"):
            raise ValueError("incompatible v0.3 manifest or frozen comparison")
        parse_utc(man["executed_utc"])
        parse_utc(dm["executed_utc"])
        for k in ("session_id","detector_version","simulation","candidate_count","input_sha256","upstream",
                  "frozen_refinement_sha256","frozen_comparison_sha256"):
            if dm.get(k) != man.get(k):
                raise ValueError("diagnostic provenance mismatch: "+k)
        if (dm.get("schema_version") != 1 or dm.get("diagnostic_version") != diagnostic.VERSION
                or dm.get("frozen_code_sha256") != fm["code_sha256"]
                or dm.get("diagnostic_code_sha256") != code["diagnose_spectrum.py"]
                or dm.get("parameters") != v2.PARAMETERS or dm.get("component_policy") != params["component_policy"]
                or dm.get("scope") != "diagnostic only; no new suggestions or manual decisions"):
            raise ValueError("incompatible diagnostic provenance")
        rows = diagnostic.read_table(raw["comparison_v03.csv"], v3.FIELDS)
        if set(rows) != set(frozen):
            raise ValueError("mismatched v0.3 candidate inventory")
        for ident,row in rows.items():
            if any(row[k] != frozen[ident][k] for k in v2.FIELDS):
                raise ValueError("v0.3 changed frozen candidate evidence")
            verify_evidence(row,baseline[ident])
        eligible = [r for r in rows.values() if r["eligible_v2"] == "yes"]
        if (dm.get("diagnostic_counts") != dict(Counter(r["diagnostic_status"] for r in rows.values()))
                or dm.get("eligible_count") != len(eligible)
                or dm.get("eligible_clean_gate_failure_counts") != {g:sum(r["gate_"+g]=="fail" for r in eligible) for g in diagnostic.CLEAN_GATES}):
            raise ValueError("inconsistent diagnostic manifest counts")
        reconstructed = v2.table_bytes([{k:r[k] for k in diagnostic.FIELDS} for r in rows.values()],diagnostic.FIELDS)
        h = sha(reconstructed)
        if (dm.get("output_sha256") != {"spectral_diagnostics.csv":h}
                or man.get("diagnostic_table_sha256") != h
                or type(man.get("candidate_count")) is not int or man["candidate_count"] != len(rows)
                or type(man.get("changed_count")) is not int
                or man["changed_count"] != sum(r["v3_changed"]=="yes" for r in rows.values())
                or any(man.get(f"{v}_counts") != counts(rows.values(),f"{v}_suggestion",LABELS)
                       for v in ("v1","v2","v3"))):
            raise ValueError("inconsistent v0.3 diagnostic hash or counts")
        results.update({f"{sid}/{i}":r for i,r in rows.items() if f"{sid}/{i}" in selected})
        runs[sid] = dict(man, manifest_sha256=sha(raw["manifest.json"]))
        paths.extend((p,sha(raw[n])) for n,p in files.items())
    return {"rows":results,"runs":runs,"loader_sha256":sha(Path(__file__).read_bytes())}
