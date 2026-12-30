# Deterministic archive stall comparison

This development-only harness uses synthetic IQ, no native SDR library,
and a virtual arrival clock. It exercises the real Python Airspy callback,
bounded IQ queue, Recorder DSP, synchronous NPZ writer, experimental
asynchronous writer and cleanup. It does not change acquisition code,
read observation sessions, or start a service.

## Run on a development computer

Use a fresh output directory (creation fails if the directory exists).

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_stress_archive -v
.\.venv\Scripts\python.exe -m tools.stress_archive `
    --output-dir C:\meteor-graves-validation\archive-stress-run01 `
    --seconds 1 5 10 30 60 --profiles quiet busy `
    --writer-max-jobs 8 --writer-max-mib 32
```

All defaults above are explicit in this example. The synthetic sessions
use default science parameters, 192 kS/s, 2048 samples per block, 512 IQ
blocks and a zero free-space floor only for this isolated test. No local
station configuration is loaded. Allow enough space for 30 small
synthetic sessions. Never run against a live observation directory.

## Schedule and interpretation

- Fixed-seed complex Gaussian noise and synthetic narrowband pulses.
  The quiet profile injects one pulse; the busy profile injects a pulse
  every four seconds. These are test stimuli, not a meteor population.
- All arms process the same initial 938 blocks (~10.005 s) to warm up
  the detector. The harness forces an early spectral flush to establish
  a common barrier at the first NPZ. Subsequent archives use the normal
  30-second frame threshold.
- Each duration represents floor(seconds × 192000 / 2048) new callbacks
  during a blocked publication: 93, 468, 937, 2812 and 5625 respectively.
  The first 512 arrivals fit in the IQ queue if the consumer is blocked;
  the 513th is rejected (5.472 s from the barrier at the ideal callback
  cadence). No additional callbacks are generated after a terminal error.
- The no-stall reference flushes at the same sample position. In the
  synchronous arm the consumer cannot run until the barrier is released.
  In the asynchronous arm the worker is blocked but each accepted
  callback is consumed immediately before the next virtual arrival.
  The two arms therefore model ideal consumer progress outside the
  blocked publication, not a shared real-time CPU budget.
- On release the real NPZ publication runs. The synchronous arm drains
  accepted IQ even after callback overflow, as production does. The
  asynchronous arm drains accepted writer jobs and commits their
  metadata; a rejected archive is explicitly recorded. Healthy arms
  receive 188 more blocks (~2 seconds) and close normally.
- The barrier delays the entire publication call, rather than a specific
  kernel syscall. The reported detector wall durations are **not** the
  configured simulated stall durations. No actual 60-second sleep is
  implied or measured.

## Outputs and checks

`summary.csv` has 20 comparison rows; `results.json` includes the ten
no-stall reference sessions, both comparison arms, startup settings,
hashes of implementation modules, counts, stop reasons, IQ and writer
snapshots, and the original synthetic session directories. On an unexpected
exception the run fails, and partial synthetic sessions remain for
inspection; do not interpret a partial run as a completed matrix.

Successful comparison arms must match the no-stall reference event CSV
byte-for-byte, NPZ inventory, array dtype/order/values and scientific
archive health fields. The harness additionally checks callbacks accepted
and delivered, exact rejected blocks, final published/indexed inventories,
writer bounds and conservation. A saturated arm has no equivalence claim
(`matches_no_stall` is null/blank), not a perfect scientific result.
A successful expected rejection is not a harness failure.

`stall_consumed_blocks` counts feeds completed *during* the gate; it
excludes the feed raising archive capacity pressure. Delivered blocks include
that feed, which may have processed only part of its input; delivered count
is not a scientific exposure or sample-loss estimate. `stop_cause` separates
IQ queue overflow from writer/metadata capacity rejection. The latter is not
a callback sample rejection. Some buffered frames are unpersisted when the
writer stops, even if exact IQ-discard counters are zero.

The separate unit suite tests recovery, IQ overflow, writer job/metadata
pressure, byte pressure, and refusal to overwrite an existing output.

## Remaining qualification

This is a deterministic stress comparison, not a real-time throughput,
CPU, thermal, USB or storage endurance benchmark. It does not simulate
the effect of compression, GIL contention, metadata writes, kernel I/O
or competing services on the running consumer. An actual write may stall
both paths indirectly. The next stages are wall-clock paced synthetic runs
with measured callback scheduling, actual isolated ARM64 storage trials
and long operational qualification. The separate
[wall-clock paced stress harness](archive-stress-realtime.md) is now implemented.
No production settings or deployment
changes follow automatically from this result.

## Development run 01

Observed on Linux x86_64, Python 3.12.16, with the default writer budgets.
The matrix completed (30 synthetic sessions, 20 comparisons). A successful
row matched every reference field checked; IQ overflow and writer capacity
are expected terminal cases in this matrix.

| Virtual blocked duration | Synchronous, both profiles | Async quiet | Async busy |
|---:|---|---|---|
| 1 s | Equivalent | Equivalent | Equivalent |
| 5 s | Equivalent | Equivalent | Equivalent |
| 10 s | IQ overflow | Equivalent | Equivalent |
| 30 s | IQ overflow | Equivalent | Writer capacity |
| 60 s | IQ overflow | Equivalent | Writer capacity |

All synchronous overflow cases rejected exactly one 2048-sample callback
after accepting 512 queued blocks, then drained the accepted prefix.
In the quiet 60-second run the async writer peaked at three jobs and
1,771,176 payload bytes. In both busy saturation runs it reached eight
jobs and 1,175,644 bytes, rejecting E000008 at arrival 2772 (29.568 virtual
seconds); all eight accepted jobs were indexed. The metadata/job bound,
not the 32 MiB payload budget, was the limiting factor. IQ queue peak
was one block under the ideal async scheduling policy. No exact
callback-rejected IQ samples were recorded in the async cases; this
does not make the capacity-stopped sessions complete observations.
These are conditional synthetic results, not estimates of actual field
restarts or a reason to increase capacity without memory/latency tests.

Full local suite: 286 tests run, 278 passed, eight skipped, no failures.
The maintainer subsequently supplied a Windows x64/Python 3.11.9 matrix
with matching source SHA-256 hashes, 20 comparisons and ten completed
references. All 12 clean comparison rows reported reference equality;
all eight expected terminal rows reproduced the Linux stop causes.
The busy async rejection was again at arrival 2772 with eight accepted
and indexed jobs. The quiet 60-second run peaked at 1,763,208 payload
bytes (three jobs). The maintainer reported green GitHub Actions. Only
JSON/CSV were supplied for this external check; original arrays were
not independently inspected.
