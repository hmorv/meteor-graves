#!/usr/bin/env python3
"""Build complete immutable report snapshots for a separate read-only server."""
import argparse
import contextlib
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

from daily_report import build_report, write_report
from observation import UTC, finite_number
from report_assets import atomic_bytes, contained_path, file_digest, safe_id
from report_index import report_entries, write_index
from status import status


SNAPSHOT_ID = re.compile(r"s-[0-9a-f]{32}\Z")
REVISION_ID = re.compile(r"r-[0-9a-f]{32}\Z")


@contextlib.contextmanager
def generation_lock(root):
    path = contained_path(root, ".update.lock")
    if path.exists() and path.stat().st_nlink > 1:
        raise ValueError("Refusing linked generation lock")
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise RuntimeError("Report generation is already locked") from error
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError("Report generation is already locked") from error
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)


def current_snapshot(root):
    pointer = contained_path(root, "current.json")
    if not pointer.exists():
        return None
    if pointer.stat().st_nlink > 1:
        raise ValueError("Refusing linked snapshot pointer")
    data = json.loads(pointer.read_text(encoding="utf-8"))
    name = data.get("snapshot") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(name, str) or not SNAPSHOT_ID.fullmatch(name):
        raise ValueError("Invalid snapshot pointer")
    snapshot = contained_path(root, "snapshots", name)
    if not snapshot.is_dir() or not (snapshot / "index.html").is_file():
        raise ValueError("Published snapshot is incomplete")
    return snapshot


