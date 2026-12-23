"""Standalone bounded FIFO NPZ publication worker.

The core publishes NPZs only; async_archive.py coordinates detector metadata.
A private session directory is required; the single producer owns its source
arrays until submit returns.
"""
from collections import deque
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
from types import MappingProxyType

import numpy as np


class WriterFull(RuntimeError):
    """The job was not accepted; the caller must explicitly handle pressure."""


class WriterClosed(RuntimeError):
    pass


class WriterFailed(RuntimeError):
    pass


class WriterTimeout(TimeoutError):
    pass


class PublishError(OSError):
    def __init__(self, message, *, stage, published):
        self.stage = stage
        self.published = published
        super().__init__(message)


@dataclass(frozen=True)
class ArchiveJob:
    sequence: int
    target: str
    arrays: MappingProxyType
    payload_bytes: int


_TARGET = re.compile(r"(?:events/E|spectra/S)[0-9]{6,}\.npz\Z")
_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def publish_npz(root, job, min_free_bytes=0):
    """Publish without replacing an existing final path.

    A same-directory temporary file, fsync, then atomic hard-link creation
    are required. No overwrite fallback is permitted. Filesystem support and
    the private, non-adversarial session directory are prerequisites.
    """
    target = root / job.target
    temporary = None
    published = False
    stage = "preflight"
    try:
        if target.parent.is_symlink() or target.parent.resolve() != target.parent:
            raise OSError("Archive directory must not be a symlink")
        if not target.parent.is_dir():
            raise OSError("Missing archive directory")
        if shutil.disk_usage(target.parent).free < min_free_bytes:
            raise OSError("Insufficient free disk space")
        if os.path.lexists(target):
            raise FileExistsError(str(target))
        stage = "temporary_write"
        stream = tempfile.NamedTemporaryFile(mode="wb", prefix="."+target.name+".",
                                             suffix=".tmp", dir=target.parent,
                                             delete=False)
        temporary = Path(stream.name)
        try:
            stage = "serialization"
            np.savez_compressed(stream, **job.arrays)
            stage = "flush"
            stream.flush()
            stage = "fsync"
            os.fsync(stream.fileno())
        except BaseException as primary:
            try:
                stream.close()
            except BaseException as cleanup:
                primary.add_note(f"Temporary file close failed: {cleanup!r}")
            raise
        stage = "close"
        stream.close()
        stage = "publish"
        # Linking is atomic and refuses an already existing name, including
        # a target created between preflight and publication.
        os.link(temporary, target)
        published = True
        stage = "temporary_cleanup"
        temporary.unlink()
        temporary = None
    except BaseException as exc:
        error = PublishError(f"{type(exc).__name__}: {exc}", stage=stage, published=published)
        for note in getattr(exc, "__notes__", ()):
            error.add_note(note)
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as cleanup:
                error.add_note(f"Temporary cleanup failed: {cleanup!r}")
        raise error from exc


