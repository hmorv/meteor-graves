#!/usr/bin/env python3
"""Wall-clock paced synthetic IQ stress; never opens a native receiver."""
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import queue
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import async_archive
import detector
import stress_archive as virtual
from archive_writer import WriterFull

PERIOD_NS = round(virtual.BLOCK / virtual.FS * 1e9)


def wait_until(deadline_ns, cancelled, *, clock=time.perf_counter_ns, sleeper=time.sleep):
    """Sleep to an absolute deadline, without a coarse Event.wait or busy spin.

    Cancellation is checked between sleeps (each at most 50 ms, normally
    one IQ period). Oversleep is measured, not hidden by changing deadlines.
    """
    while not cancelled.is_set():
        remain_ns = deadline_ns - clock()
        if remain_ns <= 0:
            return not cancelled.is_set()
        sleeper(min(remain_ns / 1e9, .05))
    return False


def clock_diagnostics():
    info = time.get_clock_info("perf_counter")
    previous = time.perf_counter_ns()
    min_positive = None
    repeats = 0
    for _ in range(4096):
        current = time.perf_counter_ns()
        delta = current - previous
        if delta < 0:
            raise RuntimeError("Performance clock moved backwards")
        if delta == 0:
            repeats += 1
        elif min_positive is None or delta < min_positive:
            min_positive = delta
        previous = current
    return dict(implementation=info.implementation, monotonic=info.monotonic,
                adjustable=info.adjustable, nominal_resolution_s=info.resolution,
                observed_min_positive_step_ns=min_positive,
                repeated_reads=repeats, probe_intervals=4096,
                deadline_wait="time.sleep_bounded_50ms")


def schedule_stats(lateness_ns):
    """Deadline-to-callback-return lateness (includes IQ generation)."""
    ordered = sorted(lateness_ns)
    def percentile(p):
        return ordered[max(0, math.ceil(p * len(ordered)) - 1)] / 1e6 if ordered else None
    return dict(count=len(ordered), p50_ms=percentile(.5), p95_ms=percentile(.95),
                p99_ms=percentile(.99), max_ms=percentile(1),
                over_one_period=sum(x > PERIOD_NS for x in ordered),
                over_two_periods=sum(x > 2 * PERIOD_NS for x in ordered),
                pacing_ok=bool(ordered and ordered[-1] <= 2 * PERIOD_NS
                               and percentile(.99) <= PERIOD_NS / 1e6))


class Producer:
    def __init__(self, replay, count):
        self.replay = replay
        self.count = count
        self.cancel = threading.Event()
        self.done = threading.Event()
        self.error = None
        self.lateness = []
        self.timestamps = []
        self.origin_ns = None
        self.thread = threading.Thread(target=self.run, name="synthetic-iq-producer")

    def run(self):
        try:
            self.origin_ns = time.perf_counter_ns() + 50_000_000
            for i in range(self.count):
                deadline = self.origin_ns + round((i + 1) * virtual.BLOCK * 1e9 / virtual.FS)
                # Absolute deadlines avoid sleep drift; catch-up is measured,
                # never silently presented as accurate real-time production.
                if not wait_until(deadline, self.cancel):
                    break
                accepted = self.replay.arrive()
                now = time.perf_counter_ns()
                self.lateness.append(max(0, now - deadline))
                self.timestamps.append(now)
                if not accepted:
                    break
        except BaseException as exc:
            self.error = exc
        finally:
            self.done.set()

    def join(self):
        self.cancel.set()
        self.thread.join()


