# Wall-clock paced synthetic archive stress

This is a development-only, hardware-free harness for the existing sync
and experimental async detector. It reuses the synthetic signal and
reference comparison from [deterministic stress](archive-stress.md), but
runs the Python Airspy callback in a separate producer thread on a
monotonic performance-counter absolute-deadline schedule of 2048 samples every 10.6667 ms.
The main thread consumes the IQ queue independently. No native SDR,
station config, observation files or systemd services are accessed.

## First desktop run

Use an isolated, new directory. A short run (one profile, 1 and 10 seconds)
takes approximately 2–3 minutes at wall-clock speed, plus compression and
cleanup. Do not run competing heavy tasks during this qualification.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_stress_archive_realtime -v
.\.venv\Scripts\python.exe -m tools.stress_archive_realtime `
    --output-dir C:\meteor-graves-validation\archive-realtime-run02 `
    --seconds 1 10 --profiles quiet `
    --writer-max-jobs 8 --writer-max-mib 32
```

For longer tests use a **different** output directory and
`--seconds 30 60 --profiles quiet busy` (roughly 15–20 minutes). Limits
are provisional; use 8 jobs and 32 MiB for comparability. The harness
refuses an existing output directory. It does not read local configuration;
the synthetic free-space floor is zero. Keep adequate free disk space.

## Experimental design

For each profile and requested duration there are five sessions: one
fast synchronous reference, and paced no-stall control and paced injected
stall in **each** writer mode. Every session uses the fixed seed, same
sample clock and same forced flush after the 938-block prelude. Healthy
arms receive the same number of blocks (prelude + floor(duration *
192000 / 2048) + 188 recovery blocks). Subsequent file boundaries and
all scientific settings are the existing detector defaults.

The controlled intervention sleeps for the requested wall duration
inside the first spectral NPZ publication call. The actual NPZ write
then uses the normal writer. Only the producer thread generates callbacks;
the consumer is never artificially synchronized to the producer. During
the async stall, normal DSP, copying, queue pressure and metadata
processing compete for CPU. Unlike the virtual test, arrivals continue
while the consumer is processing or writing.

A synchronous IQ overflow stops the producer and the consumer drains the
accepted prefix, even if the barrier has not yet finished. Async writer
capacity rejection stops the producer as soon as the consumer observes it.
A concurrently queued IQ suffix may be reported as discarded on shutdown.
A sample count delivered to feed is not proof every sample was processed
if a feed raises. Pending discarded samples, rejected callback samples
and unpersisted archive work remain separate.

Every completed arm is compared to the fast reference (CSV, NPZ inventory,
all arrays and scientific archive health fields). The control is not a
substitute for the fast reference. An error arm has no equivalence claim.
Final writer conservation, bounded peaks, published/indexed inventories,
and IQ accounting are checked. Expected capacity errors are reported as
outcomes, not raised as harness crashes. Unexpected exceptions abort the
matrix and leave synthetic artifacts for investigation.

## Timing quality and result schema

The revised producer uses `time.perf_counter_ns()` consistently for deadlines,
callback return, gate interval, feed and elapsed measurements, with bounded
`time.sleep()` waits instead of `Event.wait()` and no busy spinning. Cancellation
is checked between sleeps (at most 50 ms, normally one block interval).
The schema 2 JSON records declared clock resolution, implementation and
a small observed clock-step probe. These diagnose measurement resolution,
not scheduler accuracy. Late blocks are offered immediately,
without discarding scheduled blocks solely because of timing delay. This
can cause bursts; the result records the deadline-to-callback-return
lateness, including generation and queue copy. The provisional quality
gate is p99 lateness at most one block period and maximum lateness at most
two periods. This is a declared engineering tolerance, not a radio
receiver specification. A failed gate does not erase the observed result
or imply a detector defect. Rerun on a less loaded machine.

The injection coverage gate requires the actual gate start within two
block periods of the scheduled prelude boundary, actual duration at
least the requested duration, and either a terminal event after gate
start or enough callback completions inside the gate (within three
blocks of the target, with arrivals continuing until gate end).
`comparison_valid` requires the paired no-stall control to match the
reference and pass pacing, the trial to pass pacing, and the trial
injection to pass coverage. A valid comparison can include an expected
observed overflow; it is not a successful acquisition.