class ArchiveWriter:
    """Bound accepted work (queued + in flight) by both jobs and payload bytes.

    submit is non-waiting on capacity, but makes owned array copies under a
    short state lock. No storage operation runs under that lock. A publisher
    override is a trusted test seam; it must not retain array references.
    """
    def __init__(self, root, *, max_jobs, max_bytes, min_free_bytes=0, publisher=None):
        for name, value in (("max_jobs", max_jobs), ("max_bytes", max_bytes)):
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if type(min_free_bytes) is not int or min_free_bytes < 0:
            raise ValueError("min_free_bytes must be a nonnegative integer")
        self.root = Path(root).resolve(strict=True)
        for folder in ("events", "spectra"):
            path = self.root/folder
            if not path.is_dir() or path.is_symlink() or path.resolve() != path:
                raise ValueError("Require existing independent archive directories")
        self.max_jobs = max_jobs
        self.max_bytes = max_bytes
        self.min_free_bytes = min_free_bytes
        self._publisher = publisher or publish_npz
        self._cv = threading.Condition()
        self._queue = deque()
        self._live_targets = set()
        self._active = None
        self._bytes = 0
        self._peak_jobs = 0
        self._peak_bytes = 0
        self._accepted = self._completed = self._failed = self._cancelled = 0
        self._rejected_capacity = self._rejected_state = 0
        self._failure = None
        self._cancelled_range = None
        self._state = "open"
        self._last_write_s = None
        self._max_write_s = 0.0
        self._total_write_s = 0.0
        self._thread = threading.Thread(target=self._run, name="meteor-archive-writer", daemon=False)
        self._thread.start()

    @staticmethod
    def _payload(target, arrays):
        if not isinstance(target, str) or not _TARGET.fullmatch(target):
            raise ValueError("Require canonical events/E...npz or spectra/S...npz target")
        if not isinstance(arrays, dict) or not arrays:
            raise ValueError("Require nonempty array dictionary")
        size = 0
        for key, array in arrays.items():
            if not isinstance(key, str) or not _KEY.fullmatch(key) or key in ("file", "allow_pickle"):
                raise ValueError("Invalid NPZ key")
            if type(array) is not np.ndarray or array.dtype.kind not in "biufc":
                raise ValueError("Require plain numeric or boolean ndarray without objects")
            size += array.nbytes
        if size <= 0:
            raise ValueError("Empty payload")
        return size

    def _state_error(self):
        if self._failure is not None:
            return WriterFailed(f"Archive writer failed: {self._failure['target']}: "
                                f"{self._failure['message']}")
        return WriterClosed(f"Archive writer is {self._state}")

    def submit(self, target, arrays):
        size = self._payload(target, arrays)
        with self._cv:
            if self._state != "open":
                self._rejected_state += 1
                raise self._state_error()
            if not self._thread.is_alive():
                self._rejected_state += 1
                raise WriterFailed("Archive worker terminated without a completion state")
            jobs = len(self._queue) + int(self._active is not None)
            if jobs >= self.max_jobs or self._bytes + size > self.max_bytes:
                self._rejected_capacity += 1
                raise WriterFull(f"Archive job not accepted: {target}; jobs={jobs}/{self.max_jobs}, "
                                 f"bytes={self._bytes}/{self.max_bytes}, requested={size}")
            if target in self._live_targets:
                raise ValueError("Target already queued or in flight")
            owned = {}
            for key, array in arrays.items():
                copy = np.array(array, copy=True, order="C", subok=False)
                copy.flags.writeable = False
                owned[key] = copy
            # The caller must not mutate its arrays/dict until submit returns.
            sequence = self._accepted + 1
            job = ArchiveJob(sequence, target, MappingProxyType(owned), size)
            self._queue.append(job)
            self._live_targets.add(target)
            self._accepted = sequence
            self._bytes += size
            self._peak_jobs = max(self._peak_jobs, jobs+1)
            self._peak_bytes = max(self._peak_bytes, self._bytes)
            self._cv.notify()
            return sequence

    def _run(self):
        while True:
            with self._cv:
                while not self._queue and self._state == "open":
                    self._cv.wait()
                if not self._queue:
                    if self._state == "draining":
                        self._state = "closed"
                    self._cv.notify_all()
                    return
                job = self._queue.popleft()
                sequence, target, size = job.sequence, job.target, job.payload_bytes
                self._active = (sequence, target, size)
            begin = time.monotonic()
            failure = None
            try:
                self._publisher(self.root, job, self.min_free_bytes)
            except BaseException as exc:
                # Store values only, not tracebacks retaining array payloads.
                failure = dict(sequence=sequence, target=target,
                               error_type=type(exc).__name__, message=str(exc),
                               stage=getattr(exc, "stage", None),
                               published=getattr(exc, "published", None),
                               notes=list(getattr(exc, "__notes__", ())))
            duration = time.monotonic() - begin
            del job
            with self._cv:
                self._active = None
                self._live_targets.remove(target)
                self._bytes -= size
                self._last_write_s = duration
                self._max_write_s = max(duration, self._max_write_s)
                self._total_write_s += duration
                if failure is None:
                    self._completed += 1
                else:
                    self._failure = failure
                    self._failed += 1
                    self._state = "failed"
                    if self._queue:
                        self._cancelled_range = (self._queue[0].sequence,
                                                 self._queue[-1].sequence)
                    self._cancelled += len(self._queue)
                    self._queue.clear()
                    self._live_targets.clear()
                    self._bytes = 0
                self._cv.notify_all()
                if failure is not None:
                    return

    def snapshot(self):
        with self._cv:
            active = self._active
            return dict(state=self._state, max_jobs=self.max_jobs, max_bytes=self.max_bytes,
                        accepted=self._accepted, completed=self._completed, failed=self._failed,
                        cancelled=self._cancelled, rejected_capacity=self._rejected_capacity,
                        rejected_state=self._rejected_state, queued=len(self._queue),
                        in_flight=int(active is not None), pending_bytes=self._bytes,
                        peak_jobs=self._peak_jobs, peak_bytes=self._peak_bytes,
                        active_sequence=active[0] if active else None,
                        active_target=active[1] if active else None,
                        active_bytes=active[2] if active else 0,
                        last_completed_sequence=self._completed,
                        cancelled_sequence_range=self._cancelled_range,
                        failure=({**self._failure, "notes": list(self._failure["notes"])}
                                 if self._failure else None),
                        last_write_s=self._last_write_s, max_write_s=self._max_write_s,
                        total_write_s=self._total_write_s)

    def check(self):
        with self._cv:
            if self._failure is not None:
                raise self._state_error()
            if not self._thread.is_alive() and self._state != "closed":
                raise WriterFailed("Archive worker terminated without a completion state")

    def wait_idle(self):
        """Wait for accepted work without closing submissions (shutdown use only)."""
        with self._cv:
            while self._queue or self._active is not None:
                if not self._thread.is_alive():
                    raise WriterFailed("Archive worker terminated with pending work")
                self._cv.wait(.1)
            if self._failure is not None:
                raise self._state_error()
            if self._state != "closed" and not self._thread.is_alive():
                raise WriterFailed("Archive worker terminated without a completion state")

    def close(self, timeout=None):
        """Close submissions, drain accepted jobs and join; cannot cancel fsync."""
        if threading.current_thread() is self._thread:
            raise RuntimeError("The writer cannot join itself")
        if timeout is not None:
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
                raise ValueError("Invalid join timeout")
            if not np.isfinite(timeout) or timeout < 0:
                raise ValueError("Invalid join timeout")
        with self._cv:
            if self._state == "open":
                self._state = "draining"
            self._cv.notify_all()
        self._thread.join(timeout)
        if self._thread.is_alive():
            raise WriterTimeout("Writer still running; accepted work not known to be complete")
        self.check()
        snapshot = self.snapshot()
        if snapshot["state"] != "closed" or snapshot["completed"] != snapshot["accepted"]:
            raise WriterFailed("Archive worker stopped without completing all accepted work")
        return snapshot
