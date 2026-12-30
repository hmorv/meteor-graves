# Experimental RTL-SDR detector integration (Phase 4)

## Scope and guardrails

Phase 4 connects the tested native RTL transport and FIR conditioning to
the existing recorder. It is intentionally limited to development tests:
the active Airspy station and service remain unchanged. The existing
Airspy path is the default, with no new keys injected into legacy config
or source metadata. The frozen observation/classifier sources and
scientific FFT/candidate implementation are unchanged.

Use a separate configuration derived from
`config.rtlsdr.example.json`, with receiver set to `rtlsdr` and an
explicit library path/USB serial in the `rtl` object. Gain is an exact
supported integer in tenths of a dB (default 280); the optional build
label is user-reported. Omitted effective rate and native queue capacity
default to 192 kS/s and 16 blocks for RTL only. The diagnostic center
frequency is fixed at 143.040 MHz, the native rate at 1.152 MS/s, and the
RF gain is manual. Airspy-specific attenuation/preamp/auto gain choices
are rejected. Analysis bins must be entirely within the validated
±40 kHz FIR passband. Hardware PPM correction remains zero; the existing
DSP frequency-axis correction is distinct and not calibrated by this
test.

Both configuration selection and `--rtl-test` are mandatory. An ordinary live test
requires `--seconds` between 1 and 60 and an output root whose resolved
basename is `rtl-test-data`. Probe-only operation opens and closes
without creating a session; simulation and synchronous write profiling
are disallowed in RTL mode. Both synchronous and experimental asynchronous
NPZ writers are supported. Do not schedule a service or use this path for
a campaign before qualification. The finite limit and separate output
directory are intentional development safeguards, not production support.
A separately opted-in bounded endurance mode is described below; the
ordinary 60-second guard is unchanged.

## Accounting and time

The bridge converts each owned native callback buffer with the continuous
Phase 2 FIR. Each effective block has the native callback's wall and
monotonic arrival stamps corrected by its nominal FIR end-grid offset.
The existing recorder anchors the sample clock to the first block and
advances using effective sample counts; FFT layout remains 16,384 points,
4,096 sample hop, 11.71875 Hz/bin. ADC clock accuracy, USB latency,
undetected losses and physical frequency alignment remain unverified.

An unsupported controller loss count is passed as `None`, never zero.
The recorder permits this only for explicit RTL experimental source
metadata. Detected transport/conditioning errors terminate the segment;
a host wall-minus-monotonic change of at least one second also terminates
the test. No restart, fabricated samples or filtering across an observed
failure. Callback-grid residual and clock offset change are diagnostic
observations only.

In RTL session health, the legacy effective loss counters
`lost_samples`, `controller_reported_lost_samples`,
`internal_discarded_samples`, and
`pending_samples_discarded_at_shutdown` are null where applicable.
`unknown_loss_events` and `gaps` count **observed** incidents only, not
unobservable USB losses. Never interpret zero incidents as proof of
continuity. Queue depth/capacity are in raw callback blocks; native IQ
pair counts are under `queue.native_transport`. Effective
`pending_samples` and `peak_pending_samples` remain null rather than
rounding native sample losses across the FIR phase. Terminal
`rtl_transport_final` and `stop.queue` record accepted, dequeued,
pending, rejected, post-stop unaccepted, and processed native counts
plus effective output counts and conditioning metrics.
Controlled cancellation drains the accepted prefix when there is no
failure; failed streams retain explicit unprocessed native counts.
Unknown driver losses are not estimated from nominal duration.

## Scientific admission

Sessions use version `1.3.0-rtl-dev` (with either writer), directory
suffix `_RTL_TEST`, explicit `experimental_test: true`,
`scientific_admission: false` and non-synthetic metadata. These are
real hardware tests, not simulations and not scientific observations.
`valid` in NPZ still means detector warm-up/initialization, not verified
exposure. Daily/campaign reports, normal station status and scientific
review exclude these sessions; existing classifier/checkpoint version
admission does not accept the test version. Keep them separate from any
campaign root, including when using older report tools.

