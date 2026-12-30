"""Bounded acknowledgement coordinator for the experimental detector writer."""
from collections import deque
import shutil
import threading
import time

from .archive_writer import ArchiveWriter, PublishError, WriterFull, publish_npz


class AsyncArchive:
    """Single-consumer metadata, separate worker-owned NPZ persistence.

    The pending deque bounds accepted but not acknowledged metadata and the
    receipt map is a subset of those jobs (plus the submission in progress).
    The worker never writes Recorder's CSV, health or stdout.
    """
    def __init__(self, path, max_jobs, max_bytes, min_free_bytes, acknowledge):
        self.max_jobs = max_jobs
        self.pending = deque()
        self.receipts = {}
        self.lock = threading.Lock()
        self.acknowledge = acknowledge
        self.indexed = self.indexed_events = self.indexed_spectra = 0
        self.metadata_failure = None
        self.rejection = None
        self.writer = ArchiveWriter(path, max_jobs=max_jobs, max_bytes=max_bytes,
                                    min_free_bytes=min_free_bytes, publisher=self._publish)

    def _publish(self, root, job, minimum):
        try:
            before = shutil.disk_usage(root).free
        except Exception as error:
            raise PublishError(str(error), stage="disk_usage_before", published=False) from error
        started = time.monotonic()
        # The underlying worker also checks the configured free-space floor.
        publish_npz(root, job, minimum)
        elapsed = time.monotonic()-started
        try:
            after = shutil.disk_usage(root).free
            with self.lock:
                self.receipts[job.sequence] = dict(write_duration_s=elapsed,
                                                   free_gib=round(before/2**30, 2),
                                                   free_gib_after=round(after/2**30, 2))
        except Exception as error:
            raise PublishError(str(error), stage="postpublish_receipt", published=True) from error

    def reject(self, target, frames, error):
        if self.rejection is None:
            self.rejection = dict(target=target, frames=frames,
                                  error_type=type(error).__name__, message=str(error))

    def reap(self, check=True):
        if self.metadata_failure is None and self.pending:
            completed = self.writer.snapshot()["last_completed_sequence"]
            while self.pending and self.pending[0][0] <= completed:
                seq, target, metadata = self.pending[0]
                try:
                    with self.lock:
                        receipt = self.receipts.get(seq)
                    if receipt is None:
                        raise RuntimeError("Missing completion receipt")
                    self.acknowledge(target, metadata, receipt)
                except Exception as error:
                    self.metadata_failure = dict(sequence=seq, target=target,
                                                 error_type=type(error).__name__, message=str(error))
                    raise
                self.pending.popleft()
                with self.lock:
                    del self.receipts[seq]
                self.indexed += 1
                if target.startswith("events/"):
                    self.indexed_events += 1
                else:
                    self.indexed_spectra += 1
        if check:
            if self.metadata_failure is not None:
                raise RuntimeError("Archive metadata publication failed: "+self.metadata_failure["message"])
            self.writer.check()

    def submit(self, target, arrays, metadata):
        if self.rejection is not None:
            raise RuntimeError("Previous archive submission failed")
        self.reap()
        if len(self.pending) >= self.max_jobs:
            raise WriterFull("Archive metadata acknowledgement limit reached")
        seq = self.writer.submit(target, arrays)
        self.pending.append((seq, target, metadata))

    def idle(self):
        self.writer.wait_idle()
        self.reap()

    def close(self):
        primary = None
        try:
            self.writer.close()
        except Exception as error:
            primary = error
        try:
            # Even a failed writer can have a successful completed prefix.
            self.reap(check=False)
        except Exception as error:
            if primary is None:
                primary = error
            else:
                primary.add_note(f"Archive metadata cleanup: {error!r}")
        if primary:
            raise primary
        if self.metadata_failure is not None:
            raise RuntimeError("Archive metadata publication failed: "+self.metadata_failure["message"])
        if self.rejection is not None:
            raise RuntimeError("Archive submission failed: "+self.rejection["message"])

    def snapshot(self):
        writer = self.writer.snapshot()
        return dict(writer=writer, metadata_limit=self.max_jobs, indexed=self.indexed,
                    indexed_events=self.indexed_events, indexed_spectra=self.indexed_spectra,
                    pending_metadata=[dict(sequence=seq, target=target,
                                           frames=metadata["frames"])
                                      for seq, target, metadata in self.pending],
                    unindexed_completed=writer["completed"]-self.indexed,
                    rejected=self.rejection, metadata_failure=self.metadata_failure)
