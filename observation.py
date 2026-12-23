#!/usr/bin/env python3
"""Read-only helpers for observation reporting."""
import csv
import datetime as dt
import io
import json
import math
from pathlib import Path


UTC = dt.timezone.utc


def reject_nonfinite(value):
    raise ValueError(f"non-finite JSON value: {value}")


def parse_utc(value):
    if not isinstance(value, str):
        raise ValueError("UTC timestamp must be a string")
    result = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("UTC timestamp has no timezone")
    return result.astimezone(UTC)


def iso_timestamp(value):
    return dt.datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z")


def finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def timestamp_or_none(value):
    try:
        return parse_utc(value).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def trustworthy_health_clock(records):
    if any(r.get("type") == "clock_discontinuity" for r in records):
        return False
    clock_times = [timestamp_or_none(r.get("utc")) for r in records]
    if any(value is None for value in clock_times):
        return False
    valid_times = [value for value in clock_times if value is not None]
    return all(later >= earlier for earlier, later in zip(valid_times, valid_times[1:]))


def session_time_bounds(metadata, records, health_incomplete=False):
    """Conservative bounds; None denotes an unbounded endpoint."""
    if health_incomplete or not trustworthy_health_clock(records):
        return None, None
    clock_times = [timestamp_or_none(r.get("utc")) for r in records]
    created = timestamp_or_none(metadata.get("utc_created"))
    starts = [timestamp_or_none(r.get("utc")) for r in records if r.get("type") == "start"]
    values = [value for value in [created, *clock_times] if value is not None]
    for record in records:
        for key in ("first_utc", "last_utc"):
            if key in record:
                stamp = timestamp_or_none(record[key])
                if stamp is None:
                    return None, None
                values.append(stamp)
    if not values:
        return None, None
    lower = min(values) - 1 if created is not None or any(v is not None for v in starts) else None
    upper = max(values) + 1 if records and records[-1].get("type") == "stop" else None
    return lower, upper


def archive_index(records, hop):
    """Use unique, internally consistent detector archive health records."""
    if not finite_number(hop) or hop <= 0 or not trustworthy_health_clock(records):
        return {}
    grouped = {}
    for record in records:
        name = record.get("file")
        if record.get("type") == "archive" and isinstance(name, str):
            grouped.setdefault(name, []).append(record)
    index = {}
    for name, entries in grouped.items():
        if len(entries) != 1:
            continue
        record = entries[0]
        first = timestamp_or_none(record.get("first_utc"))
        last = timestamp_or_none(record.get("last_utc"))
        frames = record.get("frames")
        if (first is None or last is None or type(frames) is not int or frames < 1
                or last < first or abs((last - first) - (frames - 1) * hop) > .002):
            continue
        index[name] = (first - hop / 2 - .001, last + hop / 2 + .001)
    return index


def discover_sessions(data_dir):
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        raise ValueError(f"Data directory does not exist: {data_dir}")
    return sorted(
        path for path in data_dir.iterdir()
        if path.is_dir() and any(
            (path / name).exists()
            for name in ("session.json", "events.csv", "health.jsonl", "spectra")
        )
    )


def read_metadata(session, warnings):
    path = session / "session.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_nonfinite)
        if not isinstance(value, dict):
            raise ValueError("expected a JSON object")
        return value
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        warnings.append(f"{session.name}: metadata missing or unreadable: {error}")
        return {}


def complete_lines(path, warnings, required=True):
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        if required or path.exists():
            warnings.append(f"{path}: missing or unreadable: {error}")
        return None
    if text and not text.endswith(("\n", "\r")):
        warnings.append(f"{path}: ignored incomplete trailing line")
        text = text.rsplit("\n", 1)[0] + "\n" if "\n" in text else ""
    return text


def read_health(session, warnings):
    text = complete_lines(session / "health.jsonl", warnings)
    if text is None:
        return []
    records = []
    for number, line in enumerate(text.splitlines(), 1):
        try:
            record = json.loads(line, parse_constant=reject_nonfinite)
            if not isinstance(record, dict):
                raise ValueError("expected an object")
            records.append(record)
        except (json.JSONDecodeError, ValueError) as error:
            warnings.append(f"{session.name}: invalid health line {number}: {error}")
    return records


def read_csv_rows(path, required_fields, warnings, required=True):
    text = complete_lines(path, warnings, required)
    if text is None:
        return None
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if not reader.fieldnames or not required_fields.issubset(reader.fieldnames):
            warnings.append(f"{path}: missing required CSV columns")
            return None
        rows = []
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                warnings.append(f"{path}: ignored incomplete CSV row")
                continue
            rows.append(row)
        return rows
    except csv.Error as error:
        warnings.append(f"{path}: invalid CSV: {error}")
        return None


def read_events(session, warnings):
    rows = read_csv_rows(session / "events.csv", {"id", "utc_start"}, warnings)
    if rows is None:
        return None
    events = []
    seen = set()
    for row in rows:
        event_id = row["id"].strip()
        try:
            timestamp = parse_utc(row["utc_start"]).timestamp()
            if not event_id:
                raise ValueError("missing event ID")
        except (ValueError, TypeError, OverflowError) as error:
            warnings.append(f"{session.name}: ignored invalid event: {error}")
            continue
        if event_id in seen:
            warnings.append(f"{session.name}: duplicate event ID {event_id}; ignored")
            continue
        seen.add(event_id)
        row["_timestamp"] = timestamp
        events.append(row)
    return events


def read_classifications(session, warnings):
    rows = read_csv_rows(
        session / "review" / "manual_review.csv",
        {"id", "classification"}, warnings, required=False,
    )
    if rows is None:
        return {}
    result = {}
    for row in rows:
        event_id = row["id"].strip()
        if not event_id:
            warnings.append(f"{session.name}: manual review row without ID")
        elif event_id in result:
            warnings.append(f"{session.name}: duplicate manual review ID {event_id}")
            result[event_id] = ""
        else:
            result[event_id] = row["classification"].strip()
    return result


def is_simulation(session, metadata):
    return bool(metadata.get("simulation", False)) or session.name.endswith("_SIM")
