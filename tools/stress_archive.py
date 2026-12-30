#!/usr/bin/env python3
"""Deterministic, hardware-free NPZ stall replay with a virtual arrival clock."""
import argparse
import ctypes as C
import csv
import hashlib
import json
import platform
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np

import archive_writer
import async_archive
import detector
from archive_writer import WriterFull

FS = 192000
BLOCK = 2048
EPOCH = 1700000000.0
PRELUDE_BLOCKS = 938  # 10.0053 s, longer than the default 8 s warmup.
RECOVERY_BLOCKS = 188
DEFAULT_SECONDS = (1, 5, 10, 30, 60)


def arrival_count(seconds):
    return seconds * FS // BLOCK


class Replay:
    """Actual Python callback/queue and Recorder, with no native receiver."""
    def __init__(self, path, mode, profile, jobs, mib):
        cfg = detector.DEFAULTS.copy()
        cfg["min_free_gib"] = 0  # isolated synthetic experiment only
        self.rec = detector.Recorder(cfg, FS, path, True, {
            "type": "virtual_stall_replay", "queue_capacity_blocks": 512,
            "profile": profile}, async_writes=(mode == "async"),
            writer_max_jobs=jobs, writer_max_bytes=mib * 2**20)
        self.rx = object.__new__(detector.Airspy)
        self.rx.q = detector.BoundedSampleQueue(512)
        self.rx.error = None
        self.rx.dev = None
        self.rx.started = False
        self.rng = np.random.default_rng(42)
        self.native = (C.c_float * (BLOCK * 2))()
        self.samples = np.ctypeslib.as_array(self.native).view(np.complex64)
        self.transfer = detector.Transfer(None, None, self.native, BLOCK, 0)
        self.profile = profile
        self.attempted = self.accepted = self.delivered = 0

    def arrive(self):
        i = self.attempted
        n = i * BLOCK + np.arange(BLOCK, dtype=np.int64)
        t = n / FS
        # The same sequence is generated in every arm. One quiet-profile echo,
        # or one every four seconds in the busy profile, after the prelude.
        signal = (self.rng.normal(size=BLOCK) +
                  1j * self.rng.normal(size=BLOCK)) * .002
        phase = t - (PRELUDE_BLOCKS * BLOCK / FS + 1.)
        echo = ((phase >= 0) & (phase < .25) if self.profile == "quiet"
                else (phase >= 0) & (np.remainder(phase, 4.) < .25))
        signal[echo] += .008 * np.exp(2j * np.pi * 10300 * t[echo])
        self.samples[:] = signal
        self.attempted += 1
        if self.rx.callback(C.pointer(self.transfer)):
            if not isinstance(self.rx.error, detector.AcquisitionError):
                raise RuntimeError("Unexpected callback failure")
            return False
        self.accepted += 1
        return True

    def consume(self, idle=False):
        samples, _, dropped, _ = self.rx.q.get(timeout=0)
        self.delivered += 1
        # Callback wall/monotonic times are intentionally not used as the
        # science clock. All accepted blocks are delivered in FIFO order.
        self.rec.feed(samples, EPOCH + self.delivered * BLOCK / FS, dropped)
        self.rec.observe_queue(self.rx.q.snapshot())
        if idle and self.rec.async_archive is not None:
            self.rec.async_archive.idle()

    def step(self, idle=False):
        if not self.arrive():
            raise self.rx.error
        self.consume(idle)

    def close(self, error):
        if error is not None:
            self.rec.health("error", message=str(error),
                            reason=getattr(error, "reason", "processing_error"))
        errors = detector.cleanup_resources(self.rx, self.rec,
            "error" if error is not None else "completed", error)
        return [{"component": component, "type": type(exc).__name__,
                 "message": str(exc)} for component, exc in errors]