## First integrated device test

On the isolated WPSD Pi 3 only, copy all runtime modules and
`config.rtlsdr.example.json` from the development branch. Make a separate
local config using the actual compatible library and exact serial;
do not commit the station-local config. The test example uses a
five-second archive period to exercise several writes in a brief run.
No antenna is required; candidate counts have no scientific meaning.
Check USB access and current throttling/voltage state. Do not test during
active undervoltage or extend the run for endurance on this test host.

```sh
cd ~/meteor-graves-validation
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout -s INT -k 10s 60s \
    /usr/bin/python3 -B detector.py --config config.rtl-test.json \
    --rtl-test --seconds 15 --async-writes \
    --out "$HOME/meteor-graves-validation/rtl-test-data"
```

The watchdog bounds a stuck native USB operation. A nonzero exit,
acquisition/writer error or forced process termination is a failed
test. Where a native reader remains active after the stop budget, the
CLI attempts recorder cleanup and logging, then directly exits the
process rather than allowing interpreter finalizers to run with a
potentially active callback. Verify device release before retrying.

After successful exit, inspect the exact new session with
`audit_rtl_test.py PATH_TO_SESSION`. The read-only audit checks the test
marker, terminal transport and writer conservation, null loss semantics,
indexed NPZ/CSV inventories, ZIP CRC, expected complete FFT windows and
nominal sample-grid timing. It reports initialized frames and wall-time
ratios for conditioning and detector separately, not CPU utilization or
scientifically qualified exposure. It never writes to the source files.

## Development validation

Full regression in the pinned Linux x86_64 environment (Python 3.11.18,
NumPy 1.24.4, SciPy 1.10.1, Matplotlib 3.7.5): 417 tests in 47.646 s,
408 passed, nine optional browser tests skipped, zero failures.
All nine new test cases passed, including sync/async finite mock-native
recordings and the read-only audit. The frozen observation.py SHA-256
is unchanged. These results do not certify actual RTL hardware integration.

## Reported integrated Blog V4 tests (28 December 2026)

The maintainer ran two finite 15 s tests on the separate WPSD Raspberry
Pi 3 (ARMhf Bookworm userspace), using the previously described
antenna-free functional test setup. Both used the same local native library and filter
fingerprints as the Phase 3 diagnostic, nominal 1.152 MS/s input and
192 kS/s effective rate, 143.040 MHz center, manual 28.0 dB gain,
five-second archive period and asynchronous writer (8 jobs, 32 MiB).
Only the application raw queue size was changed between trials. These
are reported console and audit results, not independently re-read
observation files.

| Measure | First test: 16 blocks | Second test: 32 blocks |
| --- | ---: | ---: |
| Session | `20261228T163326Z_6a12b8_RTL_TEST` | `20261228T163638Z_1beecb_RTL_TEST` |
| Process exit | 1 (queue overflow) | 0 |
| Native IQ pairs conditioned | 9,568,256 | 17,235,968 |
| Nominal native IQ duration (s) | 8.305778 | 14.961778 |
| Peak queue occupancy | 16/16 | 29/32 |
| Conditioning wall-time / nominal native duration | 0.66460 | 0.65469 |
| Detector wall-time / nominal effective duration (approx.) | 0.43388 | 0.45724 |
| Combined serial processing wall-time / nominal duration (approx.) | 1.09848 | 1.11193 |
| Spectral archives | 2 | 3 |
| Complete FFT frames | 386 | 698 |
| Candidate records | 0 | 0 |
| Clean integrity audit | Not eligible (failed test) | `rtl_test_integrity_ok`, exit 0 |