def process_peak_rss_bytes():
    """OS process lifetime high-water mark, not per-case RSS or writer bytes."""
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss if sys.platform == "darwin" else rss * 1024
    if os.name == "nt":
        try:
            import ctypes as c
            from ctypes import wintypes as w
            class Counters(c.Structure):
                _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD)] + [
                    (name, c.c_size_t) for name in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            psapi = c.WinDLL("psapi", use_last_error=True)
            kernel = c.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentProcess.restype = w.HANDLE
            fn = psapi.GetProcessMemoryInfo
            fn.argtypes = [w.HANDLE, c.POINTER(Counters), w.DWORD]
            fn.restype = w.BOOL
            counters = Counters()
            counters.cb = c.sizeof(counters)
            if fn(kernel.GetCurrentProcess(), c.byref(counters), counters.cb):
                return counters.PeakWorkingSetSize
        except (OSError, AttributeError):
            pass
    return None


def verify(result):
    s = result["stop"]
    rejected = result["attempted_blocks"] - result["accepted_blocks"]
    pending = result["accepted_blocks"] - result["delivered_blocks"]
    if (rejected not in (0, 1) or pending < 0
            or bool(rejected) != (result["callback_error"] == "queue_overflow")
            or s["internal_discarded_samples"] != rejected * virtual.BLOCK
            or s["pending_samples_discarded_at_shutdown"] != pending * virtual.BLOCK
            or s["controller_reported_lost_samples"] or s["unknown_loss_events"]):
        raise RuntimeError("IQ accounting mismatch")
    if s["reason"] != ("completed" if result["stop_cause"] is None else "error"):
        raise RuntimeError("Incorrect stop reason")
    if result["stop_cause"] is None and (rejected or pending or
            result["delivered_blocks"] != result["scheduled_blocks"]):
        raise RuntimeError("Clean run did not deliver the scheduled blocks")
    if result["mode"] == "async":
        a = s["async_archive"]
        w = a["writer"]
        if (w["state"] != "closed" or w["accepted"] != w["completed"]
                or w["completed"] != a["indexed"] or w["failed"] or w["cancelled"]
                or w["queued"] or w["in_flight"] or w["pending_bytes"]
                or a["pending_metadata"] or a["unindexed_completed"] or a["metadata_failure"]
                or w["peak_jobs"] > w["max_jobs"] or w["peak_bytes"] > w["max_bytes"]
                or (a["rejected"] is not None) != (result["stop_cause"] == "writer_capacity")):
            raise RuntimeError("Writer conservation or bounds violated")
    path = Path(result["session"])
    with (path / "events.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with (path / "health.jsonl").open(encoding="utf-8") as f:
        health = list(map(json.loads, f))
    files = {"events/" + row["id"] + ".npz" for row in rows}
    files |= {"spectra/" + x["file"] for x in health if x["type"] == "archive"}
    if files != {p.relative_to(path).as_posix() for p in path.rglob("*.npz")}:
        raise RuntimeError("Published/indexed inventory mismatch")
    if len(rows) != s["events"] or (result["mode"] == "async" and len(files) != a["indexed"]):
        raise RuntimeError("Indexed count mismatch")
    if (result["mode"] == "async" and result["stop_cause"] is None
            and (a["buffered_spectral_frames"] or a["buffered_event_frames"])):
        raise RuntimeError("Buffered archive work after successful close")


def gate_coverage(gate_times, origin_ns, timestamps, terminal_ns, seconds):
    if len(gate_times) != 2 or not timestamps:
        return False
    start, end = gate_times
    ideal = origin_ns + round(virtual.PRELUDE_BLOCKS * virtual.BLOCK * 1e9 / virtual.FS)
    if abs(start - ideal) > 2 * PERIOD_NS or end - start < seconds * 1e9:
        return False
    if terminal_ns is not None:
        return start <= terminal_ns
    count = sum(start <= t < end for t in timestamps)
    return timestamps[-1] >= end and count >= virtual.arrival_count(seconds) - 3


def case(output, mode, profile, seconds, jobs, mib, *, inject=True):
    # Recorder and the producer have distinct thread ownership. The main
    # thread alone calls feed/flush/close. No idle() calls in the live loop.
    r = virtual.Replay(output, mode, profile, jobs, mib)
    rec = r.rec
    # Preserve the synthetic flag and identify the paced harness in metadata.
    rec.meta["source"]["type"] = "realtime_stall_replay"
    rec.meta["source"]["requested_stall_s"] = seconds if inject else 0
    try:
        detector.atomic_json(rec.path / "session.json", rec.meta)
    except BaseException as exc:
        r.close(exc)
        raise
    total = virtual.PRELUDE_BLOCKS + virtual.arrival_count(seconds) + virtual.RECOVERY_BLOCKS
    producer = Producer(r, total)
    real_sync, real_async = detector.atomic_npz, async_archive.publish_npz
    gate_times = []
    armed = threading.Event()
    feed_ns = []
    error = None
    terminal_ns = None
    cleanup = []
    cpu_start = time.process_time()
    start = time.perf_counter_ns()

    def gate(target):
        if inject and armed.is_set() and target == "spectra/S000001.npz":
            if gate_times:
                raise RuntimeError("Unexpected retry of stalled target")
            gate_times.append(time.perf_counter_ns())
            # Real elapsed wait, independent of the producer and its clock.
            time.sleep(seconds)
            gate_times.append(time.perf_counter_ns())

    def sync_publish(p, **arrays):
        gate(p.relative_to(rec.path).as_posix())
        return real_sync(p, **arrays)

    def async_publish(root, job, minimum):
        gate(job.target)
        return real_async(root, job, minimum)

    with patch.object(detector, "atomic_npz", new=sync_publish), \
         patch.object(async_archive, "publish_npz", new=async_publish):
        producer.thread.start()
        try:
            while True:
                try:
                    samples, _, dropped, _ = r.rx.q.get(timeout=.05)
                except queue.Empty:
                    if producer.done.is_set() and r.rx.q.snapshot()["depth"] == 0:
                        break
                    continue
                r.delivered += 1
                began = time.perf_counter_ns()
                try:
                    rec.feed(samples, virtual.EPOCH + r.delivered * virtual.BLOCK / virtual.FS,
                             dropped)
                    rec.observe_queue(r.rx.q.snapshot())
                    if r.delivered == virtual.PRELUDE_BLOCKS:
                        if rec.ev_id or rec.chunk_id:
                            raise RuntimeError("Prelude unexpectedly published archives")
                        armed.set()
                        rec.flush()
                finally:
                    feed_ns.append(time.perf_counter_ns() - began)
            if producer.error:
                raise producer.error
            if r.rx.error:
                error = r.rx.error
                terminal_ns = producer.timestamps[-1]
        except WriterFull as exc:
            error = exc
            terminal_ns = time.perf_counter_ns()
        finally:
            producer.join()
            active = sys.exc_info()[1]
            cleanup = r.close(active if active is not None else error)
    elapsed = (time.perf_counter_ns() - start) / 1e9
    cpu = time.process_time() - cpu_start
    if producer.error:
        raise producer.error
    cause = ("writer_capacity" if isinstance(error, WriterFull) else
             error.reason if error is not None else None)
    if cause not in (None, "queue_overflow", "writer_capacity"):
        raise RuntimeError(f"Unexpected stop cause: {cause}")
    for item in cleanup:
        if not ((cause == "writer_capacity" and item["component"] == "recorder"
                 and item["type"] == "CleanupError") or
                (r.rx.error is not None and item["component"] == "acquisition"
                 and item["type"] == "AcquisitionError")):
            raise RuntimeError(f"Unexpected cleanup failure: {item}")
    if inject and len(gate_times) != 2:
        # Could happen on a host failing before the injection point.
        injection_status = "not_reached"
    else:
        injection_status = "completed" if inject else "control"
    with (rec.path / "health.jsonl").open(encoding="utf-8") as f:
        stop = json.loads(list(f)[-1])
    if stop["type"] != "stop":
        raise RuntimeError("Missing stop record")
    stats = schedule_stats(producer.lateness)
    # A late gate can leave fewer than intended callbacks while blocked.
    # Record actual callback completion count and full deadline coverage.
    during = (sum(gate_times[0] <= t < gate_times[1] for t in producer.timestamps)
              if len(gate_times) == 2 else 0)
    result = dict(mode=mode, profile=profile, stall_seconds=seconds if inject else 0,
                  equivalent_horizon_seconds=seconds, scheduled_blocks=total,
                  attempted_blocks=r.attempted, accepted_blocks=r.accepted,
                  delivered_blocks=r.delivered, stop_cause=cause,
                  callback_error=getattr(r.rx.error, "reason", None),
                  injection_status=injection_status,
                  gate_coverage_ok=(gate_coverage(gate_times, producer.origin_ns,
                      producer.timestamps, terminal_ns, seconds) if inject else None),
                  actual_gate_s=(gate_times[1]-gate_times[0])/1e9 if len(gate_times)==2 else None,
                  callbacks_returned_during_gate=during,
                  gate_start_relative_s=(gate_times[0]-producer.origin_ns)/1e9 if gate_times else None,
                  pacing=stats, feed_p99_ms=schedule_stats(feed_ns)["p99_ms"],
                  feed_max_ms=schedule_stats(feed_ns)["max_ms"],
                  wall_elapsed_s=elapsed, process_cpu_s=cpu,
                  mean_cpu_percent=100*cpu/elapsed,
                  process_lifetime_peak_rss_bytes=process_peak_rss_bytes(),
                  cleanup_errors=cleanup, stop=stop, session=str(rec.path))
    verify(result)
    return result


def run(output, seconds, profiles, jobs, mib):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    source_names = ("stress_archive_realtime.py", "stress_archive.py", "detector.py",
                    "async_archive.py", "archive_writer.py")
    def source_hashes():
        return {n:hashlib.sha256(Path(__file__).with_name(n).read_bytes()).hexdigest()
                for n in source_names}
    source_sha256 = source_hashes()
    clock_info = clock_diagnostics()
    results, references = [], []
    for profile in profiles:
        for duration in seconds:
            reference = virtual.replay(output, "baseline", profile, duration, jobs, mib)
            references.append(reference)
            for mode in ("sync", "async"):
                control = case(output, mode, profile, duration, jobs, mib, inject=False)
                control["matches_no_stall"] = virtual.compare(reference, control)
                results.append(control)
                trial = case(output, mode, profile, duration, jobs, mib)
                trial["matches_no_stall"] = virtual.compare(reference, trial)
                trial["control_session"] = control["session"]
                trial["control_ok"] = (control["pacing"]["pacing_ok"] and
                                       control["matches_no_stall"] is True)
                trial["comparison_valid"] = (trial["control_ok"] and
                    trial["pacing"]["pacing_ok"] and trial["gate_coverage_ok"])
                results.append(trial)
                for x in (control, trial):
                    print(f"{profile} {x['stall_seconds']}s {mode}: "
                          f"{x['stop_cause'] or 'completed'}; pacing={x['pacing']['pacing_ok']}; "
                          f"equivalent={x['matches_no_stall']}", flush=True)
    if source_hashes() != source_sha256:
        raise RuntimeError("Harness sources changed during run")
    fields = ("profile", "equivalent_horizon_seconds", "stall_seconds", "mode", "stop_cause",
              "injection_status", "gate_coverage_ok", "actual_gate_s", "callbacks_returned_during_gate",
              "pacing_ok", "pacing_p99_ms", "pacing_max_ms", "control_ok", "comparison_valid",
              "iq_peak_blocks", "writer_peak_jobs", "writer_peak_bytes",
              "internal_discarded_samples", "pending_samples_discarded_at_shutdown",
              "feed_p99_ms", "feed_max_ms", "mean_cpu_percent",
              "process_lifetime_peak_rss_bytes", "matches_no_stall")
    with (output / "summary.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for x in results:
            s = x["stop"]
            w = s.get("async_archive", {}).get("writer", {})
            writer.writerow({**{k:x[k] for k in fields if k in x},
                "pacing_ok":x["pacing"]["pacing_ok"], "pacing_p99_ms":x["pacing"]["p99_ms"],
                "pacing_max_ms":x["pacing"]["max_ms"], "iq_peak_blocks":s["queue"]["peak_depth"],
                "writer_peak_jobs":w.get("peak_jobs"), "writer_peak_bytes":w.get("peak_bytes"),
                "internal_discarded_samples":s["internal_discarded_samples"],
                "pending_samples_discarded_at_shutdown":s["pending_samples_discarded_at_shutdown"]})
    with (output / "results.json").open("x", encoding="utf-8") as f:
        json.dump(dict(schema_version=2, clock="perf_counter_absolute_deadlines",
                       clock_diagnostics=clock_info,
                       python=sys.version, platform=platform.platform(),
                       sample_rate=virtual.FS, block_samples=virtual.BLOCK,
                       writer_max_jobs=jobs, writer_max_mib=mib,
                       source_sha256=source_sha256,
                       references=references, results=results), f, indent=2)
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--seconds", nargs="+", type=int, default=(1, 10))
    p.add_argument("--profiles", nargs="+", choices=("quiet", "busy"), default=("quiet",))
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