`summary.csv` contains both controls and injected trials; `results.json`
contains the full terminal health records, source SHA-256 hashes, settings,
timing-quality data and fast reference sessions. Controls have stall
seconds zero and an explicit equivalent horizon. Results include actual
gate duration, callbacks returning during the gate, deadline lateness
percentiles/max, feed/forced-flush duration percentiles, IQ queue and
writer peaks, total process CPU time, mean CPU percentage (100% equals
one core), and process-lifetime peak RSS/working set if available.
RSS is cumulative across cases in a single process; it cannot be used to
rank individual cases' memory peaks. Worker owned-array bytes remain
a separate per-case measure. The actual injection timestamps are
monotonic and separate from synthetic science time.

## Limits

Sleep models a long publication call but not a real kernel I/O stall,
device saturation, USB behavior, or compression that holds the GIL.
Actual I/O could delay the producer and consumer together. Native-driver
callback timing and overnight Pi operation remain untested. The suite
does not impose a real-time quality threshold on CI scheduler timing:
unit tests exercise schedule/coverage logic and a short producer count
test; the manual paced matrix is separate. No detector, classifier,
production config or service changes are made. Never run this load test
on the production campaign Pi. Hardware qualification requires a separate
receiver/host or a planned post-campaign isolated test.

## Local development observations

Linux x86_64, Python 3.12.16. An initial quiet 10-second development
trial reproduced the sync overflow (512-block peak, callback 513 rejected)
and the async trial completed all 937 arrivals inside the gate with
reference-equivalent artifacts. Both async control and trial failed the
pacing tolerance, however. This trial was exploratory while the harness
was being finalized, not qualification of the delivered revision.

A subsequent quiet one-second matrix with the final harness completed all
four paced arms and the fast reference. Both no-stall controls passed
the pacing gate; all completed arms matched the reference. The sync
injected run passed pacing and gate coverage (99-block IQ peak). The
async injected run matched the scientific reference and passed gate
coverage (three-block IQ peak), but maximum callback lateness was 27.34 ms,
above the declared 21.33 ms threshold. The async timing comparison is
therefore not valid. These are development host observations, not
evidence of a real storage stall or Raspberry Pi qualification. Retain the
pacing criterion and repeat on the maintainer's isolated desktop.


## Windows run 01 and clock correction

The supplied Windows x64/Python 3.11.9 schema 1 results reproduced the
reference equivalence for all seven healthy paced arms. The sync 10-second
trial overflowed at 512 queued blocks, rejected 2048 IQ samples and drained
its accepted prefix. The async 10-second trial processed 937 callbacks
inside the gate with IQ peak two, writer peak two and all three accepted
NPZ jobs indexed. There was no reported IQ discard or pending metadata.
These observations confirm the expected functional behavior, not a
qualified real-time comparison.

All eight paced arms, including the four no-stall controls, failed the
pacing criterion. The clock output exhibited repeated 7.666667 ms median
lateness, 15–16 ms steps and zero feed-duration p99 in several cases.
This is consistent with coarse measurement/wakeup resolution; the saved
summary alone cannot separate clock quantization from actual scheduler
latency. The harness therefore now uses the performance counter and
bounded sleeps described above. No detector timing or acquisition
settings changed. The original timing threshold remains unchanged.
The corrected schema 2 run must be repeated on Windows; schema 1 results
remain historical evidence only. Do not mix their latency percentiles.
Only JSON/CSV were supplied; raw NPZ equivalence was reported by the
harness, not independently rechecked from the source archives.

The corrected schema 2 one-second quiet smoke matrix on Linux x86_64
(Python 3.12.16) completed all four paced arms with reference equality.
The injected async arm passed its own pacing and gate coverage
(1.82 ms p99, 4.78 ms maximum, IQ peak one), but its no-stall control
missed the maximum lateness threshold by about 0.08 ms. Thus its paired
comparison remains invalid. The synchronous pair passed. The clock
probe reported nominal 1 ns resolution and a 120 ns minimum observed
positive step. The final unit suite ran 293 tests, 285 passed and eight
skipped. Repeat on Windows before assessing platform timing.

## Windows run 02 — corrected clock

The maintainer supplied the complete schema 2 JSON/CSV result matrix on
Windows x64, Python 3.11.9, with profiles quiet and requested stalls
of one and ten seconds, 192 kS/s, 2048 samples/block, 512 IQ blocks and
writer limits of eight jobs and 32 MiB. All five reported source hashes
matched the delivered code. Both fast references and the four paced
no-stall controls completed. All eight paced arms passed the original
pacing criterion; all four injected comparisons passed control and gate
coverage checks. Seven completed arms reported reference-equivalent
scientific outputs. The eighth was the expected synchronous IQ overflow.