For the first run, the native transport reported 163 callbacks:
10,682,368 complete IQ pairs received, 10,616,832 accepted,
9,568,256 dequeued/conditioned, 1,048,576 still pending at failure and
65,536 rejected. The acceptance and receipt identities reconcile exactly.
Native read and cancel returned zero and the kernel driver was
reattached. The asynchronous writer accepted, completed and indexed both
spectral jobs, with no pending metadata, error or rejected job; peak
occupancy was one of eight jobs, total write wall time 0.371954 s and
maximum write 0.227271 s. Conditioning took 5.520016 s and detector
processing 3.603735 s. The queue overflow, rather than writer capacity
exhaustion, was the observed terminal failure. These wall-time metrics
cannot uniquely attribute all delay to CPU or storage.

For the second run, the read-only audit reported exactly 2,872,644
conditioned complex samples (14.9616875 nominal seconds), 698 complete
FFT frames, of which 323 initialized frames represented 6.890667 nominal
hop-seconds, and three spectral archives. The audit passed the recorded
native/conditioned count, cancellation, writer, archive CRC and nominal
frame-grid checks; `controller_reported_lost_native_samples` remained
null and `scientific_admission` false. The successful run was finite,
including orderly processing of already accepted pending samples
following cancellation. The queue reached 29/32 blocks (90.625%).
Increasing queue capacity avoided overflow for this short test; it did
not make the processing path sustainably real-time. Historical
throttling indicators were 0x50000 on the test host; the final reading
did not show an active flag. This is not a power-stability certificate.

**Conclusion:** integrated acquisition, conditioning, FFT, archives,
guarded failure and clean-drain audit have been demonstrated
functionally on this isolated Pi 3. The Pi 3 does not have sufficient
measured throughput margin for sustained acquisition in the tested
configuration. Retain both sessions without alteration; do not admit
their nominal initialized-frame time or candidates to scientific rates.
Do not infer unknown USB loss, RF sensitivity, frequency calibration or
true UTC accuracy from the passing audit.

## Reported finite ARM64 Pi 4 tests (30 December 2026)

Following the Ursids acquisition boundary, the maintainer reported three
successful asynchronous finite runs in a separate Pi 4 checkout of
`fcda75d`, with the Diamond X-30 antenna connected and no added LNA
(as subsequently confirmed by the maintainer). The exact Blog V4 USB serial
was `00000002`; another receiver remained separate. The reported driver
build was v2.0.2 (619ac3186ea0ffc092615e1f59f7397e5e6f668c),
with resolved ARM64 library SHA-256
`48466c4aa53e01da591338efec23dca40ba9fe4afd7b3758a76ce1f83d045782`.
The native and effective rates, frequency, gain, filter and five-second
archive period were unchanged from the functional-test configuration.
The native queue capacity was 16 blocks. All values below are reported
console/audit evidence, not an independent read of the source sessions.

| Requested duration (s) | 15 | 30 | 60 |
| --- | ---: | ---: | ---: |
| Session prefix (UTC) | 20261230T003948Z | 20261230T004135Z | 20261230T004209Z |
| Nominal conditioned duration (s) | 15.018573 | 30.037240 | 60.017688 |
| Complete FFT frames | 700 | 1404 | 2810 |
| Spectral archives | 3 | 6 | 12 |
| Candidate records | 0 | 1 | 0 |
| Peak queue occupancy | 1/16 | 1/16 | 1/16 |
| Conditioning wall/nominal ratio | 0.18331 | 0.18568 | 0.18437 |
| Detector wall/nominal ratio | 0.09832 | 0.10366 | 0.10549 |
| Temperature after run (C) | 37.0 | 37.4 | 37.9 |

All three integrity audits passed, controller loss remained unknown and
scientific admission false. The reported throttle flags were 0x0.
The combined processing ratios of about 0.28–0.29 and shallow queues
justify proceeding to a bounded endurance test, but do not establish
long-term throughput or verified ADC continuity.

## Bounded endurance validation (experimental)

