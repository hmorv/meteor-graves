#!/usr/bin/env python3
"""Build a verified, non-terminal acknowledgement-prefix copy for desktop reports."""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid
import zipfile

# Direct execution by an absolute implementation path (including the SSH
# helper) must resolve the complete checkout just like the root entry point.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from observation import parse_utc, reject_nonfinite

MIB = 2**20
LOG_LIMIT = 64 * MIB
META_LIMIT = MIB
BLOCK = MIB
SESSION_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z_[0-9a-f]{6}(?:_SIM)?\Z")
FIELDS = ("id", "utc_start", "utc_end", "duration_s", "peak_bin_snr_db",
          "doppler_peak_hz", "doppler_min_hz", "doppler_max_hz", "hits",
          "quality", "segment", "spectrogram")
NPZ_MEMBERS = {name + ".npy" for name in (
    "utc_unix", "doppler_axis_hz", "power_db_x10", "valid",
    "peak_bin_snr_db", "peak_doppler_hz", "broadband", "segment", "noise_dbfs")}
MARKER = "checkpoint.json"


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def path_identity(path, directory=False):
    """Reject links, Windows junctions/reparse points, and non-regular inputs."""
    s = path.lstat()
    mode = stat.S_ISDIR if directory else stat.S_ISREG
    if (not mode(s.st_mode) or getattr(s, "st_file_attributes", 0) & 0x400
            or (not directory and s.st_nlink != 1)):
        raise ValueError(f"Refusing linked or non-regular path: {path}")
    if directory:
        return s.st_dev, s.st_ino
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def check_parents(path):
    # Inspect before resolving, including Windows junctions.
    for folder in reversed(path.parents):
        path_identity(folder, directory=True)


def safe_file(root, relative):
    path = root / relative
    if path.parent != root:
        path_identity(path.parent, directory=True)
    path_identity(path)
    return path


def read_limited(path, limit, prefix=False):
    before = path_identity(path)
    size = before[2]
    if size > limit:
        raise ValueError(f"Metadata exceeds size limit: {path}")
    with path.open("rb") as stream:
        raw = stream.read(size)
    after = path_identity(path)
    if (len(raw) != size or before[:2] != after[:2] or after[2] < size
            or (not prefix and before != after)):
        raise ValueError(f"Input changed during read: {path}")
    return raw, before


def complete(raw):
    # Detector uses newline-terminated, single-line JSON and single-line CSV rows.
    return raw[:raw.rfind(b"\n") + 1]


