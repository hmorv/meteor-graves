# Experimental asynchronous detector integration

The development branch contains an opt-in asynchronous NPZ path. The default
CLI remains the synchronous detector 1.1.1. The experimental mode records
version `1.2.0-dev` and an `archive_writer` object in session.json so that it
cannot be silently mixed with campaign 1.1.1 copies. This is not a release.
No changes to the observing installation are authorized by this document.
The separately authorized 23 December 2026 field trial is recorded in
[deployment evidence](async-deployment-20261223.md).

## Run on a separate development computer

```powershell
.\.venv\Scripts\python.exe detector.py --simulate --seconds 30 --async-writes `
    --writer-max-jobs 8 --writer-max-mib 32 --out async-test
```

The example budgets (8 jobs and 32 MiB of owned NPZ arrays) are provisional
development defaults, not hardware-qualified settings. Both include the job
currently being written. Actual RSS also includes DSP, source arrays, copies
in preparation, serialization buffers and Python overhead. The metadata
acknowledgement queue has the same job bound. The writer makes no storage
reservation; it retains the configured minimum free space preflight check.
Async mode and synchronous `--profile-writes` cannot be combined. Do not
start a second acquisition against the live campaign receiver.

## Ordering and thread ownership

The detector retains exclusive ownership of segmentation, frame timestamps,
NPZ file names, event CSV, archive health, and stdout. It submits a finalized
array dictionary and small immutable-by-convention metadata snapshot.
`ArchiveWriter` copies the arrays under its state lock and publishes NPZs
in FIFO order without overwriting existing names. `AsyncArchive` retains
bounded receipts and metadata. The producer reaps the successfully
completed prefix between IQ blocks and before submitting more jobs.
The event CSV row and its archive health record are emitted only after the
worker has completed the corresponding NPZ. The continuous archive health
record follows its NPZ. Other health messages (e.g. acquisition gaps or
loss) are emitted when observed, and can precede delayed archive completion
records. Files may exist momentarily before their index metadata.

Science fields use the original sample timestamps and shared event-row
constructor. Archive frame, exposure, loss and event counters are captured
at submission, not reconstructed from later state. Archive health UTC
and disk/latency diagnostics describe completion and can differ from the
synchronous path. `write_duration_s` is the NPZ worker publication elapsed
time, including its preflight; it does not include queue waiting or
metadata publication. The async processing ratio no longer includes NPZ
worker time and is not directly comparable to the synchronous total.
Archive metadata, logs, array preparation and copying still run on the
consumer and can block. No per-block diagnostics are written. Detailed
writer-stage profiling in async mode is a separate future task.

## Failure and close

- When either payload or metadata capacity is exhausted, submission fails
  explicitly, the job is not accepted, and the detector's existing main
  error handler stops acquisition. No silent discard or automatic retry.
- A writer failure is polled between IQ blocks; the accepted but unstarted
  suffix is cancelled. Successful prefix publications are still indexed
  during cleanup, even after a worker failure. A failed post-publication
  receipt can leave an explicitly reported final NPZ without metadata.
- If CSV/health/log acknowledgement fails, it is not replayed (a partial
  CSV or health write may already exist). Subsequent metadata is withheld;
  accepted NPZ work is drained when possible. The session is an error,
  not a valid complete scientific observation to combine.
- During normal close the receiver is stopped first by existing cleanup.
  Already accepted work is drained and acknowledged to free capacity before
  finalizing the remaining event and chunk. The writer is then closed and
  joined before the terminal stop record and streams close. If a submission
  has already failed, buffered work is recorded but not retried. Receiver
  cleanup errors also prevent a clean experimental stop.
- A kernel-blocked fsync cannot be interrupted by this design; a forced
  process kill can leave missing metadata or temporary files. This is not a
  transactional CSV/NPZ database, and no directory fsync has been added.
  Hard-link publication requires filesystem support; test the actual Pi
  volume and Windows volume. Do not fall back to overwriting observations.

The stop record has an optional `async_archive` object in this mode:
writer counts, capacity/peaks, failure and cancellation information,
metadata limit, indexed count/by kind, pending metadata target/sequence/
frame counts, completed NPZs not fully indexed, first rejected target and
metadata failure. Buffered event/spectral frames and pending hits are
reported separately: they can overlap each other and rejected data, and
must not be added as a sample-loss count. Stop event count is the number
of fully acknowledged event records; a partial metadata failure may leave
a CSV row despite the conservative count. Metadata failure and rejection
are terminal error conditions. If the health stream itself fails the
terminal record may be unavailable; an exit failure and partial artifacts
must be investigated. Existing IQ loss counters retain their meaning.

## Verification

Run the full suite and the targeted integration tests:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_async_detector -v
.\.venv\Scripts\python.exe -m unittest discover -v
```

The controlled tests replay portable fixed IQ in synchronous and async
modes; compare event CSV bytes, all NPZ arrays (values, dtype, field order),
and chronological spectral archive science metadata. Separate replays cover
a known acquisition gap and an interrupted event. Deterministic barriers
exercise callback/consumer progress during a blocked async write, queue
saturation, successful-prefix recovery after injected worker failure,
metadata write failure without CSV retry, receiver stop failure, and
shutdown with a one-job budget. The callback barrier is manually paced
synthetic data, not a real-time throughput test or receiver test.

The [deterministic archive stress harness](archive-stress.md) compares
1–60 seconds of virtual arrivals for both modes with no-stall references.
It does not replace real-time or hardware testing.

Before making async mode the default or releasing 1.2.0, complete
independent ARM64/storage tests, investigation of latency/CPU/RSS under
load, signal and service timeout/forced termination recovery, realistic
24–72 h operational qualification and review of error reporting. Preserve
original campaign data, current service and scientific parameters.