An additional explicit `--rtl-endurance-test` permits a duration greater
than 60 and at most 21600 seconds (six hours), only together with `--rtl-test`,
`--async-writes` and an isolated output root named
`rtl-endurance-test-data`. Probe, simulation and synchronous write
profiling are not supported in this mode. The normal 1–60 second guard
remains unchanged. The version and scientific quarantine remain the
same; only endurance sessions add source metadata
`rtl_endurance_test` (schema 1, requested and maximum seconds) and a
health record `rtl_endurance_duration_reached` containing the
monotonic elapsed and requested durations. The audit continues to accept
previous schema-1 metadata declaring the original 1800-second limit,
provided the requested duration respects that recorded limit.
No DSP or RF setting changes.

For the six-hour test, use the same local Pi 4 configuration,
receiver serial, library fingerprint, Diamond X-30 and no added LNA.
Verify exclusive access to that receiver, stopped scientific acquisition,
NTP synchronization, throttling status and sufficient free disk space.
Keep the separate receiver's workload unchanged and do not install a
service. Use a unique output directory and external watchdog:

```sh
cd ~/meteor-graves-rtl-validation
RUN="$HOME/meteor-graves-validation/pi4-rtl-endurance-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$RUN"
set -o pipefail
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout -s INT -k 15s 21720s \
    /usr/bin/python3 -B detector.py \
    --config "$HOME/meteor-graves-validation/config.pi4-rtl-test.json" \
    --rtl-test --rtl-endurance-test --seconds 21600 --async-writes \
    --out "$RUN/rtl-endurance-test-data" 2>&1 | tee "$RUN/console.log"
```

A nonzero exit is a failed trial. On successful exit, audit the exact
new session and retain the output and host health checks. In addition
to the existing integrity checks, the audit requires the duration
marker, a monotonic stop request within two seconds of the target, and
native nominal duration within max(0.5 seconds, 0.1% of the requested
duration) of the target. These are engineering plausibility guards,
not calibrated sample-loss bounds. It also reports archive-sampled
raw queue occupancy, writer peak and maximum write duration, minimum
reported free space, combined processing ratio and host timing
diagnostics. The queue samples are per archive rather than continuous
and are distinct from the native transport's all-run peak.
Review sustained queue behavior, writer accounting, thermal and power
state and throughput margin; a clean audit is not sufficient by itself
to qualify field acquisition.

## Reported 30-minute Pi 4 endurance test (30 December 2026)

The maintainer confirmed the Diamond X-30 was connected for all Pi 4
tests that night, including the 30-minute run. No added LNA was used.
Record this as reported installation evidence; do not rewrite original
session metadata. The 30-minute session
`20261230T010249Z_387a17_RTL_TEST` exited with code 0 and its read-only
audit reported `rtl_test_integrity_ok`.

| Measure | Reported value |
| --- | ---: |
| Monotonic duration limit elapsed (s) | 1800.034590 |
| Native IQ pairs conditioned | 2,073,624,576 |
| Conditioned complex samples | 345,604,078 |
| Native nominal duration (s) | 1800.021333 |
| Difference from requested native duration (s) | +0.021333 |
| Conditioned nominal duration (s) | 1800.021240 |
| Complete / initialized FFT frames | 84,372 / 83,997 |
| Nominal initialized hop-seconds | 1791.936 |
| Spectral archives / candidate records | 360 / 3 |
| Peak raw queue occupancy | 1/16 |
| Archive-sampled queue depth, first / maximum / last | 0 / 0 / 0 |
| Peak writer occupancy | 1/8 |
| Maximum write duration (s) | 0.585509 |
| Conditioning / detector / combined wall-time ratio | 0.187578 / 0.109370 / 0.296947 |
| Maximum host clock offset change (s) | 0.000030279 |
| Maximum callback-grid residual (s) | 0.004516 |
| Minimum reported free space after archive (GiB) | 72.21 |
| Final temperature (C) / throttle flags | 38.4 / 0x0 |

The reported archive and native accounting checks passed. The low
queue occupancy and combined ratio support proceeding to a six-hour
engineering trial with unchanged RF settings. The three candidates
were recorded with an antenna connected; they are not a noise-only
control, confirmed meteor echoes or a sensitivity measurement.
The controller loss count remains unknown, and scientific admission
is false. The source sessions have not been independently re-read.