def json_object(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    obj = json.loads(raw, parse_constant=reject_nonfinite, object_pairs_hook=pairs)
    if not isinstance(obj, dict):
        raise ValueError("Expected JSON object")
    return obj


def check_meta(meta, session_id, allow_simulation):
    writer = meta.get("archive_writer")
    if (meta.get("version") != "1.2.0-dev" or not isinstance(writer, dict)
            or type(writer.get("schema_version")) is not int
            or writer["schema_version"] != 1 or writer.get("mode") != "async_experimental"):
        raise ValueError("Require experimental async detector 1.2.0-dev, writer schema 1")
    simulation = meta.get("simulation")
    if type(simulation) is not bool or simulation != session_id.endswith("_SIM"):
        raise ValueError("Inconsistent simulation identity")
    if simulation and not allow_simulation:
        raise ValueError("Simulation requires --allow-simulation")
    parse_utc(meta.get("utc_created"))


def acknowledgements(raw):
    records = [json_object(line) for line in raw.splitlines()]
    if not records or records[0].get("type") != "start":
        raise ValueError("Missing complete acquisition start")
    events, spectra = [], []
    for i, record in enumerate(records):
        parse_utc(record.get("utc"))
        kind = record.get("type")
        if not isinstance(kind, str):
            raise ValueError("Missing health record type")
        if kind in {"stop", "error", "receiver_stop_failure"} or (kind == "start" and i):
            raise ValueError("Require a non-terminal prefix without a recorded fatal error")
        if kind == "event_archive":
            eid = f"E{len(events)+1:06d}"
            if record.get("event_id") != eid:
                raise ValueError("Non-contiguous or duplicate event acknowledgement")
            events.append(eid)
        elif kind == "archive":
            name = f"S{len(spectra)+1:06d}.npz"
            if record.get("file") != name:
                raise ValueError("Non-contiguous or duplicate spectral acknowledgement")
            frames, valid = record.get("frames"), record.get("valid_frames")
            if (type(frames) is not int or frames <= 0 or type(valid) is not int
                    or not 0 <= valid <= frames
                    or parse_utc(record.get("last_utc")) < parse_utc(record.get("first_utc"))):
                raise ValueError("Invalid archive acknowledgement")
            counter = record.get("events")
            if type(counter) is not int or counter != len(events):
                raise ValueError("Archive event counter differs from acknowledged CSV prefix")
            spectra.append(record)
    if not spectra:
        raise ValueError("No acknowledged spectral archive yet")
    return records, events, spectra


def event_prefix(raw, ids):
    lines = complete(raw).splitlines(keepends=True)
    if len(lines) < len(ids) + 1:
        raise ValueError("Missing acknowledged event CSV rows")

    def row(line):
        return next(csv.reader([line.decode("utf-8").rstrip("\r\n")], strict=True))

    if tuple(row(lines[0])) != FIELDS:
        raise ValueError("Unexpected event CSV header")
    for eid, line in zip(ids, lines[1:]):
        values = row(line)
        if (len(values) != len(FIELDS) or values[0] != eid
                or values[-1] != f"events/{eid}.npz"):
            raise ValueError("Event CSV acknowledgement or archive path mismatch")
        if parse_utc(values[2]) < parse_utc(values[1]):
            raise ValueError("Invalid candidate interval")
    # Any later complete or partial CSV rows are outside this health cut.
    return b"".join(lines[:len(ids)+1])


def verify_prefix(path, expected, identity):
    before = path_identity(path)
    with path.open("rb") as stream:
        actual = stream.read(len(expected))
    after = path_identity(path)
    if (before[:2] != identity[:2] or after[:2] != identity[:2]
            or before[2] < len(expected) or after[2] < len(expected) or actual != expected):
        raise ValueError(f"Captured log prefix changed: {path}")


def check_space(path, reserve, remaining=0):
    if shutil.disk_usage(path).free < reserve + remaining:
        raise ValueError("Insufficient destination free space")


def digest_file(path, expected_size):
    identity = path_identity(path)
    if identity[2] != expected_size:
        raise ValueError(f"Unexpected file size: {path}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        remaining = expected_size
        while remaining:
            content = f.read(min(BLOCK, remaining))
            if not content:
                raise ValueError(f"File truncated: {path}")
            h.update(content)
            remaining -= len(content)
        if f.read(1):
            raise ValueError(f"File grew: {path}")
    if path_identity(path) != identity:
        raise ValueError(f"File changed while verifying: {path}")
    return h.hexdigest()


def copy_archive(source, target, expected, reserve):
    if path_identity(source) != expected:
        raise ValueError(f"Archive changed before copying: {source}")
    h = hashlib.sha256()
    remaining = expected[2]
    with source.open("rb") as src, target.open("xb") as dst:
        while remaining:
            check_space(target.parent, reserve, min(BLOCK, remaining))
            chunk = src.read(min(BLOCK, remaining))
            if not chunk:
                raise ValueError(f"Archive truncated: {source}")
            dst.write(chunk)
            h.update(chunk)
            remaining -= len(chunk)
        if src.read(1):
            raise ValueError(f"Archive grew: {source}")
        dst.flush()
        os.fsync(dst.fileno())
    if path_identity(source) != expected:
        raise ValueError(f"Archive changed while copying: {source}")
    checksum = h.hexdigest()
    if digest_file(target, expected[2]) != checksum:
        raise ValueError(f"Copied archive checksum mismatch: {target}")
    # CRC validates compressed members without interpreting or modifying DSP values.
    with zipfile.ZipFile(target) as archive:
        members = archive.namelist()
        if len(members) != len(NPZ_MEMBERS) or set(members) != NPZ_MEMBERS:
            raise ValueError(f"Unexpected NPZ members: {source}")
        if archive.testzip() is not None:
            raise ValueError(f"Invalid NPZ CRC: {source}")
    return checksum


def write_bytes(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if digest_file(path, len(raw)) != sha(raw):
        raise ValueError(f"Copied metadata checksum mismatch: {path}")


def build_checkpoint(session, output_root, *, allow_simulation=False,
                     max_bytes=1024*MIB, reserve_bytes=2048*MIB):
    """Copy one acknowledged prefix; publish a unique bundle only on success.

    Source metadata and NPZs must be immutable after publication; logs append
    only. This is not a filesystem snapshot or proof of scientific validity.
    """
    if type(max_bytes) is not int or max_bytes <= 0 or type(reserve_bytes) is not int or reserve_bytes < 0:
        raise ValueError("Invalid storage budget")
    session = Path(os.path.abspath(session))
    root = Path(os.path.abspath(output_root))
    check_parents(session)
    check_parents(root)
    if (not SESSION_ID.fullmatch(session.name) or (session / MARKER).exists()
            or (session / MARKER).is_symlink()):
        raise ValueError("Require an original detector session, not a checkpoint")
    session_identity = path_identity(session, directory=True)
    if root == session.parent or root in session.parents or session.parent in root.parents:
        raise ValueError("Output must be outside the observation data tree")
    root.mkdir(exist_ok=True)
    path_identity(root, directory=True)
    dirs = {n: path_identity(session/n, directory=True) for n in ("spectra", "events")}

    captured = now()
    meta_path = safe_file(session, "session.json")
    meta_raw, meta_id = read_limited(meta_path, META_LIMIT)
    meta = json_object(meta_raw)
    check_meta(meta, session.name, allow_simulation)
    health_path = safe_file(session, "health.jsonl")
    health_raw, health_id = read_limited(health_path, LOG_LIMIT, prefix=True)
    health_read_utc = now()
    health = complete(health_raw)
    records, ids, spectra = acknowledgements(health)
    event_path = safe_file(session, "events.csv")
    event_raw, event_id = read_limited(event_path, LOG_LIMIT, prefix=True)
    events = event_prefix(event_raw, ids)

    payloads = {"session.json": meta_raw, "health.jsonl": health, "events.csv": events}
    names = [f"spectra/{r['file']}" for r in spectra] + [f"events/{eid}.npz" for eid in ids]
    inventory = {name: path_identity(safe_file(session, name)) for name in names}
    total = sum(len(raw) for raw in payloads.values()) + sum(s[2] for s in inventory.values())
    if total > max_bytes:
        raise ValueError(f"Checkpoint payload exceeds work budget ({total} bytes)")
    check_space(root, reserve_bytes, total)
    token = uuid.uuid4().hex
    target = root / ("checkpoint-" + token)
    stage = Path(tempfile.mkdtemp(prefix=".checkpoint-stage-", dir=root))
    try:
        dest = stage / "data" / session.name
        dest.mkdir(parents=True)
        for folder in dirs:
            (dest/folder).mkdir()
        hashes = {}
        for name, raw in payloads.items():
            check_space(root, reserve_bytes, len(raw))
            write_bytes(dest/name, raw)
            hashes[name] = {"size_bytes": len(raw), "sha256": sha(raw)}
        for name, identity in inventory.items():
            checksum = copy_archive(safe_file(session, name), dest/name, identity, reserve_bytes)
            hashes[name] = {"size_bytes": identity[2], "sha256": checksum}
        # Detect ordinary mutation/replacement of the selected prefix during copying.
        if (path_identity(session, directory=True) != session_identity
                or any(path_identity(session/n, directory=True) != ident for n, ident in dirs.items())
                or path_identity(meta_path) != meta_id
                or read_limited(meta_path, META_LIMIT)[0] != meta_raw):
            raise ValueError("Source session metadata or directory changed")
        verify_prefix(health_path, health, health_id)
        verify_prefix(event_path, events, event_id)
        if any(path_identity(safe_file(session, name)) != ident for name, ident in inventory.items()):
            raise ValueError("Acknowledged archive inventory changed")
        manifest = {
            "schema_version": 1, "kind": "open_acknowledged_prefix",
            "session_id": session.name, "source_detector_version": meta["version"],
            "simulation": meta["simulation"], "capture_started_utc": captured,
            "health_read_utc": health_read_utc, "verified_utc": now(),
            "last_health_utc": records[-1]["utc"],
            "health_prefix_bytes": len(health), "event_csv_prefix_bytes": len(events),
            "last_spectral_frame_utc": spectra[-1]["last_utc"],
            "health_records": len(records), "acknowledged_events": len(ids),
            "acknowledged_spectra": len(spectra), "payload_bytes": total,
            "files": hashes, "manual_reviews_included": False,
            "closed_session": False,
        }
        raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        check_space(root, reserve_bytes, len(raw))
        write_bytes(dest/MARKER, raw)
        # Unique random destination, never intentionally overwrite a prior bundle.
        if target.exists() or target.is_symlink():
            raise ValueError("Checkpoint destination already exists")
        os.rename(stage, target)
        return target
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def verify_checkpoint(bundle):
    """Check a published bundle against its recorded content and cut identity."""
    bundle = Path(os.path.abspath(bundle))
    check_parents(bundle)
    path_identity(bundle, directory=True)
    data = bundle / "data"
    path_identity(data, directory=True)
    if set(p.name for p in bundle.iterdir()) != {"data"}:
        raise ValueError("Unexpected checkpoint bundle entries")
    sessions = list(data.iterdir())
    if len(sessions) != 1 or not SESSION_ID.fullmatch(sessions[0].name):
        raise ValueError("Expected exactly one checkpoint session")
    session = sessions[0]
    path_identity(session, directory=True)
    manifest = json_object(read_limited(safe_file(session, MARKER), LOG_LIMIT)[0])
    if (type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1
            or manifest.get("kind") != "open_acknowledged_prefix"
            or manifest.get("closed_session") is not False
            or manifest.get("manual_reviews_included") is not False
            or manifest.get("session_id") != session.name):
        raise ValueError("Invalid checkpoint marker")
    if set(p.name for p in session.iterdir()) != {
            MARKER, "session.json", "health.jsonl", "events.csv", "events", "spectra"}:
        raise ValueError("Unexpected checkpoint session entries")
    meta_raw = read_limited(safe_file(session, "session.json"), META_LIMIT)[0]
    meta = json_object(meta_raw)
    check_meta(meta, session.name, True)
    health = read_limited(safe_file(session, "health.jsonl"), LOG_LIMIT)[0]
    events = read_limited(safe_file(session, "events.csv"), LOG_LIMIT)[0]
    if health != complete(health):
        raise ValueError("Incomplete checkpoint health prefix")
    records, ids, spectra = acknowledgements(health)
    if event_prefix(events, ids) != events:
        raise ValueError("Unexpected checkpoint CSV suffix")
    expected = {"session.json", "events.csv", "health.jsonl"}
    for folder, names in (("spectra", {r["file"] for r in spectra}),
                          ("events", {eid+".npz" for eid in ids})):
        path_identity(session/folder, directory=True)
        if {p.name for p in (session/folder).iterdir()} != names:
            raise ValueError("Checkpoint archive inventory mismatch")
        expected.update(f"{folder}/{name}" for name in names)
    files = manifest.get("files")
    if not isinstance(files, dict) or set(files) != expected:
        raise ValueError("Checkpoint manifest inventory mismatch")
    total = 0
    for name in expected:
        entry = files[name]
        if (not isinstance(entry, dict) or type(entry.get("size_bytes")) is not int
                or entry["size_bytes"] < 0
                or digest_file(safe_file(session, name), entry["size_bytes"]) != entry.get("sha256")):
            raise ValueError(f"Checkpoint checksum mismatch: {name}")
        total += entry["size_bytes"]
    for key, value in {
        "source_detector_version": meta["version"], "simulation": meta["simulation"],
        "health_prefix_bytes": len(health), "event_csv_prefix_bytes": len(events),
        "last_health_utc": records[-1]["utc"],
        "last_spectral_frame_utc": spectra[-1]["last_utc"],
        "health_records": len(records), "acknowledged_events": len(ids),
        "acknowledged_spectra": len(spectra), "payload_bytes": total,
    }.items():
        if type(manifest.get(key)) is not type(value) or manifest[key] != value:
            raise ValueError(f"Checkpoint manifest counter mismatch: {key}")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--session", required=True, type=Path)
    create.add_argument("--output-root", required=True, type=Path)
    create.add_argument("--allow-simulation", action="store_true")
    create.add_argument("--max-mib", type=int, default=1024)
    create.add_argument("--reserve-mib", type=int, default=2048)
    verify = sub.add_parser("verify")
    verify.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "create":
            target = build_checkpoint(args.session, args.output_root,
                                      allow_simulation=args.allow_simulation,
                                      max_bytes=args.max_mib*MIB, reserve_bytes=args.reserve_mib*MIB)
            print(f"Published open checkpoint: {target}")
        else:
            print(json.dumps(verify_checkpoint(args.bundle), indent=2))
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile, RuntimeError) as error:
        print(f"Checkpoint failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
