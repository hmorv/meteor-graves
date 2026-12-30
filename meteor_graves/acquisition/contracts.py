"""Shared receiver queue, block contract and acquisition failure types.

Preserves the existing Airspy tuple semantics. An unsupported controller
loss count is represented by None only for a source with explicit test-only
loss capability metadata.
"""
from collections import deque
import queue
import threading
import time
from typing import Callable, Iterator, NamedTuple, Protocol
import numpy as np


class CleanupError(RuntimeError):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("; ".join(str(error) for error in errors))

class AcquisitionError(RuntimeError):
    def __init__(self, reason, message, controller_reported_samples=None,
                 internal_discarded_samples=None, pending_samples=None,
                 loss_unknown=False, queue_snapshot=None,
                 pending_samples_disposition="not_drained",
                 callback_failure_monotonic_ns=None):
        self.reason = reason
        self.controller_reported_samples = controller_reported_samples
        self.internal_discarded_samples = internal_discarded_samples
        self.pending_samples = pending_samples
        self.loss_unknown = loss_unknown
        self.queue_snapshot = queue_snapshot or {}
        self.pending_samples_disposition = pending_samples_disposition
        self.recorded = False
        self.callback_failure_monotonic_ns = callback_failure_monotonic_ns
        super().__init__(message)

class BoundedSampleQueue:
    def __init__(self, maxsize):
        self.maxsize = maxsize
        self._items = deque()
        self._condition = threading.Condition()
        self._max_depth = 0
        self._max_pending_samples = 0

    def put_nowait(self, item):
        with self._condition:
            if len(self._items) >= self.maxsize:
                raise queue.Full
            self._items.append(item)
            self._max_depth = max(self._max_depth, len(self._items))
            self._max_pending_samples = max(
                self._max_pending_samples, self._pending_samples()
            )
            self._condition.notify()

    def get(self, timeout=None):
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._condition:
            while not self._items:
                if deadline is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise queue.Empty
                self._condition.wait(remaining)
            return self._items.popleft()

    def _pending_samples(self):
        return sum(len(item[0]) for item in self._items)

    def snapshot(self):
        with self._condition:
            return {
                "depth": len(self._items),
                "pending_samples": self._pending_samples(),
                "capacity": self.maxsize,
                "peak_depth": self._max_depth,
                "peak_pending_samples": self._max_pending_samples,
            }


class SampleBlock(NamedTuple):
    """Owned complex64 IQ and existing callback-end timestamps.

    A reported controller loss count is in effective DSP samples.
    None explicitly means the source does not expose a count. The recorder
    admits None only on the separately marked experimental RTL path.
    """
    samples: np.ndarray
    wall_stamp: float
    controller_dropped_samples: int | None
    monotonic_stamp: float


class Receiver(Protocol):
    """Minimal interface consumed by the existing live recorder."""
    fs: int
    q: BoundedSampleQueue
    error: AcquisitionError | None
    profile_writes: bool

    def source_metadata(self) -> dict: ...
    def blocks(self, stop_requested: Callable[[], bool] | None = None
               ) -> Iterator[SampleBlock]: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...
