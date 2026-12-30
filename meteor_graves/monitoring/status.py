#!/usr/bin/env python3
"""Show the latest recorded observation status without inspecting or controlling processes."""
import argparse
import datetime as dt
import json
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np

from report_writer_health import writer_health

from experimental_session import is_experimental_test
from observation import (
    UTC, archive_index, discover_sessions, finite_number, is_simulation, parse_utc,
    read_events, read_health, read_metadata,
)


def timestamp(value):
    try:
        return parse_utc(value).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def latest_field(records, *keys):
    for record in reversed(records):
        for key in keys:
            if key in record and record[key] is not None:
                return record[key]
    return None


def session_status(session, now, stale_seconds, scan_archives=True, include_events=True):
    warnings = []
    metadata = read_metadata(session, warnings)
    if is_simulation(session, metadata) or is_experimental_test(session, metadata):
        return None
    records = read_health(session, warnings)
    events = read_events(session, warnings) if include_events else None
    health_incomplete = any(
        "health.jsonl" in message or "invalid health line" in message
        for message in warnings
    )
    archives = [record for record in records if record.get("type") == "archive"]
    cumulative = [record for record in records if record.get("type") in ("archive", "stop")]
    first = next((timestamp(r.get("first_utc")) for r in archives
                  if timestamp(r.get("first_utc")) is not None), None)
    last = next((timestamp(r.get("last_utc")) for r in reversed(archives)
                 if timestamp(r.get("last_utc")) is not None), None)
    archive_paths = sorted((session / "spectra").glob("S*.npz"))
    indexed_names = archive_index(records, metadata.get("hop_s")) if not health_incomplete else {}
    needs_archive_timing = (
        first is None or last is None
        or any(path.name not in indexed_names for path in archive_paths)
    )
    if needs_archive_timing and scan_archives:
        archive_times = []
        for path in archive_paths:
            try:
                with np.load(path, allow_pickle=False) as archive:
                    times = np.asarray(archive["utc_unix"])
                    if times.ndim != 1 or times.dtype.kind not in "fi" or not np.all(np.isfinite(times)):
                        raise ValueError("invalid timestamps")
                    if len(times):
                        archive_times.extend((float(times.min()), float(times.max())))
            except (OSError, EOFError, ValueError, KeyError, zipfile.BadZipFile) as error:
                warnings.append(f"{session.name}/{path.name}: unreadable timing: {error}")
        if archive_times:
            first, last = min(archive_times), max(archive_times)
    health_times = [timestamp(record.get("utc")) for record in records]
    health_times = [value for value in health_times if value is not None]
    latest_health = max(health_times, default=None)
    age = now - latest_health if latest_health is not None else None
    queue_records = [r["queue"] for r in records if isinstance(r.get("queue"), dict)]
    peaks = [q.get("peak_depth") for q in queue_records if finite_number(q.get("peak_depth"))]
    capacity = latest_field(queue_records, "capacity")
    if capacity is None:
        capacity = metadata.get("queue_capacity_blocks")
    quality_known = events is not None and all(row.get("quality") for row in events)
    acquisition_utc = dt.datetime.fromtimestamp(last, UTC).isoformat() if last is not None else None
    if events is None:
        candidate_count = None
    else:
        candidate_count = len(events)
    return {
        "session_id": session.name,
        **writer_health(metadata, records, health_incomplete),
        "detector_version": metadata.get("version"),
        "simulation": False,
        "latest_acquisition_utc": acquisition_utc,
        "acquisition_span_s": last - first if first is not None and last is not None and last >= first else None,
        "candidate_count": candidate_count,
        "flagged_count": sum(row["quality"] != "candidate" for row in events) if quality_known else None,
        "controller_reported_lost_samples": latest_field(cumulative, "controller_reported_lost_samples", "lost_samples"),
        "internal_discarded_samples": latest_field(cumulative, "internal_discarded_samples"),
        "unknown_loss_events": latest_field(cumulative, "unknown_loss_events"),
        "gaps": latest_field(cumulative, "gaps"),
        "queue_peak_blocks": max(peaks, default=None),
        "queue_capacity_blocks": capacity,
        "processing_realtime_ratio": latest_field(records, "processing_realtime_ratio"),
        "archive_write_latency_s": latest_field(archives, "write_duration_s"),
        "recorded_free_gib": latest_field(archives, "free_gib_after", "free_gib"),
        "latest_health_utc": dt.datetime.fromtimestamp(latest_health, UTC).isoformat() if latest_health is not None else None,
        "health_age_s": age,
        "data_freshness": "unknown" if age is None or age < 0 else ("stale" if age > stale_seconds else "recent"),
        "last_recorded_stop_reason": latest_field([r for r in records if r.get("type") == "stop"], "reason"),
        "process_status": "not checked",
        "warnings": warnings,
        "_needs_archive_timing": needs_archive_timing,
        "_sort": max(value for value in (last, latest_health, timestamp(metadata.get("utc_created")), 0) if value is not None),
    }


def status(data_dir, stale_seconds=120, now=None):
    if not finite_number(stale_seconds) or stale_seconds <= 0:
        raise ValueError("Stale threshold must be a positive finite number.")
    now = dt.datetime.now(UTC).timestamp() if now is None else now
    sessions = []
    for path in discover_sessions(data_dir):
        info = session_status(path, now, stale_seconds, scan_archives=False, include_events=False)
        if info is not None:
            sessions.append((path, info))
    for index, (path, info) in enumerate(sessions):
        if info["_needs_archive_timing"]:
            info = session_status(path, now, stale_seconds, include_events=False)
            sessions[index] = (path, info)
    selected = max(sessions, key=lambda item: (item[1]["_sort"], item[1]["session_id"]), default=None)
    latest = selected[1] if selected is not None else None
    if latest is not None and selected is not None:
        events = read_events(selected[0], latest["warnings"])
        latest["candidate_count"] = len(events) if events is not None else None
        latest["flagged_count"] = (
            sum(row["quality"] != "candidate" for row in events)
            if events is not None and all(row.get("quality") for row in events) else None
        )
        latest.pop("_sort")
        latest.pop("_needs_archive_timing")
    return {
        "generated_utc": dt.datetime.fromtimestamp(now, UTC).isoformat(),
        "stale_after_s": stale_seconds,
        "process_status": "not checked",
        "current_disk_free_gib": shutil.disk_usage(data_dir).free / 2**30,
        "latest_session": latest,
        "note": "Recorded data and freshness do not establish whether an acquisition process is running. Synthetic sessions are excluded.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--stale-seconds", type=float, default=120)
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    args = parser.parse_args()
    try:
        result = status(args.data_dir, args.stale_seconds)
    except (OSError, ValueError) as error:
        parser.exit(2, f"ERROR: {error}\n")
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        print(f"Process status: {result['process_status']}")
        print(f"Current disk free: {result['current_disk_free_gib']:.2f} GiB")
        if result["latest_session"] is None:
            print("Latest session: unavailable")
        else:
            for key, value in result["latest_session"].items():
                if key != "warnings":
                    print(f"{key}: {value if value is not None else 'unavailable'}")
            for warning in result["latest_session"]["warnings"]:
                print(f"WARNING: {warning}", file=sys.stderr)
        print(result["note"])


if __name__ == "__main__":
    main()