def input_fingerprint(data):
    """Detect ordinary concurrent changes without reading bulk spectra."""
    digest = hashlib.sha256()
    def fail(error):
        raise error
    for base, directories, files in os.walk(data, followlinks=False, onerror=fail):
        directories.sort()
        files.sort()
        for name in directories + files:
            path = Path(base) / name
            if path.is_symlink():
                raise ValueError(f"Refusing linked observation input: {path}")
            info = path.stat()
            record = (str(path.relative_to(data)), info.st_mode, info.st_size,
                      info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
            digest.update(repr(record).encode("utf-8"))
            digest.update(b"\0")
    return digest.hexdigest()


def check_space(root, minimum_free_bytes):
    if shutil.disk_usage(root).free < minimum_free_bytes:
        raise OSError("Insufficient free space for report snapshot")


def tree_size(root):
    size = 0
    def fail(error):
        raise error
    for base, directories, files in os.walk(root, followlinks=False, onerror=fail):
        for name in directories + files:
            path = Path(base) / name
            if path.is_symlink() or (path.is_file() and path.stat().st_nlink > 1):
                raise ValueError(f"Refusing linked snapshot content: {path}")
            if path.is_file():
                size += path.stat().st_size
    return size


def check_total_space(output, total_budget_bytes, extra=0):
    if tree_size(output) + extra > total_budget_bytes:
        raise OSError("Total report storage budget exceeded")


def copy_previous(previous, stage, days, minimum_free_bytes, work_budget_bytes,
                  output, total_budget_bytes):
    if previous is None:
        return
    sources = [contained_path(previous, day) for day in days]
    sources = [path for path in sources if path.is_dir()]
    size = sum(tree_size(path) for path in sources)
    if size > work_budget_bytes:
        raise OSError("Previous report packages exceed the temporary work budget")
    check_space(stage, minimum_free_bytes + size)
    check_total_space(output, total_budget_bytes, size)
    for path in sources:
        shutil.copytree(path, stage / path.name)


def archive_older_reports(previous, archive, recent_days, minimum_free_bytes,
                          work_budget_bytes, output, total_budget_bytes):
    if previous is None:
        return 0
    size = 0
    for directory in sorted(previous.iterdir()):
        if directory.is_symlink():
            raise ValueError(f"Refusing linked snapshot content: {directory}")
        if not directory.is_dir() or directory.name in recent_days:
            continue
        try:
            if dt.date.fromisoformat(directory.name).isoformat() != directory.name:
                continue
        except ValueError:
            continue
        target = contained_path(archive, directory.name)
        if target.exists():
            continue
        package_size = tree_size(directory)
        size += package_size
        if size > work_budget_bytes:
            raise OSError("Archived report packages exceed the temporary work budget")
        check_space(archive, minimum_free_bytes + package_size)
        check_total_space(output, total_budget_bytes, package_size)
        temporary = Path(tempfile.mkdtemp(prefix=".staging-archive-", dir=archive))
        try:
            shutil.copytree(directory, temporary, dirs_exist_ok=True)
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    return size


def snapshot_history(root, current):
    if current is None:
        return []
    data = json.loads(contained_path(root, "current.json").read_text(encoding="utf-8"))
    history = data.get("previous_snapshots")
    if history is None:
        snapshots = contained_path(root, "snapshots")
        return [p.name for p in sorted(
            (p for p in snapshots.iterdir() if SNAPSHOT_ID.fullmatch(p.name)
             and p != current and p.is_dir() and not p.is_symlink()),
            key=lambda p: p.stat().st_mtime, reverse=True,
        )]
    if (not isinstance(history, list) or
            any(not isinstance(name, str) or not SNAPSHOT_ID.fullmatch(name) for name in history) or
            len(history) != len(set(history)) or current.name in history):
        raise ValueError("Invalid snapshot history")
    return history


def prune_snapshots(snapshots, current, history, previous_count, grace_seconds, max_snapshots, now):
    records = []
    for path in snapshots.iterdir():
        if not SNAPSHOT_ID.fullmatch(path.name):
            continue
        if path.is_symlink() or not path.is_dir():
            raise ValueError(f"Refusing unsafe snapshot: {path}")
        records.append((path.stat().st_mtime, path.name, path))
    records.sort(reverse=True)
    by_name = {record[1]: record[2] for record in records}
    previous = [by_name[name] for name in history if name in by_name]
    protected = set(previous[:previous_count])
    if current is not None:
        protected.add(current)
    for modified, _, path in records:
        if current is None or path in protected or now - modified < grace_seconds:
            continue
        tree_size(path)
        shutil.rmtree(path)
    remaining = sum(path.exists() for _, _, path in records)
    if remaining >= max_snapshots:
        raise OSError("Snapshot limit reached; grace period or retention prevents cleanup")


def prune_spectrograms(directory):
    root = directory / "spectrograms"
    if not root.exists():
        return
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    keep = set(manifest["images"])
    for session in root.iterdir():
        if session.is_symlink():
            raise ValueError(f"Refusing linked image directory: {session}")
        if not session.is_dir():
            continue
        if not safe_id(session.name):
            raise ValueError(f"Invalid cached session directory: {session.name}")
        for image in session.iterdir():
            if image.is_symlink() or not image.is_file() or image.stat().st_nlink > 1:
                raise ValueError(f"Refusing unsafe cached image: {image}")
            if image.suffix != ".png" or not safe_id(image.stem):
                raise ValueError(f"Invalid cached image: {image.name}")
            if f"{session.name}/{image.stem}" not in keep:
                image.unlink()


def utc_now():
    return dt.datetime.now(UTC)


def work_check(stage, floor_bytes, budget_bytes, archived_bytes, output, total_budget_bytes):
    if tree_size(stage) + archived_bytes > budget_bytes:
        raise OSError("Temporary generation work exceeded the configured budget")
    check_total_space(output, total_budget_bytes)
    check_space(stage, floor_bytes)


@contextlib.contextmanager
def temporary_environment(stage):
    work = stage / ".runtime"
    work.mkdir()
    old_temp = tempfile.tempdir
    old_mpl = os.environ.get("MPLCONFIGDIR")
    tempfile.tempdir = str(work)
    os.environ["MPLCONFIGDIR"] = str(work)
    try:
        yield
    finally:
        tempfile.tempdir = old_temp
        if old_mpl is None:
            os.environ.pop("MPLCONFIGDIR", None)
        else:
            os.environ["MPLCONFIGDIR"] = old_mpl
        shutil.rmtree(work)


def update_reports(data_dir, output_dir, *, with_spectrograms=False,
                   stale_seconds=120, minimum_free_bytes=1024**3,
                   detector_data_dir=None, detector_reserve_bytes=None,
                   safety_margin_bytes=3 * 1024**3, work_budget_bytes=1024**3,
                   total_budget_bytes=1024**3,
                   retain_previous=3, grace_seconds=3600, max_snapshots=128,
                   historical_date=None, now=None):
    data = Path(data_dir).resolve()
    output = Path(output_dir).resolve()
    if not data.is_dir():
        raise ValueError("Observation data directory does not exist")
    if output == data or data in output.parents or output in data.parents:
        raise ValueError("Report output must be outside the observation data directory")
    if detector_data_dir is None or detector_reserve_bytes is None:
        raise ValueError("Specify the detector data directory and its verified effective free-space reserve")
    detector = Path(detector_data_dir).resolve()
    if not detector.is_dir():
        raise ValueError("Detector data directory does not exist")
    if output == detector or detector in output.parents or output in detector.parents:
        raise ValueError("Report output must be outside the detector data directory")
    for label, amount, minimum in (
        ("Minimum free bytes", minimum_free_bytes, 0),
        ("Detector reserve", detector_reserve_bytes, 0),
        ("Safety margin", safety_margin_bytes, 1),
        ("Work budget", work_budget_bytes, 1),
        ("Total storage budget", total_budget_bytes, 1),
        ("Previous snapshot count", retain_previous, 0),
        ("Snapshot grace seconds", grace_seconds, 0),
        ("Snapshot limit", max_snapshots, 2),
    ):
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < minimum:
            raise ValueError(f"{label} must be an integer of at least {minimum}")
    if max_snapshots < retain_previous + 2:
        raise ValueError("Snapshot limit must allow the current, previous and next snapshots")
    if not finite_number(stale_seconds) or stale_seconds <= 0:
        raise ValueError("Stale threshold must be a positive finite number")
    current_time = now or utc_now()
    if current_time.tzinfo is None:
        raise ValueError("Current time must include a timezone")
    day = current_time.astimezone(UTC).date()
    if historical_date is not None:
        if not isinstance(historical_date, dt.date) or isinstance(historical_date, dt.datetime):
            raise ValueError("Historical date must be a date")
        if historical_date >= day - dt.timedelta(days=1):
            raise ValueError("Historical date must precede yesterday UTC")
    probe = output
    while not probe.exists():
        probe = probe.parent
    if not probe.is_dir():
        raise ValueError("Report output parent is not a directory")
    shared = probe.stat().st_dev == detector.stat().st_dev
    detector_floor = detector_reserve_bytes + safety_margin_bytes
    output_floor = max(minimum_free_bytes, detector_floor if shared else safety_margin_bytes)
    check_space(detector, detector_floor + (work_budget_bytes if shared else 0))
    check_space(probe, output_floor + work_budget_bytes)
    output.mkdir(parents=True, exist_ok=True)
    with generation_lock(output):
        check_space(detector, detector_floor + (work_budget_bytes if shared else 0))
        check_space(output, output_floor + work_budget_bytes)
        before = input_fingerprint(data)
        previous = current_snapshot(output)
        snapshots = contained_path(output, "snapshots")
        snapshots.mkdir(exist_ok=True)
        history = snapshot_history(output, previous)
        if historical_date is None:
            prune_snapshots(snapshots, previous, history, retain_previous, grace_seconds,
                            max_snapshots, current_time.timestamp())
        check_total_space(output, total_budget_bytes)
        archive = contained_path(output, "archive")
        archive.mkdir(exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=".staging-", dir=snapshots))
        try:
            if historical_date is not None:
                warnings = []
                with temporary_environment(stage):
                    report = build_report(data, historical_date, now=current_time)
                    warnings.extend(report["warnings"])
                    write_report(report, data, stage, with_spectrograms, warnings)
                    work_check(stage, output_floor, work_budget_bytes, 0,
                               output, total_budget_bytes)
                    original = contained_path(archive, historical_date.isoformat(), "summary.json")
                    if original.exists() and (not original.is_file() or original.stat().st_nlink > 1):
                        raise ValueError("Refusing unsafe archived summary")
                    revision = {
                        "schema_version": 1,
                        "date_utc": historical_date.isoformat(),
                        "created_utc": current_time.astimezone(UTC).isoformat(),
                        "source_directory": str(data),
                        "source_metadata_fingerprint_sha256": before,
                        "source_fingerprint_method": "file and directory metadata, not content hashes",
                        "archived_summary_sha256": file_digest(original) if original.exists() else None,
                        "current_snapshot": previous.name if previous is not None else None,
                        "note": "Separate historical revision; existing published reports are unchanged.",
                    }
                    atomic_bytes(stage / "revision.json", (json.dumps(
                        revision, indent=2, allow_nan=False,
                    ) + "\n").encode("utf-8"))
                    work_check(stage, output_floor, work_budget_bytes, 0,
                               output, total_budget_bytes)
                if input_fingerprint(data) != before:
                    raise RuntimeError("Observation inputs changed during report generation; revision not published")
                check_space(detector, detector_floor)
                work_check(stage, output_floor, work_budget_bytes, 0, output, total_budget_bytes)
                revisions = contained_path(output, "revisions")
                revisions.mkdir(exist_ok=True)
                target = contained_path(revisions, "r-" + uuid.uuid4().hex)
                if target.exists():
                    raise FileExistsError("Historical revision already exists")
                os.rename(stage, target)
                return target, warnings
            days = ((day - dt.timedelta(days=1)).isoformat(), day.isoformat())
            archived = archive_older_reports(previous, archive, days, output_floor,
                                             work_budget_bytes, output, total_budget_bytes)
            copy_previous(previous, stage, days, output_floor, work_budget_bytes - archived,
                          output, total_budget_bytes)
            work_check(stage, output_floor, work_budget_bytes, archived, output, total_budget_bytes)
            warnings = []
            with temporary_environment(stage):
                for report_day in (day - dt.timedelta(days=1), day):
                    directory = contained_path(stage, report_day.isoformat())
                    image_root = directory / "spectrograms"
                    if not with_spectrograms and image_root.exists():
                        if image_root.is_symlink():
                            raise ValueError("Refusing linked image directory")
                        shutil.rmtree(image_root)
                    report = build_report(data, report_day, now=current_time)
                    warnings.extend(report["warnings"])
                    write_report(report, data, stage, with_spectrograms, warnings)
                    if with_spectrograms:
                        prune_spectrograms(directory)
                    work_check(stage, output_floor, work_budget_bytes, archived, output, total_budget_bytes)
                archive_entries, archive_warnings = report_entries(archive)
                warnings.extend(archive_warnings)
                warnings.extend(write_index(stage, archive_entries))
                completed = current_time if now is not None else utc_now()
                if completed.astimezone(UTC).date() != day:
                    raise RuntimeError("UTC day changed during report generation; snapshot not published")
                copied_status = status(data, stale_seconds, now=completed.timestamp())
                snapshot_status = {
                    "schema_version": 2,
                    "report_generation": {
                        "status": "complete",
                        "started_utc": current_time.astimezone(UTC).isoformat(),
                        "completed_utc": completed.astimezone(UTC).isoformat(),
                        "stale_after_s": 1800,
                    },
                    "copied_session": copied_status,
                    "live_acquisition": {
                        "status": "not checked", "timestamp_utc": None, "freshness": "unknown",
                    },
                }
                atomic_bytes(stage / "status.json", (json.dumps(
                    snapshot_status, indent=2, allow_nan=False,
                ) + "\n").encode("utf-8"))
                work_check(stage, output_floor, work_budget_bytes, archived, output, total_budget_bytes)
            if input_fingerprint(data) != before:
                raise RuntimeError("Observation inputs changed during report generation; snapshot not published")
            if now is None and utc_now().astimezone(UTC).date() != day:
                raise RuntimeError("UTC day changed during report generation; snapshot not published")
            check_space(detector, detector_floor)
            work_check(stage, output_floor, work_budget_bytes, archived, output, total_budget_bytes)
            name = "s-" + uuid.uuid4().hex
            final = contained_path(snapshots, name)
            os.replace(stage, final)
            pointer = (json.dumps({
                "version": 1, "snapshot": name,
                "generated_utc": current_time.astimezone(UTC).isoformat(),
                "previous_snapshots": ([previous.name] if previous is not None else []) +
                [item for item in history if (snapshots / item).is_dir()],
            }, indent=2) + "\n").encode("utf-8")
            check_total_space(output, total_budget_bytes, len(pointer))
            atomic_bytes(output / "current.json", pointer)
            try:
                archive_index = (
                    '<!doctype html><meta charset="utf-8"><title>Report index</title>'
                    f'<a href="../snapshots/{name}/index.html">Latest report index</a>'
                ).encode("utf-8")
                check_total_space(output, total_budget_bytes, len(archive_index))
                atomic_bytes(archive / "index.html", archive_index)
            except (OSError, ValueError) as error:
                warnings.append(f"Offline archive index not updated: {error}")
            return final, warnings
        finally:
            if stage.exists():
                shutil.rmtree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports") / "daily")
    parser.add_argument("--with-spectrograms", action="store_true")
    parser.add_argument("--stale-seconds", type=float, default=120)
    parser.add_argument("--min-free-mib", type=int, default=1024)
    parser.add_argument("--detector-data-dir", type=Path, required=True,
                        help="Actual detector data directory, used only to check its filesystem.")
    parser.add_argument("--detector-reserve-gib", type=float, required=True,
                        help="Verified effective detector min_free_gib.")
    parser.add_argument("--safety-margin-mib", type=int, default=3072)
    parser.add_argument("--work-budget-mib", type=int, default=1024)
    parser.add_argument("--total-budget-mib", type=int, default=1024)
    parser.add_argument("--retain-previous", type=int, default=3)
    parser.add_argument("--grace-hours", type=int, default=1)
    parser.add_argument("--max-snapshots", type=int, default=128)
    parser.add_argument("--regenerate-date", metavar="YYYY-MM-DD",
                        help="Create a separate immutable historical revision before yesterday UTC.")
    args = parser.parse_args()
    try:
        if not finite_number(args.detector_reserve_gib) or args.detector_reserve_gib < 0:
            raise ValueError("Detector reserve GiB must be non-negative and finite")
        historical_date = None
        if args.regenerate_date is not None:
            historical_date = dt.date.fromisoformat(args.regenerate_date)
            if historical_date.isoformat() != args.regenerate_date:
                raise ValueError("Historical date must use YYYY-MM-DD format")
        destination, warnings = update_reports(
            args.data_dir, args.output_dir, with_spectrograms=args.with_spectrograms,
            stale_seconds=args.stale_seconds, minimum_free_bytes=args.min_free_mib * 1024**2,
            detector_data_dir=args.detector_data_dir,
            detector_reserve_bytes=math.ceil(args.detector_reserve_gib * 1024**3),
            safety_margin_bytes=args.safety_margin_mib * 1024**2,
            work_budget_bytes=args.work_budget_mib * 1024**2,
            total_budget_bytes=args.total_budget_mib * 1024**2,
            retain_previous=args.retain_previous, grace_seconds=args.grace_hours * 3600,
            max_snapshots=args.max_snapshots, historical_date=historical_date,
        )
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f"ERROR: {error}\n")
    print(f"Published {'historical revision' if historical_date else 'snapshot'}: {destination}")
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)


if __name__ == "__main__":
    main()