def replay(path, mode, profile, seconds, jobs=8, mib=32):
    """Baseline has no barrier. Stalled modes gate the first spectral NPZ.

    Prelude is deliberately flushed early to synchronize identical inputs.
    Each virtual arrival during the barrier is either queued without
    consumption (sync), or immediately offered to the real consumer (async).
    """
    r = Replay(path, mode, profile, jobs, mib)
    rec = r.rec
    entered, release = threading.Event(), threading.Event()
    stalled_target = "spectra/S000001.npz"
    original_sync = detector.atomic_npz
    original_async = async_archive.publish_npz

    def gate(target):
        if target == stalled_target:
            if entered.is_set():
                raise RuntimeError("Unexpected retry of stalled target")
            entered.set()
            if not release.wait(120):
                raise RuntimeError("Harness barrier timeout")

    def sync_publish(p, **arrays):
        gate(p.relative_to(rec.path).as_posix())
        return original_sync(p, **arrays)

    def async_publish(root, job, minimum):
        gate(job.target)
        return original_async(root, job, minimum)

    count = arrival_count(seconds)
    error = None
    peak_during = None
    writer_during = None
    stall_arrivals = 0
    stall_consumed = 0
    try:
        for _ in range(PRELUDE_BLOCKS):
            r.step(idle=True)
        if rec.ev_id or rec.chunk_id:
            raise RuntimeError("Prelude unexpectedly published archives")
        if mode == "baseline":
            rec.flush()
            for _ in range(count + RECOVERY_BLOCKS):
                r.step()
        else:
            with patch.object(detector, "atomic_npz", new=sync_publish), \
                 patch.object(async_archive, "publish_npz", new=async_publish), \
                 ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(rec.flush)
                try:
                    if not entered.wait(15):
                        future.result(timeout=15)
                        raise RuntimeError("Expected first NPZ to enter barrier")
                    if mode == "async":
                        future.result(timeout=15)
                    for _ in range(count):
                        stall_arrivals += 1
                        if not r.arrive():
                            error = r.rx.error
                            break
                        if mode == "async":
                            try:
                                r.consume()
                                stall_consumed += 1
                            except WriterFull as exc:
                                error = exc
                                break
                    peak_during = r.rx.q.snapshot()
                    if rec.async_archive is not None:
                        writer_during = rec.async_archive.snapshot()
                finally:
                    release.set()
                    future.result(timeout=30)
                if mode == "async" and error is None:
                    rec.async_archive.idle()
                # Mirror the production receiver iterator: drain the accepted
                # IQ prefix after a callback overflow before reporting error.
                if mode == "sync":
                    while r.rx.q.snapshot()["depth"]:
                        r.consume()
                if error is None:
                    for _ in range(RECOVERY_BLOCKS):
                        r.step(idle=True)
    finally:
        release.set()
        # Even an unexpected harness exception must close streams and worker.
        active = sys.exc_info()[1]
        cleanup = r.close(active if active is not None else error)
    with (rec.path / "health.jsonl").open(encoding="utf-8") as f:
        stop = json.loads(list(f)[-1])
    if stop["type"] != "stop":
        raise RuntimeError("Missing terminal stop")
    if cleanup and (not isinstance(error, WriterFull) or
                    any(x["component"] != "recorder" or
                        x["type"] != "CleanupError" for x in cleanup)):
        raise RuntimeError(f"Unexpected cleanup failure: {cleanup}")
    if stop["reason"] != ("completed" if error is None else "error"):
        raise RuntimeError("Incorrect terminal reason")
    result = dict(mode=mode, profile=profile, stall_seconds=seconds,
                scheduled_blocks=count, stall_arrivals=stall_arrivals,
                stall_consumed_blocks=stall_consumed, attempted_blocks=r.attempted,
                accepted_blocks=r.accepted, delivered_blocks=r.delivered,
                stop_cause=(None if error is None else
                            "writer_capacity" if isinstance(error, WriterFull)
                            else error.reason),
                queue_at_barrier_release=peak_during,
                writer_at_barrier_release=writer_during,
                cleanup_errors=cleanup, stop=stop, session=str(rec.path))
    validate_result(result)
    return result