## Reported six-hour Pi 4 endurance test (30 December 2026)

The maintainer reported a completed six-hour test on commit
`ac516ebf09f785c1cd74ed17e44ce0f3d1969ec8`, continuing the same
antenna-connected Pi 4 configuration (Blog V4 serial `00000002`,
Diamond X-30, no added LNA). The local configuration SHA-256 was
`6089d3333ae01d5b73f53feb67ea22efabb7343dc6ef64c8d7566cab29781d4c`.
The isolated launcher checked the configuration and library fingerprint
before acquisition. Session `20261230T014246Z_183d26_RTL_TEST` reached the
requested duration, the audit returned `rtl_test_integrity_ok`, and the
launcher exited with code 0.

| Measure | Reported value |
| --- | ---: |
| Monotonic duration limit elapsed (s) | 21600.039183 |
| Native IQ pairs conditioned | 24,883,232,768 |
| Conditioned complex samples | 4,147,205,444 |
| Native nominal duration (s) | 21600.028444 |
| Difference from requested native duration (s) | +0.028444 |
| Conditioned nominal duration (s) | 21600.028354 |
| Complete / initialized FFT frames | 1,012,498 / 1,012,123 |
| Nominal initialized hop-seconds | 21591.957333 |
| Spectral archives / candidate records | 4,309 / 201 |
| Peak raw queue occupancy | 1/16 |
| Archive-sampled queue depth, first / maximum / last | 0 / 0 / 0 |
| Peak writer occupancy | 2/8 |
| Maximum write duration (s) | 1.138410 |
| Conditioning / detector / combined wall-time ratio | 0.185183 / 0.108391 / 0.293575 |
| Maximum host clock offset change (s) | 0.000048399 |
| Maximum callback-grid residual (s) | 0.005251 |
| Minimum reported free space after archive (GiB) | 71.60 |

Host telemetry was collected from 01:42:45 UTC before acquisition
through 07:44:21 UTC after acquisition, audit and cleanup.
The maintainer reported 361 periodic host observations: all with
`throttled=0x0` and `NTPSynchronized=yes`. Sampled temperature ranged
from 36.5 to 39.4 C (37.0 C before, 39.4 C after). Minimum sampled
available memory was 3163 MiB (3248 before, 3249 after); swap usage was
zero at both endpoints. These are sampled diagnostics, not continuous
measurements of power, temperature or clock quality.

The configured five-second archive period rounds up to 235 FFT frames
at the nominal hop of 4096/192000 seconds; 1,012,498 complete frames
therefore require 4,309 archives, including the final partial archive.
The reported combined processing ratio is comparable to the prior
30-minute test (0.296947), with low queue occupancy and no observed
capacity exhaustion. This supports a bounded six-hour engineering
endurance pass on this configuration. No longer run is required at
this stage unless subsequent changes or evidence warrant one.

The 201 records remain unclassified candidates. Controller-reported
loss is null, scientific admission is false, and nominal sample-grid
agreement does not certify RF calibration, USB sample continuity or
absolute UTC accuracy. The audit and telemetry are reported console
evidence; the original session files have not been independently
re-examined here. Retain the session, audit, run logs and local
configuration fingerprint as validation evidence, outside campaign
data roots.

## Remaining work

The reported six-hour Pi 4 endurance trial and sampled host telemetry
have passed the engineering review. Retain the 60-second ordinary
guard and explicit test-only admission policy. Scientific admission and
field qualification remain pending.
A growing queue or combined processing ratio at or above one does not
demonstrate sustainable operation even if a finite audit passes.

Calibration against a known frequency reference, RF response/gain
characterization, documented unknown-loss
and exposure policy, admission to reporting and separately authorized
deployment are distinct gates. Do not remove the finite test guard or
merge the RTL and Airspy campaign strata merely because these functional
tests passed.
