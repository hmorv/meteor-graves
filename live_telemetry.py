#!/usr/bin/env python3
"""Publish bounded, read-only station telemetry independently of reports."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

from experimental_session import is_experimental_test
from observation import UTC, parse_utc, reject_nonfinite
from report_assets import atomic_bytes

TAIL_BYTES = 64 * 1024
META_BYTES = 64 * 1024
SESSION_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z_[0-9a-f]{6}")
ARCHIVE_FIELDS = ("frames", "events", "gaps", "controller_reported_lost_samples",
                  "internal_discarded_samples", "unknown_loss_events")
QUEUE_FIELDS = ("depth", "capacity", "peak_depth", "pending_samples", "peak_pending_samples")


def natural(value):
    return value if type(value) is int and value >= 0 else None


def number(value):
    if type(value) is int:
        return value if 0 <= value <= 2**53-1 else None
    return value if isinstance(value, float) and math.isfinite(value) and value >= 0 else None


def command(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=3, check=False)
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def process_status():
    raw = command("systemctl", "show", "meteor-graves.service", "--no-pager",
                  "-p", "ActiveState", "-p", "SubState", "-p", "MainPID", "-p", "NRestarts")
    fields = dict(line.split("=", 1) for line in (raw or "").splitlines() if "=" in line)
    def integer(key):
        value = fields.get(key, "")
        return int(value) if re.fullmatch(r"[0-9]{1,15}", value) else None
    def state(key):
        value = fields.get(key, "")
        return value if re.fullmatch(r"[a-z-]{1,40}", value) else None
    return {"active_state": state("ActiveState"), "sub_state": state("SubState"),
            "main_pid": integer("MainPID"), "restarts": integer("NRestarts")}


def hardware(data):
    try:
        free_gib = shutil.disk_usage(data).free / 2**30
    except OSError:
        free_gib = None
    temp = re.fullmatch(r"temp=(-?[0-9]+(?:\.[0-9]+)?)'C", command("vcgencmd", "measure_temp") or "")
    throttled = re.fullmatch(r"throttled=(0x[0-9a-fA-F]{1,8})", command("vcgencmd", "get_throttled") or "")
    return {"filesystem_free_gib": free_gib, "temperature_c": float(temp[1]) if temp else None,
            "throttled_hex": throttled[1] if throttled else None}


def open_regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Not a regular telemetry input")
    stream = path.open("rb")
    st = os.fstat(stream.fileno())
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        stream.close()
        raise ValueError("Not an independent regular telemetry input")
    return stream


def parse_object(raw):
    value = json.loads(raw, parse_constant=reject_nonfinite)
    if not isinstance(value, dict):
        raise ValueError("Expected object")
    return value


def read_health_tail(path):
    """Read at most TAIL_BYTES from one observed EOF, ignoring partial edges."""
    with open_regular(path) as stream:
        end = os.fstat(stream.fileno()).st_size
        start = max(0, end - TAIL_BYTES)
        stream.seek(start)
        raw = stream.read(end - start)
    if start:
        raw = raw.split(b"\n", 1)[1] if b"\n" in raw else b""
    if not raw.endswith(b"\n"):
        raw = raw.rsplit(b"\n", 1)[0] if b"\n" in raw else b""
    records, invalid = [], 0
    for line in raw.splitlines():
        try:
            record = parse_object(line)
            parse_utc(record.get("utc"))
            if not isinstance(record.get("type"), str):
                raise ValueError("Missing record type")
            records.append(record)
        except (ValueError, UnicodeError, OverflowError):
            invalid += 1
    return records, invalid


def latest_session(data):
    """Select the newest conventionally named real directory, not a process ID."""
    warnings = []
    try:
        dirs = sorted((p for p in data.iterdir() if SESSION_ID.fullmatch(p.name)
                       and p.is_dir() and not p.is_symlink()), reverse=True)
    except OSError:
        return None, ["Observation directory unavailable"]
    if not dirs:
        return None, ["No matching recorded session"]
    session = dirs[0]
    result = {"session_id": session.name, "detector_version": None, "metadata_utc": None,
              "last_health_utc": None, "last_health_type": None, "last_archive_utc": None,
              "archive": None, "iq_queue": None}
    try:
        with open_regular(session / "session.json") as stream:
            raw = stream.read(META_BYTES + 1)
        if len(raw) > META_BYTES:
            raise ValueError("Oversize metadata")
        meta = parse_object(raw)
        if meta.get("simulation") is not False or is_experimental_test(session, meta):
            raise ValueError("Not explicit real observation")
        version = meta.get("version")
        result["detector_version"] = version if isinstance(version, str) and len(version) <= 40 else None
        parse_utc(meta.get("utc_created"))
        result["metadata_utc"] = meta["utc_created"]
    except (OSError, ValueError, UnicodeError, OverflowError):
        return result, ["Latest session metadata unavailable or not explicitly real"]
    try:
        records, invalid = read_health_tail(session / "health.jsonl")
    except (OSError, ValueError, UnicodeError, OverflowError):
        return result, ["Latest session health unavailable"]
    if invalid:
        warnings.append("Malformed complete records in bounded health tail; displayed records are not a validated log")
    if not records:
        return result, warnings + ["No complete health record in bounded tail"]
    last = records[-1]
    result.update(last_health_utc=last["utc"], last_health_type=last["type"])
    archive = next((r for r in reversed(records) if r["type"] == "archive"), None)
    if archive is not None:
        result["last_archive_utc"] = archive["utc"]
        result["archive"] = {key: natural(archive.get(key)) for key in ARCHIVE_FIELDS}
        result["archive"].update(write_duration_s=number(archive.get("write_duration_s")),
                                 processing_realtime_ratio=number(archive.get("processing_realtime_ratio")))
        queue = archive.get("queue")
        if isinstance(queue, dict):
            result["iq_queue"] = {key: natural(queue.get(key)) for key in QUEUE_FIELDS}
    return result, warnings


def sample(data, now=None):
    process = process_status()
    latest, warnings = latest_session(data)
    hw = hardware(data)
    return {"schema_version": 1, "sample_utc": (now or dt.datetime.now(UTC)).isoformat(),
            "stale_after_s": 120, "service": process, "recorded_session": latest,
            "hardware": hw, "warnings": warnings,
            "note": "Service state and latest recorded session are independent observations; no PID/session binding is established. Archive counters are cumulative as recorded, not live queue or writer backlog."}


def publish(data, output):
    data, output = Path(data).resolve(), Path(output).resolve()
    if data == output or data in output.parents or output in data.parents:
        raise ValueError("Telemetry output must be separate from observation data")
    if not data.is_dir() or not output.is_dir():
        raise ValueError("Data and provisioned output directories must exist")
    result = sample(data)
    raw = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(raw) > 16 * 1024:
        raise ValueError("Telemetry exceeds size limit")
    atomic_bytes(output / "live-status.json", raw)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        publish(args.data_dir, args.output_dir)
    except (OSError, ValueError) as error:
        parser.exit(2, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