def validate_result(result):
    stop = result["stop"]
    cause = result["stop_cause"]
    if result["accepted_blocks"] != result["delivered_blocks"]:
        raise RuntimeError("Accepted IQ prefix was not delivered")
    rejected_blocks = 1 if cause == "queue_overflow" else 0
    if (result["attempted_blocks"] - result["accepted_blocks"] != rejected_blocks
            or stop["internal_discarded_samples"] != rejected_blocks * BLOCK
            or stop["pending_samples_discarded_at_shutdown"] != 0
            or stop["controller_reported_lost_samples"] != 0
            or stop["unknown_loss_events"] != 0):
        raise RuntimeError("IQ accounting mismatch")
    path = Path(result["session"])
    with (path / "events.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    with (path / "health.jsonl").open(encoding="utf-8") as file:
        health = [json.loads(line) for line in file]
    indexed = {"events/" + row["id"] + ".npz" for row in rows}
    indexed |= {"spectra/" + row["file"] for row in health if row["type"] == "archive"}
    actual = {p.relative_to(path).as_posix() for p in path.rglob("*.npz")}
    if indexed != actual or len(rows) != stop["events"]:
        raise RuntimeError("Published/indexed inventory mismatch")
    if result["mode"] == "async":
        a = stop["async_archive"]
        w = a["writer"]
        if (w["state"] != "closed" or w["accepted"] != w["completed"]
                or w["completed"] != a["indexed"] or a["indexed"] != len(actual)
                or w["failed"] or w["cancelled"] or w["pending_bytes"]
                or w["queued"] or w["in_flight"] or a["pending_metadata"]
                or a["unindexed_completed"] or a["metadata_failure"]
                or w["peak_jobs"] > w["max_jobs"] or w["peak_bytes"] > w["max_bytes"]):
            raise RuntimeError("Writer conservation or bounds violated")
        if (a["rejected"] is not None) != (cause == "writer_capacity"):
            raise RuntimeError("Incorrect archive rejection accounting")
        if cause is None and (a["buffered_spectral_frames"] or a["buffered_event_frames"]
                              or a["pending_hit_frames"]):
            raise RuntimeError("Buffered work after successful close")


def compare(baseline, candidate):
    """Compare final artifacts, not host timestamps or serialized ZIP bytes."""
    if candidate["stop_cause"] is not None:
        return None
    a, b = Path(baseline["session"]), Path(candidate["session"])
    if (a / "events.csv").read_bytes() != (b / "events.csv").read_bytes():
        raise RuntimeError("Event CSV differs from no-stall reference")
    paths = sorted(p.relative_to(a) for p in a.rglob("*.npz"))
    if paths != sorted(p.relative_to(b) for p in b.rglob("*.npz")):
        raise RuntimeError("NPZ inventory differs from no-stall reference")
    for p in paths:
        with np.load(a / p, allow_pickle=False) as left, np.load(b / p, allow_pickle=False) as right:
            if left.files != right.files:
                raise RuntimeError(f"NPZ keys differ: {p}")
            for key in left.files:
                if left[key].dtype != right[key].dtype or not np.array_equal(left[key], right[key]):
                    raise RuntimeError(f"NPZ array differs: {p}:{key}")
    keys = ("file", "first_utc", "last_utc", "frames", "valid_frames",
            "broadband_frames", "valid_seconds", "gaps", "lost_samples", "events")
    def science_health(path):
        with (path / "health.jsonl").open(encoding="utf-8") as f:
            return [{k: row[k] for k in keys} for row in map(json.loads, f)
                    if row["type"] == "archive"]
    if science_health(a) != science_health(b):
        raise RuntimeError("Scientific archive health differs from reference")
    return True


def run(output, seconds, profiles, jobs, mib):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    results, baselines = [], []
    for profile in profiles:
        for duration in seconds:
            baseline = replay(output, "baseline", profile, duration, jobs, mib)
            baselines.append(baseline)
            for mode in ("sync", "async"):
                result = replay(output, mode, profile, duration, jobs, mib)
                result["matches_no_stall"] = compare(baseline, result)
                result["baseline_session"] = baseline["session"]
                results.append(result)
                print(f"{profile} {duration}s {mode}: "
                      f"{result['stop_cause'] or 'completed'}, "
                      f"matches={result['matches_no_stall']}", flush=True)
    fields = ("profile", "stall_seconds", "mode", "scheduled_blocks",
              "stall_arrivals", "stall_consumed_blocks", "stop_cause",
              "iq_peak_blocks", "writer_peak_jobs", "writer_peak_bytes",
              "internal_discarded_samples", "indexed", "matches_no_stall")
    with (output / "summary.csv").open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for result in results:
            stop = result["stop"]
            a = stop.get("async_archive", {})
            w.writerow({**{k: result[k] for k in fields if k in result},
                        "iq_peak_blocks": stop["queue"]["peak_depth"],
                        "writer_peak_jobs": a.get("writer", {}).get("peak_jobs"),
                        "writer_peak_bytes": a.get("writer", {}).get("peak_bytes"),
                        "internal_discarded_samples": stop["internal_discarded_samples"],
                        "indexed": a.get("indexed")})
    with (output / "results.json").open("x", encoding="utf-8") as f:
        json.dump(dict(schema_version=1, clock="virtual_block_arrivals",
                       python=sys.version, platform=platform.platform(),
                       sample_rate=FS, block_samples=BLOCK, iq_capacity=512,
                       writer_max_jobs=jobs, writer_max_mib=mib,
                       source_sha256=source_hashes(),
                       baselines=baselines, results=results), f, indent=2)
    return results


def source_hashes():
    """Preserve manifest keys while hashing the actual implementations."""
    paths = (Path(__file__), Path(detector.__file__), Path(async_archive.__file__),
             Path(archive_writer.__file__))
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", required=True, help="New isolated output directory")
    p.add_argument("--seconds", nargs="+", type=int, default=DEFAULT_SECONDS)
    p.add_argument("--profiles", nargs="+", choices=("quiet", "busy"), default=("quiet", "busy"))
    p.add_argument("--writer-max-jobs", type=int, default=8)
    p.add_argument("--writer-max-mib", type=int, default=32)
    a = p.parse_args()
    if (any(not 1 <= s <= 60 for s in a.seconds) or len(set(a.seconds)) != len(a.seconds)
            or len(set(a.profiles)) != len(a.profiles)
            or not 1 <= a.writer_max_jobs <= 64 or not 1 <= a.writer_max_mib <= 128):
        p.error("Unique seconds 1–60, unique profiles, positive bounded writer budgets required")
    run(a.output_dir, a.seconds, a.profiles, a.writer_max_jobs, a.writer_max_mib)


if __name__ == "__main__":
    main()
