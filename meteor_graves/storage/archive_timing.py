"""Opt-in monotonic archive timing, separate from scientific measurements."""
from contextlib import contextmanager, nullcontext
import json
import time


class ArchiveTiming:
    def __init__(self, kind, target, attempt):
        self.data = dict(schema_version=1, kind=kind, target=target, attempt=attempt,
                         started_monotonic_ns=time.monotonic_ns(), stages={},
                         encoder_file_calls={}, queue_before=None, queue_after=None)

    @contextmanager
    def stage(self, name):
        start = time.monotonic_ns()
        status = "ok"
        try:
            yield
        except BaseException:
            status = "error"
            self.data.setdefault("failed_stage", name)
            raise
        finally:
            end = time.monotonic_ns()
            self.data["stages"][name] = dict(start_monotonic_ns=start, end_monotonic_ns=end,
                                              elapsed_ns=end-start, status=status)

    def wrap_encoder_file(self, stream):
        return TimedEncoderFile(stream, self.data["encoder_file_calls"])


class TimedEncoderFile:
    """Measure buffered file calls nested in NumPy/ZIP serialization.

    These are Python file API elapsed times, not physical block-device I/O.
    """
    def __init__(self, stream, counters):
        self.stream = stream
        self.counters = counters

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def _call(self, name, *args, **kwargs):
        start = time.monotonic_ns()
        entry = self.counters.setdefault(name, dict(calls=0, elapsed_ns=0))
        try:
            return getattr(self.stream, name)(*args, **kwargs)
        finally:
            entry["calls"] += 1
            entry["elapsed_ns"] += time.monotonic_ns()-start

    def write(self, *args, **kwargs):
        return self._call("write", *args, **kwargs)

    def seek(self, *args, **kwargs):
        return self._call("seek", *args, **kwargs)

    def tell(self, *args, **kwargs):
        return self._call("tell", *args, **kwargs)

    def flush(self, *args, **kwargs):
        return self._call("flush", *args, **kwargs)


def stage(timing, name):
    return timing.stage(name) if timing is not None else nullcontext()


class ArchiveProfiler:
    def __init__(self, path, queue_snapshot=None):
        self.stream = path.open("x", encoding="utf-8", buffering=1)
        self.snapshot = queue_snapshot
        self.attempt = 0

    @contextmanager
    def operation(self, kind, target):
        self.attempt += 1
        timing = ArchiveTiming(kind, target, self.attempt)
        primary = None
        try:
            if self.snapshot is not None:
                with timing.stage("queue_snapshot_before"):
                    timing.data["queue_before"] = self.snapshot()
            yield timing
        except BaseException as exc:
            primary = exc
            raise
        finally:
            # Snapshot or diagnostic output failures must not hide a primary
            # storage/processing error. A lone diagnostic failure fails the run.
            try:
                if self.snapshot is not None:
                    with timing.stage("queue_snapshot_after"):
                        timing.data["queue_after"] = self.snapshot()
            except BaseException as exc:
                if primary is None:
                    primary = exc
                    raise
                primary.add_note(f"Archive timing snapshot failed: {exc!r}")
            finally:
                timing.data["finished_monotonic_ns"] = time.monotonic_ns()
                timing.data["status"] = "error" if primary is not None else "ok"
                try:
                    self.stream.write(json.dumps(timing.data, allow_nan=False)+"\n")
                except BaseException as exc:
                    if primary is None:
                        raise
                    primary.add_note(f"Archive timing output failed: {exc!r}")

    def close(self):
        self.stream.close()