| Requested stall | Mode | IQ peak blocks | Writer peak jobs | Callback-rejected IQ samples | Pacing p99 / max (ms) | Outcome |
|---:|---|---:|---:|---:|---:|---|
| 1 s | sync | 97 | — | 0 | 0.811 / 1.511 | Equivalent |
| 1 s | async | 1 | 1 | 0 | 0.781 / 0.863 | Equivalent |
| 10 s | sync | 512 | — | 2048 | 0.774 / 0.867 | Expected IQ overflow |
| 10 s | async | 1 | 2 | 0 | 0.769 / 0.844 | Equivalent |

The ten-second async arm returned 937 callbacks during the actual
10.000370-second gate and indexed all three accepted archive jobs;
peak owned payload was 521,632 bytes. The synchronous arm rejected
callback 513 during its 10.000445-second gate, then drained its accepted
prefix. No async arm left pending writer work or reported IQ discard.
The clock probe reported QueryPerformanceCounter, nominal resolution
100 ns and observed minimum positive step 100 ns, with zero repeated
reads. The worst lateness across all paced arms was 1.511 ms.

The original NPZ arrays were not supplied for independent reinspection;
equivalence is the result reported by the harness. This validates the
specified short quiet-profile desktop experiment, not actual storage
stalls, high-activity paced saturation, ARM64 or long-term receiver
operation. Retain the same timing gates and budgets for the next
30/60-second quiet and busy paced tests. No production setting changes
or release follow from this result.

## Windows run 03 — extended paced stress

The supplied schema 2 Windows x64/Python 3.11.9 matrix used the same five
source hashes, clock, 192 kS/s, 2048-sample blocks and writer limits as
run 02, and covers both quiet and busy profiles at 30 and 60 seconds.
All four fast references and eight paced controls completed. All 16
paced arms passed pacing; all eight injected comparisons passed control
and gate coverage. Ten complete arms reported reference equivalence.
The remaining six were the expected four synchronous IQ overflows and
two async archive-capacity stops.

| Profile | Blocked duration | Sync peak IQ / result | Async peak IQ / jobs | Async result |
|---|---:|---|---|---|
| Quiet | 30 s | 512 / overflow | 1 / 3 | Equivalent |
| Quiet | 60 s | 512 / overflow | 1 / 4 | Equivalent |
| Busy | 30 s | 512 / overflow | 1 / 8 | Controlled capacity stop |
| Busy | 60 s | 512 / overflow | 1 / 8 | Controlled capacity stop |

Each synchronous failure rejected exactly 2048 callback samples and
drained all accepted blocks. The quiet async runs completed with all
2812 and 5625 callbacks respectively returned inside the gate, no IQ
discard, and four/five accepted and indexed archive jobs. Peak owned
payload was 1,763,208 and 3,004,784 bytes respectively. In both busy async
runs, the metadata acknowledgement limit rejected E000008.npz (119
event frames) after 2772 callbacks returned during the gate. All eight
accepted jobs (seven events and one spectrum) were published and indexed,
no writer failure or cancellation, no pending metadata/bytes and no
callback or shutdown IQ discard. The stop record separately reports
1386 buffered spectral frames and 119 buffered event frames, which
must not be treated as independent IQ loss counts or as a complete
observation. Peak payload was 1,170,448 bytes, far below the 32 MiB
limit: metadata/job capacity, not payload memory, caused the stop.

The quiet and busy paced tests reproduced the previously observed
deterministic outcomes with valid scheduling. The maximum measured
lateness over all arms was 10.789 ms (busy sync control); the original
threshold applied unchanged. JSON/CSV consistency, code hashes and
reported conservation were verified; raw NPZ files were not provided
for independent array inspection. Together with run 02 this completes
the planned desktop duration/profile matrix for this configuration.
It demonstrates bounded behavior under the specified synthetic
publication sleeps, not immunity to real storage or receiver failure.
Keep the budgets unchanged pending sustained operational qualification.
The maintainer subsequently completed short isolated ARM64 checks during
planned maintenance; see the [deployment record](async-deployment-20261223.md).
Do not run stress tests concurrently with active campaign acquisition.
