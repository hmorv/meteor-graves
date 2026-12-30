# Experimental synchronous archive timing

Development-only instrumentation for the existing detector 1.1.1
synchronous path. This is not a new detector release, asynchronous writer
or field qualification. Do not copy this development detector onto the
active campaign receiver. Keep profiled sessions separate from the
campaign data; session metadata marks the optional diagnostic.

## Run

From a separate development checkout on the desktop, using synthetic IQ:

```powershell
.\.venv\Scripts\python.exe detector.py --simulate --seconds 30 --profile-writes --out profiling-test
```

The ordinary unprofiled CLI remains the default. The profile sidecar is
not created without the explicit flag. No FFT, timestamps, thresholds,
event logic, scientific arrays, archive file names, compression settings
or CSV fields are intentionally changed. The implementation is now in
`meteor_graves/storage/archive_timing.py` with a root compatibility import.
Use the full development checkout, not individual files. On a separate test Pi,
use the same flag with synthetic data or an independently available
receiver after arranging a test; never start a second acquisition from
the active receiver.

## Output and measurement limits

`session.json` contains an optional `archive_timing` object with schema
version 1, filename `archive_timing.jsonl` and monotonic clock name.
The sidecar contains one record per attempted event or continuous
spectral publication, including attempts that fail before an NPZ exists.
An attempt number is a diagnostic sequence, not a count of committed
files. A completed attempt does not imply filesystem durability beyond
the existing NPZ fsync/replace policy.

- `started_monotonic_ns`, `finished_monotonic_ns`: monotonic operation
  boundaries including queue snapshot overhead; the final sidecar write
  itself is outside the measured interval.
- `stages`: named intervals with start/end monotonic nanoseconds,
  elapsed nanoseconds and status. Includes array materialization,
  disk free space before/after continuous writes, temporary file open
  and lifetime, NumPy compressed NPZ serialization, explicit flush,
  fsync, atomic replace, event CSV, archive health JSONL and stdout.
  The NPZ temporary file lifetime encloses open/serialization/flush/fsync
  and close. Do not add nested intervals as if they were disjoint.
- `encoder_file_calls`: bounded per-attempt counts and summed elapsed
  nanoseconds of buffered file API write/seek/tell/flush calls nested
  inside NumPy/ZIP serialization. These calls may involve buffering,
  OS scheduling and I/O; subtraction from the enclosing encode-and-write
  stage is a residual, **not an isolated compression CPU timer or
  physical disk write measurement**.
- `queue_before`, `queue_after`: actual consumer-side queue snapshots
  (null without a receiver); peak occupancy is cumulative as in 1.1.1.
  Boundary snapshots do not measure instantaneous depth throughout a
  write. On a profiled receiver callback failure, the acquisition-loss
  health record also includes `callback_failure_monotonic_ns` (captured
  after detection, before the failure snapshot) and
  `loss_recorded_monotonic_ns` (on the consumer). These clocks can be
  compared with the sidecar **within the same session**. No disk writes
  or additional per-successful-callback instrumentation are introduced.
- `status`, optional `failed_stage`: attempts that raise errors are
  marked as errors, without claiming their arrays were committed.
  Sidecar errors alone fail the development run; an error during
  diagnostic output must not replace the primary processing exception.
  A forced shutdown, disk full or diagnostic I/O error may leave
  incomplete sidecar records. The additional sidecar itself can block;
  overhead needs to be measured on target hardware. This is diagnostic
  evidence, not a persistence guarantee.

Legacy health values `write_duration_s` and science output schemas are
retained. The current average processing ratio is still an aggregate;
the sidecar enables tail-latency analysis but does not measure all
consumer service gaps or all operations performed outside archive
publication. The baseline synchronous storage failure semantics are
unchanged; handling partial publication and attempted versus persisted
IDs is a requirement for the future writer.

Example desktop inspection:

```powershell
$session = Get-ChildItem .\profiling-test -Directory |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
$rows = Get-Content (Join-Path $session.FullName "archive_timing.jsonl") |
    ForEach-Object { $_ | ConvertFrom-Json }
$rows | Select-Object kind,target,status,
    @{n="encode_ms";e={$_.stages.npz_encode_and_write.elapsed_ns / 1e6}},
    @{n="fsync_ms";e={$_.stages.file_fsync.elapsed_ns / 1e6}},
    @{n="replace_ms";e={$_.stages.atomic_replace.elapsed_ns / 1e6}} |
    Format-Table -AutoSize
```

## Verification

`python -m unittest tests.test_archive_timing -v` checks profile-on versus
profile-off science arrays and event CSV byte equality on the fixed
portable 30 s reference IQ, stage boundaries and nested call timing,
fsync/rename exceptions, diagnostic output failure and actual queue
snapshots with callback failure timestamps, including failure within a
controlled fsync interval. The existing detector 1.0
reference test and synchronous stall regression remain in the full
suite. Synthetic equivalence does not demonstrate long-duration
hardware reliability or the physical cause of the campaign stalls.

Next gate: implement a standalone bounded FIFO archive worker (including
in-flight bytes and jobs), test pressure, errors and shutdown, then
integrate without changing acquisition science. Do not activate it in
the campaign installation.
