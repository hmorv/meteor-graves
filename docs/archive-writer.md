# Standalone bounded archive writer (development)

Status: implemented and tested as a standalone NPZ worker; not connected
to Detector/Recorder. The operational detector continues to write
synchronously. No release, live experiment or hardware qualification.

## Contract

`archive_writer.ArchiveWriter` runs one non-daemon FIFO worker. Construct
it in a new private session directory with existing `events/` and
`spectra/` subdirectories and explicitly choose positive `max_jobs` and
`max_bytes` (no production defaults chosen yet).

```python
from archive_writer import ArchiveWriter

writer = ArchiveWriter(session_path, max_jobs=8, max_bytes=32 * 1024**2)
try:
    sequence = writer.submit("spectra/S000001.npz", arrays)
    writer.check()
finally:
    writer.close()
```

The example budgets are illustrative, not recommended Pi settings.
Follow the detector's future coordinated error and shutdown contract
when integrating; this example is only for a standalone successful run.

- A submission accepts plain numerical/boolean NumPy arrays. It copies
  them into independently owned, C-contiguous read-only arrays. Source
  arrays and dictionary must not change during submission; they may be
  changed afterwards. The copies are the worker's private payload.
- Capacity limits count waiting work AND the job currently being
  written, including its array payload. `submit` checks both limits before
  allocating the copies. Payload bytes are the sum of ndarray nbytes,
  not a process RSS quota: caller arrays, Python/NumPy allocator overhead,
  serialization/compression temporaries, filesystem buffers and DSP
  structures are outside this bound. The state lock covers validation
  of capacity, copying and queue insertion; disk operations do not run
  under it. Submission does not wait for queue capacity, though copying
  and lock acquisition take time.
- Submission returns an increasing sequence on acceptance, not proof
  of publication. A full or oversized job raises `WriterFull` before
  being accepted. No silently dropped jobs, automatic retry or unbounded
  waiting. Future detector integration must stop acquisition explicitly on
  saturation, account for the rejected job and drain accepted jobs when safe.
- Only lexical canonical `events/E000001.npz` or
  `spectra/S000001.npz`-style target paths are accepted. Duplicate pending
  targets are rejected; an already persisted target fails on publication
  rather than overwriting. The owner must use a private session directory
  that is not concurrently rearranged or replaced; this is not a security
  boundary against adversarial filesystem manipulation.

## Publication

A same-directory unique temporary file receives the unchanged compressed
NumPy NPZ format, then is flushed, fsynced and closed. Atomic hard-link
creation publishes the final name **without replacing an existing name**,
even if it appeared after preflight. The temporary link is then removed.
No fallback to replacing files. This requires hard-link support on the
target filesystem (e.g. intended ext4 / NTFS; validate the real volume).
The protocol does not fsync the containing directory or promise power-loss
durability; unsupported filesystems fail explicitly. The optional
`min_free_bytes` guard is a preflight free-space check, not a reservation.

A failed write removes its own temporary file on a best-effort basis.
If temporary cleanup fails after successful publication, the failure
explicitly records `published=true`: the final file may exist even though
the attempt did not complete successfully. Earlier completed files are
never deleted. Primary write errors are retained when close/cleanup
also fail (secondary details in notes).

## Failure and shutdown

The first worker failure is terminal: stop accepting submissions, mark
one failed attempt, cancel the still-queued suffix, release its payloads,
and preserve the successfully completed prefix. A failure snapshot includes
the target, sequence, stage, message and publication state (null for an
unknown test-publisher result). `check()`, later submissions, and `close()`
surface the failure. No worker traceback is retained in state (would pin
the arrays). Cancellation means the queued jobs were not written, not
that their associated IQ was necessarily lost; account separately.

`snapshot()` provides queued and in-flight counts, accepted/completed/
failed/cancelled counts, rejection counters for capacity and writer
state, byte and job peaks, active target, completed prefix sequence,
cancelled sequence range, last/max/total attempt duration and failure.
The conservation invariant is:

```
accepted = completed + failed + cancelled + queued + in_flight
```

Validation errors and duplicate pending targets are exceptions, not
capacity/state rejections. Callers must associate accepted sequences and
targets as needed for their own metadata. The standalone worker does not
write event CSV, archive health, or the profiling sidecar, and exposes
no per-job completion callback yet. Its successful FIFO prefix is the
completion boundary. Integration must explicitly preserve ordering and
bound the corresponding metadata, and record unpersisted work even on
error.

`close(timeout=...)` disallows new jobs, drains accepted jobs, and joins
the worker. On timeout it raises a distinct error and leaves the worker
running in the draining state. A subsequent call can wait again.
It cannot interrupt a kernel-blocked fsync or guarantee graceful shutdown
under forced process termination. No daemon thread is used to silently
abandon accepted work. A successful close requires all accepted jobs
completed. A worker error is never a successful close.

## Verification and next gate

`python -m unittest test_archive_writer -v` uses real local NPZ writes
and deterministic barriers. Tests cover ownership/FIFO, job and byte
pressure including in-flight work, input validity, no overwrite even with
a target creation race, timeout and repeat close, disk-space guard,
serialization/fsync/close/cleanup failures, cancelled suffix and exact
conservation. Original numerical reference fixture arrays are published
with both writers and compared field-by-field, including dtype and
values. This is format equivalence at the worker boundary, not a
full asynchronous scientific detector replay.

Next: define and implement bounded metadata/acknowledgement ordering,
wire optional asynchronous acquisition with propagation of writer
failure and rejected-job accounting, preserve the original scientific
algorithm, and test entire sessions (including gaps, simultaneous
failures, shutdown and real-clock stalls). Validate the final
implementation on a separate system before deployment. No test or
new code should access the active campaign receiver.
