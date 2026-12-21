#!/usr/bin/env python3
"""Generate read-only UTC daily summaries from archived observations."""
import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np

from observation import (
    UTC, archive_index, discover_sessions, finite_number, is_simulation, iso_timestamp,
    read_classifications, read_events, read_health, read_metadata,
    session_time_bounds,
)


REPORT_VERSION = "2"
EVENT_FIELDS = [
    "candidate_id", "session_id", "event_id", "utc_start", "duration_s",
    "peak_bin_snr_db", "doppler_peak_hz", "quality", "classification",
]
HOURLY_FIELDS = [
    "hour_utc", "recorded_s", "valid_s", "broadband_veto_s", "overlap_s",
    "candidate_count", "flagged_count", "pending_count", "reviewed_count",
    "meteor_probable_count", "candidates_per_valid_hour", "coverage_45min",
    "rate_status", "compatibility_status",
]


def parse_date(value, now=None):
    today = (now or dt.datetime.now(UTC)).astimezone(UTC).date()
    if value == "today":
        return today
    if value == "yesterday":
        return today - dt.timedelta(days=1)
    parsed = dt.date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Date must use YYYY-MM-DD format.")
    return parsed


def archive_intervals(path, hop, start, end, warnings, session_name):
    """Load only time/validity arrays, never the compressed spectral matrix."""
    try:
        with np.load(path, allow_pickle=False) as archive:
            times = np.asarray(archive["utc_unix"])
            valid = np.asarray(archive["valid"])
            broad = np.asarray(archive["broadband"]) if "broadband" in archive else None
            if times.ndim != 1 or valid.ndim != 1 or len(times) != len(valid):
                raise ValueError("time and validity arrays must be aligned vectors")
            if times.dtype.kind not in "fi" or valid.dtype.kind not in "biu":
                raise ValueError("invalid timestamp or validity array type")
            if not np.all(np.isfinite(times)) or np.any((valid != 0) & (valid != 1)):
                raise ValueError("invalid timestamps or validity values")
            if broad is not None and (
                broad.ndim != 1 or len(broad) != len(times)
                or broad.dtype.kind not in "biu"
                or np.any((broad != 0) & (broad != 1))
            ):
                raise ValueError("invalid broadband array")
            if len(times) > 1 and np.any(np.diff(times) <= 0):
                raise ValueError("timestamps are not strictly increasing")
            if broad is None:
                warnings.append(f"{session_name}/{path.name}: broadband information missing")
            select = (times + hop / 2 > start) & (times - hop / 2 < end)
            times, valid = times[select], valid[select].astype(bool)
            broad = broad[select].astype(bool) if broad is not None else None
            if not len(times):
                return []
            # Adjacent frame centres can differ by one floating-point ULP.
            tolerance = max(1e-6, hop * 1e-5)
            breaks = np.diff(times) > hop + tolerance
            breaks |= np.diff(times) < hop - tolerance
            breaks |= valid[1:] != valid[:-1]
            if broad is not None:
                breaks |= broad[1:] != broad[:-1]
            indices = np.r_[0, np.flatnonzero(breaks) + 1, len(times)]
            intervals = []
            for left, right in zip(indices[:-1], indices[1:]):
                intervals.append((
                    max(start, float(times[left] - hop / 2)),
                    min(end, float(times[right - 1] + hop / 2)),
                    bool(valid[left]),
                    bool(broad[left]) if broad is not None else None,
                    session_name,
                ))
            return intervals
    except (OSError, EOFError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        warnings.append(f"{session_name}/{path.name}: unreadable spectral timing: {error}")
        return []


def exposure_by_hour(intervals, start):
    """Union frame intervals; count each time once and detect simultaneous sessions."""
    boundaries = []
    for left, right, valid, broad, session in intervals:
        if right > left:
            for when, delta in ((left, 1), (right, -1)):
                boundaries.append((when, delta, session, valid, broad))
    for hour in range(25):
        boundaries.append((start + hour * 3600, 0, "", False, False))
    boundaries.sort(key=lambda item: item[0])
    hours = [dict(recorded_s=0.0, valid_s=0.0, broadband_veto_s=0.0,
                  overlap_s=0.0, sessions=set(), unknown_broadband=False)
             for _ in range(24)]
    active = {}
    previous = start
    index = 0
    while index < len(boundaries):
        moment = boundaries[index][0]
        if moment > previous and active:
            hour = min(23, int((previous - start) // 3600))
            if hour >= 0:
                current = hours[hour]
                duration = moment - previous
                current["recorded_s"] += duration
                current["sessions"].update(active)
                if len(active) > 1:
                    current["overlap_s"] += duration
                states = [state for entries in active.values() for state in entries]
                if any(valid for valid, _ in states):
                    current["valid_s"] += duration
                    if any(valid and broad is True for valid, broad in states):
                        current["broadband_veto_s"] += duration
                    if any(valid and broad is None for valid, broad in states):
                        current["unknown_broadband"] = True
        while index < len(boundaries) and boundaries[index][0] == moment:
            _, delta, session, valid, broad = boundaries[index]
            if delta == 1:
                active.setdefault(session, []).append((valid, broad))
            elif delta == -1:
                active[session].remove((valid, broad))
                if not active[session]:
                    del active[session]
            index += 1
        previous = moment
    return hours


def compatibility_metadata(metadata):
    source = metadata.get("source")
    source = source if isinstance(source, dict) else {}
    relevant_source = {
        key: value for key, value in source.items()
        if key not in ("rates", "queue_capacity_blocks")
    }
    for key in ("type", "firmware", "controls"):
        value = relevant_source.get(key)
        if value is None or value == "" or value == "unknown" or (key == "controls" and not isinstance(value, dict)):
            relevant_source[key] = None
    return {
        **{key: metadata.get(key) for key in
           ("version", "config", "sample_rate", "fft_size", "hop_s", "window")},
        "source": relevant_source,
    }


def compare_metadata(left, right):
    if left is None or right is None:
        return "unknown"
    if isinstance(left, dict) and isinstance(right, dict):
        if not left or not right:
            return "unknown"
        common = left.keys() & right.keys()
        states = [compare_metadata(left[key], right[key]) for key in common]
        if "incompatible" in states:
            return "incompatible"
        if left.keys() != right.keys() or "unknown" in states:
            return "unknown"
        return "compatible"
    if type(left) is not type(right) or left != right:
        return "incompatible"
    return "compatible"


def compatibility_status(session_names, signatures):
    names = sorted(session_names)
    if len(names) < 2:
        return "not_applicable"
    states = [
        compare_metadata(signatures.get(left), signatures.get(right))
        for index, left in enumerate(names) for right in names[index + 1:]
    ]
    if "incompatible" in states:
        return "incompatible"
    if "unknown" in states:
        return "unknown"
    return "compatible"


def health_summary(records):
    cumulative = [r for r in records if r.get("type") in ("archive", "stop")]
    def latest(*keys):
        for record in reversed(cumulative):
            for key in keys:
                if record.get(key) is not None:
                    return record[key]
        return None
    interruptions = [
        {key: r.get(key) for key in ("utc", "type", "reason", "message")}
        for r in records if r.get("type") in
        ("gap", "acquisition_loss", "receiver_stop_failure", "clock_discontinuity", "error", "stop")
    ]
    return {
        "scope": "whole session, not restricted to the report day",
        "controller_reported_lost_samples": next(
            (r.get("controller_reported_lost_samples", r.get("lost_samples"))
             for r in reversed(cumulative)
             if r.get("controller_reported_lost_samples", r.get("lost_samples")) is not None), None),
        "internal_discarded_samples": latest("internal_discarded_samples"),
        "unknown_loss_events": latest("unknown_loss_events"),
        "gaps": latest("gaps"),
        "interruptions": interruptions,
    }


def build_report(data_dir, day, now=None):
    start = dt.datetime.combine(day, dt.time(), UTC).timestamp()
    end = start + 86400
    warnings, intervals, events, sessions = [], [], [], []
    ambiguous_intervals = []
    events_without_coverage = set()
    excluded_simulations = []
    for session in discover_sessions(data_dir):
        local = []
        metadata = read_metadata(session, local)
        if is_simulation(session, metadata):
            excluded_simulations.append(session.name)
            continue
        session_events = read_events(session, local)
        reviews = read_classifications(session, local)
        records = read_health(session, local)
        health_incomplete = any(
            "health.jsonl" in message or "invalid health line" in message
            for message in local
        )
        lower, upper = session_time_bounds(metadata, records, health_incomplete)
        potential = (max(start, lower if lower is not None else start),
                     min(end, upper if upper is not None else end))
        events_complete = session_events is not None and not any(
            "events.csv" in message and
            ("incomplete" in message or "invalid" in message or "missing" in message)
            for message in local
        ) and not any("ignored invalid event" in message or "duplicate event ID" in message for message in local)
        uncertain = []
        if not events_complete:
            uncertain.append(potential)
        hop = metadata.get("hop_s")
        spectra_dir = session / "spectra"
        archives = sorted(spectra_dir.glob("S*.npz")) if spectra_dir.is_dir() else []
        index = archive_index(records, hop) if not health_incomplete else {}
        if not archives:
            local.append(f"{session.name}: no spectral archives; exposure is unknown")
            uncertain.append(potential)
        known_archives = {path.name for path in archives}
        for record in records:
            if record.get("type") == "archive" and isinstance(record.get("file"), str):
                if record["file"] not in known_archives:
                    local.append(f"{session.name}: recorded archive {record['file']} is missing")
                    uncertain.append(index.get(record["file"], potential))
        session_intervals = []
        if not finite_number(hop) or hop <= 0:
            local.append(f"{session.name}: missing or invalid hop_s; exposure is unknown")
            uncertain.append(potential)
        else:
            for path in archives:
                indexed = index.get(path.name)
                if indexed is not None and (indexed[1] <= start or indexed[0] >= end):
                    continue
                previous_warnings = len(local)
                session_intervals.extend(archive_intervals(path, hop, start, end, local, session.name))
                if any("unreadable spectral timing" in message for message in local[previous_warnings:]):
                    uncertain.append(indexed if indexed is not None else potential)
        selected = [row for row in (session_events or []) if start <= row["_timestamp"] < end]
        affected = [(max(start, left), min(end, right)) for left, right in uncertain
                    if left < end and right > start]
        if not selected and not session_intervals and not affected:
            continue
        ambiguous_intervals.extend((left, right, session.name) for left, right in affected)
        if affected:
            local.append(f"{session.name}: incomplete data may affect the requested UTC day")
        intervals.extend(session_intervals)
        for row in selected:
            event_id = row["id"].strip()
            classification = reviews.get(event_id, "")
            if not any(
                valid and left - .001 <= row["_timestamp"] <= right + .001
                for left, right, valid, _, _ in session_intervals
            ):
                events_without_coverage.add(int((row["_timestamp"] - start) // 3600))
                local.append(
                    f"{session.name}/{event_id}: event start is not covered by available valid frames"
                )
            events.append({
                "candidate_id": f"{session.name}/{event_id}",
                "session_id": session.name,
                "event_id": event_id,
                "utc_start": row["utc_start"],
                "duration_s": row.get("duration_s", ""),
                "peak_bin_snr_db": row.get("peak_bin_snr_db", ""),
                "doppler_peak_hz": row.get("doppler_peak_hz", ""),
                "quality": row.get("quality", ""),
                "classification": classification or "pending",
                "_timestamp": row["_timestamp"],
            })
        sessions.append({
            "session_id": session.name, "detector_version": metadata.get("version"),
            "configuration": metadata.get("config"), "sample_rate": metadata.get("sample_rate"),
            "source": metadata.get("source"),
            "hop_s": hop, "window": metadata.get("window"), "fft_size": metadata.get("fft_size"),
            "health": health_summary(records),
            "events_complete": events_complete,
            "potentially_incomplete_intervals_utc": [
                {"start": iso_timestamp(left), "end": iso_timestamp(right)}
                for left, right in affected
            ],
            "inputs": [str(session / "session.json"), str(session / "events.csv"),
                       str(session / "health.jsonl"), str(session / "review" / "manual_review.csv")]
                      + [str(path) for path in archives],
            "_signature": compatibility_metadata(metadata),
        })
        warnings.extend(local)
    events.sort(key=lambda row: (row["_timestamp"], row["candidate_id"]))
    signatures = {session["session_id"]: session["_signature"] for session in sessions}
    hourly = exposure_by_hour(intervals, start)
    for hour, summary in enumerate(hourly):
        selected = [event for event in events if int((event["_timestamp"] - start) // 3600) == hour]
        affected_sessions = sorted({
            name for left, right, name in ambiguous_intervals
            if left < start + (hour + 1) * 3600 and right > start + hour * 3600
        })
        compatibility = compatibility_status(
            summary["sessions"] | set(affected_sessions), signatures
        )
        flags_known = all(event["quality"] for event in selected)
        reviewed = [event for event in selected if event["classification"].lower() not in ("", "pending")]
        summary.update(
            hour_utc=iso_timestamp(start + hour * 3600),
            candidate_count=len(selected),
            flagged_count=sum(e["quality"] != "candidate" for e in selected) if flags_known else None,
            pending_count=len(selected) - len(reviewed),
            reviewed_count=len(reviewed),
            meteor_probable_count=sum(e["classification"].lower() == "meteor_probable" for e in reviewed),
            coverage_45min=summary["valid_s"] >= 2700,
            compatibility_status=compatibility,
            potentially_affected_sessions=affected_sessions,
        )
        if summary["overlap_s"] > 1e-6:
            summary["rate_status"] = "overlapping sessions; rate withheld"
            warnings.append(f"{summary['hour_utc']}: overlapping sessions; candidate counts may duplicate events")
        elif affected_sessions:
            summary["rate_status"] = "incomplete session data may affect this hour; rate withheld"
        elif compatibility in ("incompatible", "unknown"):
            summary["rate_status"] = "incompatible or unknown session configurations; rate withheld"
            warnings.append(f"{summary['hour_utc']}: mixed detector versions or configurations")
        elif hour in events_without_coverage:
            summary["rate_status"] = "candidate outside available valid frames; rate withheld"
        elif not summary["valid_s"]:
            summary["rate_status"] = "no valid exposure"
        else:
            summary["rate_status"] = "available"
        summary["candidates_per_valid_hour"] = (
            3600 * len(selected) / summary["valid_s"] if summary["rate_status"] == "available" else None
        )
        if summary.pop("unknown_broadband"):
            summary["broadband_veto_s"] = None
        summary["sessions"] = sorted(summary["sessions"])
    contributing = {
        name for hour in hourly
        for name in hour["sessions"] + hour["potentially_affected_sessions"]
    }
    day_compatibility = compatibility_status(contributing, signatures)
    if day_compatibility in ("unknown", "incompatible"):
        warnings.append("Report includes different or unknown detector versions/configurations; compare sessions separately.")
    if not sessions:
        warnings.append("No applicable observation sessions were identified; coverage and candidate counts are incomplete or absent.")
    total_valid = sum(hour["valid_s"] for hour in hourly)
    rate_safe = (
        total_valid > 0 and day_compatibility not in ("unknown", "incompatible")
        and not ambiguous_intervals
        and all(item["events_complete"] for item in sessions)
        and not any(hour["overlap_s"] > 1e-6 for hour in hourly)
        and not any(hour["rate_status"] not in ("available", "no valid exposure") for hour in hourly)
    )
    reviewed = [event for event in events if event["classification"].lower() not in ("", "pending")]
    totals = {
        "recorded_s": sum(hour["recorded_s"] for hour in hourly),
        "valid_s": total_valid,
        "overlap_s": sum(hour["overlap_s"] for hour in hourly),
        "candidate_count": len(events),
        "flagged_count": sum(e["quality"] != "candidate" for e in events) if all(e["quality"] for e in events) else None,
        "pending_count": len(events) - len(reviewed),
        "reviewed_count": len(reviewed),
        "meteor_probable_count": sum(e["classification"].lower() == "meteor_probable" for e in reviewed),
        "candidates_per_valid_hour": 3600 * len(events) / total_valid if rate_safe else None,
        "compatibility_status": day_compatibility,
        "counts_note": "Counts include available rows only and can be incomplete or duplicated across overlapping sessions.",
    }
    for item in sessions:
        item.pop("_signature")
    for event in events:
        event.pop("_timestamp")
    generated = (now or dt.datetime.now(UTC)).astimezone(UTC).isoformat()
    source_files = [Path(__file__), Path(__file__).with_name("observation.py")]
    provenance = {
        "report_schema_version": REPORT_VERSION,
        "generated_utc": generated, "data_directory": str(Path(data_dir).resolve()),
        "analysis_source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
        "input_checksums": "not calculated; input paths are listed per session",
        "exposure_method": "union of archived frame-centred hop intervals, clipped to UTC hours",
    }
    return {
        "date_utc": day.isoformat(), "provenance": provenance,
        "sessions": sessions, "excluded_synthetic_sessions": excluded_simulations,
        "totals": totals, "events": events, "hourly": hourly, "warnings": warnings,
        "limitations": [
            "Candidates are not confirmed meteors; apparent Doppler is frequency displacement, not velocity.",
            "Exposure covers archived frame-centred hop intervals only; missing archives and unreported losses are unknown.",
            "Overlapping sessions can duplicate candidates; affected hourly rates are withheld.",
            "Broadband veto time is not subtracted from valid exposure; the rate is a raw candidate rate.",
            "Archives and review files may change during analysis; this report is not an atomic snapshot.",
        ],
    }


def histogram(events, field, edges):
    counts = [0] * (len(edges) + 1)
    missing = 0
    for event in events:
        try:
            value = float(event[field])
            if not math.isfinite(value):
                raise ValueError("nonfinite")
        except (ValueError, TypeError, KeyError):
            missing += 1
            continue
        index = 0
        while index < len(edges) and value >= edges[index]:
            index += 1
        counts[index] += 1
    labels = [f"< {edges[0]}"] + [
        f"{left} to < {right}" for left, right in zip(edges, edges[1:])
    ] + [f">= {edges[-1]}"]
    return list(zip(labels, counts)) + [("missing or invalid", missing)]


def html_report(report):
    escape = lambda value: html.escape(str(value))
    def table(headers, rows):
        head = "".join(f"<th>{escape(value)}</th>" for value in headers)
        body = "".join("<tr>" + "".join(f"<td>{escape('unknown' if value is None else value)}</td>" for value in row) + "</tr>" for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    hourly = table(HOURLY_FIELDS, ([row.get(key) for key in HOURLY_FIELDS] for row in report["hourly"]))
    sections = []
    for title, field, edges in (
        ("Duration distribution (seconds)", "duration_s", [0.1, 0.5, 1, 10]),
        ("Peak spectral SNR distribution (dB)", "peak_bin_snr_db", [13, 20, 30, 40]),
        ("Apparent Doppler distribution (Hz)", "doppler_peak_hz", [-1000, -250, 0, 250, 1000]),
    ):
        sections.append(f"<h2>{escape(title)}</h2>" + table(["Range", "Candidates"], histogram(report["events"], field, edges)))
    health = table(
        ["Session", "Version", "Health (whole session)"],
        ((s["session_id"], s["detector_version"], json.dumps(s["health"], ensure_ascii=True)) for s in report["sessions"]),
    )
    configurations = table(
        ["Session", "Version", "Sample rate", "Station configuration", "Receiver source"],
        ((s["session_id"], s["detector_version"], s["sample_rate"],
          json.dumps(s["configuration"], ensure_ascii=True),
          json.dumps(s["source"], ensure_ascii=True)) for s in report["sessions"]),
    )
    warnings = "".join(f"<li>{escape(item)}</li>" for item in report["warnings"]) or "<li>None reported; absence of warnings does not prove complete coverage.</li>"
    limitations = "".join(f"<li>{escape(item)}</li>" for item in report["limitations"])
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>Daily observation report</title><style>body{font-family:sans-serif;max-width:95rem;margin:auto;padding:1rem;line-height:1.4}table{border-collapse:collapse;display:block;overflow-x:auto}th,td{border:1px solid #aaa;padding:.3rem;text-align:left}th{background:#eee}td{overflow-wrap:anywhere}code{overflow-wrap:anywhere}</style></head><body>"
        f"<h1>UTC observation report: {escape(report['date_utc'])}</h1>"
        "<p>Raw candidates are not confirmed meteors. The 45-minute criterion is shown separately from raw counts; unavailable rates are not zero.</p>"
        "<h2>Daily totals</h2><pre>" + escape(json.dumps(report["totals"], indent=2)) + "</pre>"
        "<h2>Hourly candidates and coverage</h2>" + hourly + "".join(sections)
        + "<h2>Operational health and interruptions</h2>" + health
        + "<h2>Detector versions and station configurations</h2>" + configurations
        + "<h2>Warnings and incomplete data</h2><ul>" + warnings + "</ul>"
        + "<h2>Scientific limitations</h2><ul>" + limitations + "</ul>"
        + "<h2>Analysis provenance</h2><pre>" + escape(json.dumps(report["provenance"], indent=2)) + "</pre>"
        + "</body></html>"
    )


def write_report(report, data_dir, output_dir):
    destination = (Path(output_dir) / report["date_utc"]).resolve()
    data = Path(data_dir).resolve()
    if destination == data or data in destination.parents:
        raise ValueError("Report output must be outside the observation data directory.")
    destination.mkdir(parents=True, exist_ok=True)
    for filename in ("summary.json", "events.csv", "hourly.csv", "report.html"):
        path = destination / filename
        if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
            raise ValueError(f"Refusing to overwrite a linked file: {path}")
    with (destination / "summary.json").open("w", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    for filename, fields, rows in (
        ("events.csv", EVENT_FIELDS, report["events"]),
        ("hourly.csv", HOURLY_FIELDS, report["hourly"]),
    ):
        with (destination / filename).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    (destination / "report.html").write_text(html_report(report), encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="UTC date: today, yesterday, or YYYY-MM-DD.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports") / "daily")
    args = parser.parse_args()
    try:
        day = parse_date(args.date)
        report = build_report(args.data_dir, day)
        destination = write_report(report, args.data_dir, args.output_dir)
    except (OSError, ValueError) as error:
        parser.exit(2, f"ERROR: {error}\n")
    print(f"Report written to {destination}")
    for warning in report["warnings"]:
        print(f"WARNING: {warning}", file=sys.stderr)


if __name__ == "__main__":
    main()
