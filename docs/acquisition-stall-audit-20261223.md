# Acquisition stall audit — 2026-12-23

Status: diagnostic baseline for a future asynchronous writer; no detector
changes, version bump, hardware test or deployment.

## Field evidence

Seven closed, real detector 1.1.1 sessions in the Ursids campaign metadata
snapshot `ursids-campaign-metadata-20261223.tar` (SHA-256
`127579a97dc5f3984e951058b28f041a64350f8c56c2958ba67b5c2b8976f070`)
were examined. All recorded a queue_overflow acquisition_loss, with
1,048,576 pending complex samples and 2,048 rejected samples. At
192,000 samples/s, the observed pending IQ corresponds to 5.461333 s.
This is buffered IQ duration, not a measured time from the start of
a stall to overflow, which depends on initial occupancy and arrivals.

All seven had one preceding NPZ write lasting at least that duration in
the previous 60 seconds of the health log:

| Session UTC prefix | Write | Duration (s) | Completion health to loss health (s) |
|---|---|---:|---:|
| 20261221T194750 | E000064 | 47.126 | 1.621 |
| 20261222T003716 | E000054 | 6.287 | 2.084 |
| 20261222T023057 | S002042.npz | 11.452 | 1.628 |
| 20261222T193317 | S000722.npz | 6.008 | 1.613 |
| 20261223T013512 | E000247 | 13.764 | 1.620 |
| 20261223T061620 | S000893.npz | 9.637 | 1.611 |
| 20261223T134346 | E000038 | 11.379 | 2.086 |

Per-session median continuous NPZ latency ranged from 0.507 to 0.557 s;
event NPZ medians ranged from approximately 0.064 to 0.068 s. Four
terminal associations concern event files and three continuous spectra.
Both paths must be addressed. The field evidence supports the synchronous
write stall hypothesis strongly but is not direct measurement of callback
failure time or attribution to a particular disk operation. Loss health
is emitted after the queue is drained; the recorded queue diagnostics
attached to archives can be stale during the write. Timing covers
`atomic_npz` including compression, file I/O, flush, fsync and rename,
not array preparation, CSV, health JSONL, or stdout. It cannot determine
which stage (or CPU scheduling or storage contention) caused the delay.

## Code audit (detector 1.1.1)

- `Airspy.callback` copies IQ and inserts into the bounded queue.
  `Airspy.blocks` yields to a single consumer in main.
- `Recorder.feed -> process -> finish_event/flush -> write_npz ->
  atomic_npz` runs synchronously on that consumer. While the writer is
  blocked the consumer cannot drain acquisition. `gap` and shutdown
  also finalize events and spectra.
- Event NPZ precedes the CSV reference, followed by event health and log.
  Continuous NPZ precedes its archive health record. Array preparation,
  free-space checks, JSONL/CSV writes and stdout can also block.
- The average processing ratio includes synchronous writes inside feed,
  but excludes some work outside feed and hides tail latency.
- `BoundedSampleQueue._pending_samples` traverses queued items while
  holding the queue condition; this affects callback insertion and queue
  snapshots. Measure before optimizing; not an established root cause.
- Existing failure semantics need explicit handling: event ID is incremented
  and the in-memory event detached before its required NPZ succeeds.
  Continuous IDs increment before successful write, and a close-time retry
  may produce a different ID. Do not equate attempted IDs with durable
  output counts. A writer failure must not be reported as a clean stop.

## Reproducible diagnostic (metadata only)

Run on local copies of closed sessions, not the live receiver:

```powershell
.\.venv\Scripts\python.exe -m tools.diagnose_acquisition --closed-copy `
    --session C:\validation\closed\session1 `
    --session C:\validation\closed\session2
```

The JSON stdout contains per-session hashes, median, nearest-rank p95
and maximum write latency for each archive type, and prior writes within
60 seconds of each recorded overflow (including any at least as long as
observed queued IQ duration). It rejects missing stop records, clock
discontinuities, and inconsistent overflow snapshots. No original data
are written or NPZ contents accessed. It is not a full integrity validator,
nor does absence of an association exclude a storage stall. In particular,
a write that failed before emitting health has no completed latency record.

## Deterministic reproduction

For checkouts using the reorganized test package, use
`python -m unittest tests.test_archive_stalls tests.test_diagnose_acquisition -v`.
The original command below is retained as historical evidence.

```powershell
.\.venv\Scripts\python.exe -m unittest test_archive_stalls test_diagnose_acquisition -v
```

The baseline tests gate the real atomic NPZ call reached by Recorder.process
in a separate consumer thread. They use actual Airspy.callback and its
bounded queue with simulated 2048-sample transfers, without loading the
native SDR library. For both event and spectral writes, 512 callbacks
are accepted and the 513th is rejected, with exactly 2048 rejected and
1,048,576 pending samples. A 20-block injection does not overflow.
The tests release the barrier and check that the real NPZ can be opened.
The barrier is an intentionally controlled stall; callbacks are not paced
in real time, and the test does not measure drive latency, drain/recovery
through the entire system or actual receiver behavior. Retain the
1.1.1 baseline evidence when introducing the new writer; adapt the
integration assertion for the future asynchronous path rather than
expecting it to reproduce the synchronous defect.

## Next development gate (not implemented)

1. Instrument monotonic durations for array materialization, compression,
   flush/fsync, rename, health/CSV/stdout and consumer service gaps. Record
   the actual callback failure monotonic time and queue depth without
   blocking the native callback. Keep diagnostic timestamps separate from
   sample-derived scientific times. Report bounded counters/histograms,
   not per-IQ-block disk logging.
2. Build a single FIFO writer accepting finalized, independently owned
   arrays and write metadata, with a bound on jobs **and bytes** including
   the in-flight job. Account for all accepted, completed, failed and
   unpersisted jobs. No silent discard, duplicate ID or overwrite.
3. Preserve NPZ/CSV/health ordering, with visible completion only after
   required file publication. Design shutdown and error paths before
   wiring to the detector; test saturation and failures deterministically.
4. Replay the original 1.0 numerical reference, gaps, interrupted events,
   and equivalent synthetic data through synchronous and asynchronous
   implementations, without changing scientific settings or schemas.
5. Qualify separately on Pi/storage, with nominal 24–72 h objectives,
   queue peaks, latency tails, loss accounting and rollback. Never deploy
   during the active campaign merely to test the change.
