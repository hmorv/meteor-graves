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
`python -m tools.audit_rtl_test PATH_TO_SESSION`. The read-only audit checks the test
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

## Offline RF checks (30 December 2026)

These checks complement the bounded endurance evidence. The receiver
and detector settings for the GRAVES tests were unchanged. All RTL
records remain experimental, with scientific admission false.

### Six-hour spectrum and termination control

Exploratory analysis of the exported six-hour diagnostics
(`rtl-six-hour-diagnostics.zip`, SHA-256
`25d0523642de99c3fdd2296d1f27411d9060f61bd2084c54726d652fd47a30c6`)
identified 145 candidates near the nominal center (-97.66 to +19.53 Hz),
44 along a drifting negative-frequency feature (-613.28 to -519.53 Hz),
and 12 near +2.14 kHz associated with a comb-like spectrum (mean spacing
100.78 Hz). An exploratory persistent-context flag was present in 55 of
the 56 off-center candidates and none of the 145 central candidates.
These groups and the context rule were explored on the same dataset;
they do not establish meteor identity or independently validated
classification performance.

A separate sequential 50-ohm termination / Diamond X-30 antenna /
50-ohm termination test used the same Blog V4 (bias tee disabled,
28 dB requested gain), with three nominal 300-second runs:

| Input | Session | Candidates | Median band noise (dBFS/bin) |
| --- | --- | ---: | ---: |
| Termination B1 | `20261230T100911Z_1e886b_RTL_TEST` | 0 | -92.69 |
| Antenna A | `20261230T104730Z_e08718_RTL_TEST` | 4 | -90.64 |
| Termination B2 | `20261230T105444Z_5581ab_RTL_TEST` | 0 | -92.69 |

The noise statistic is the median of four complete UTC minute-bin
medians per run, not a calibrated noise figure. The antenna run was
+2.05 dB relative to the mean of the termination runs; its four candidate
peaks were at -39.06 or -50.78 Hz. All three audits passed. There was a
substantial non-observing interval between B1 and A. The six-hour comb
was not reproduced in the control. This supports an input-dependent
difference in this short experiment, not a false-positive rate,
absolute sensitivity measurement, or exclusion of internal or local RF
interference. Preserve `rtl-rf-comparison-results.zip` (SHA-256
`38463ea69df952bc9d7b93193869eeb156907dbe21a2298b29bdd1d0ead80550`)
outside scientific data roots.

### Relative receiver frequency comparison

The receivers were alternately connected to the same Diamond X-30,
without an additional LNA, and tuned to 117.690 MHz to receive the
Palma-Son Sant Joan DVOR/DME JOA, nominally 117.700 MHz
([ENAIRE AIP ENR 4.1](https://aip.enaire.es/AIP/contenido_AIP/ENR/LE_ENR_4_1_en.html)).
The independent receive-only probe used the existing native receiver
adapters on `ac516ebf09f785c1cd74ed17e44ce0f3d1969ec8`, not the GRAVES
recorder. Each measurement used 30 nominal seconds of warmup and 60
nominal seconds of measurement at 192 kS/s: 87 complete non-overlapping
Hann-windowed FFTs of length 131072 (1.46484375 Hz nominal bin spacing;
59.392 nominal seconds analyzed). Peak estimates used local
log-parabolic interpolation. The raw spectrum axis was not corrected.

| Run | Start UTC | Median offset from nominal (Hz) | P10-P90 width (Hz) | Peak over own band median (dB) |
| --- | --- | ---: | ---: | ---: |
| RTL R1 | 11:11:38 | -294.987 | 2.297 | 39.52 |
| Airspy A | 11:35:54 | -525.230 | 2.516 | 47.62 |
| RTL R2 | 12:34:49 | -296.360 | 2.116 | 39.87 |

The preserved spectral and tracking CSVs reproduce the JSON summaries.
In all runs, two sidebands were within 0.10 Hz of +/-30 Hz relative
to the dominant carrier, and a second pair was near +/-1024 Hz.
These common features support identification of the same received
signal across receivers; no particular origin is asserted for the
outer pair. The R2-R1 median difference was -1.373 Hz. The equal-weight
mean RTL offset was -295.673 Hz; RTL minus Airspy was +229.557 Hz,
or +1.950 ppm relative to the nominal 117.700 MHz frequency.
The first-to-last 10-second median decreased by 2.18-2.59 Hz across
the runs (linear slopes approximately -0.043 to -0.053 Hz/s).
A longer, fixed warmup and repeat measurements should therefore be
used if tighter stability is required.

The runs were sequential, not simultaneous: approximately 23 and 57
minutes elapsed between each previous run's end and the next start.
The maintainer reported an intervening Pi reboot before the Airspy
run. The two RTL runs used the same station configuration and
library SHA-256, with zero RTL driver frequency correction and
28 dB requested gain; Airspy had firmware R6.0.0-CD and library
1.6.8. No Airspy controller drops were reported; RTL controller
loss remains unavailable. The Airspy control acknowledgements and
different receiver gain structures do not establish comparable RF
sensitivity. The higher Airspy contrast is not a calibrated SNR gain.

The source bundle `rf-frequency-comparison-20261230T111137Z.zip`
(SHA-256
`098e93ac29056bce289ebcf6a7a45f5bae03c1109eb1f218cf911d6543944806`)
contains the three sets of CSV/JSON products and the probe source.
Its ZIP CRCs, array lengths, nominal frequency spacing, reported
quantiles and script fingerprints were checked offline. The earlier
R1 probe SHA-256
`9c214635a675ede8fac0716e666dc29a64abb8afa5df50293efeb2aa933030e8`
is recovered exactly by reversing the Airspy-only configuration
default merge in the included revision (SHA-256
`4a5ff9dc484ac2f1b891f9281f6539708921f54e3694a530915193476f7afc96`
for A/R2); the spectral algorithm and RTL path were unchanged.
This is processed spectral evidence, not a preserved calibrated IQ
reference recording.

A strictly proportional differential offset would predict about
+279 Hz (RTL minus Airspy) at 143.050 MHz. This is of similar
magnitude to the roughly +328 Hz difference between the historical
GRAVES candidate modes (-39 versus -367 Hz), but the historical
records were not simultaneous, and a single-frequency comparison
does not establish proportionality or the origin of those modes.
The comparison supports an instrumental contribution hypothesis,
not correction of historical data or a measured GRAVES calibration.
No PPM or detector frequency-axis correction is authorized by this
test. Repeat at a suitable reference near the observation band if
available; retain the raw nominal frequency axes and separate
receiver strata.

## Segmented 24-hour Pi 4 pilot (30–31 December 2026)

The maintainer ran the antenna-connected external engineering launcher
`run_rtl_campaign_pilot.py` with `--segments 4 --segment-seconds 21600
--confirm-antenna`, without deploying a service or changing the validated
recorder settings. Each six-hour segment closed and passed its audit
before the next was started. The launcher SHA-256 was
`dc4c379a0ad4e3a60d2259b935f037ceac94b5f11bedb9e6e0af3a8a0c833c9d`.
The detector commit was `ac516ebf09f785c1cd74ed17e44ce0f3d1969ec8`;
local config SHA-256 was
`6089d3333ae01d5b73f53feb67ea22efabb7343dc6ef64c8d7566cab29781d4c`.
All four session metadata files agree except for creation UTC, including
Blog V4 serial 00000002, library fingerprint
`48466c4aa53e01da591338efec23dca40ba9fe4afd7b3758a76ce1f83d045782`,
28 dB requested/readback gain, zero driver PPM correction, nominal 1.152 MS/s
input and 192 kS/s conditioned grid. The session labels remain TEST.

| Segment | Host acquisition start UTC | Candidate records | Combined processing ratio | Host gap before (s) |
| --- | --- | ---: | ---: | ---: |
| 1 | 2026-12-30 13:17:34 | 98 | 0.294920 | — |
| 2 | 2026-12-30 19:18:36 | 167 | 0.291260 | 60.830 |
| 3 | 2026-12-31 01:19:38 | 154 | 0.293174 | 61.294 |
| 4 | 2026-12-31 07:20:38 | 161 | 0.290084 | 59.986 |

The launcher completed at 2026-12-31 13:21:37 UTC. The four audits
report 86,400.113 nominal conditioned seconds, 86,367.829 nominal
initialized-frame seconds and 182.110 s of inter-session host gaps.
The latter include shutdown/audit/restart transitions; the initialized
fraction of the first-start to last-stop host span is 99.750%, not a
verified scientific exposure fraction. Each segment contains 4,309
spectral archives and 1,012,498 frames (1,012,123 initialized).
The exported health counts, event archive IDs, CSV rows and audits agree:
17,236 spectral archives, 4,049,992 frames and 580 event records.
All 17,816 writer jobs were completed and indexed, with no reported
failures, cancellations or capacity rejections. Native accepted/dequeued/
conditioned input counts agree per segment, with no reported rejected
native samples, queue residue or detector gaps. Each terminal transport
record accounts separately for 65,536 post-stop unaccepted samples.
Controller-reported sample loss remains null, not zero.

All 2,883 host-monitor observations (2,863 periodic acquisition samples
and 20 phase snapshots) reported `throttled=0x0`, NTP synchronized and
the scientific service inactive. Sampled temperatures ranged from 37.9
to 43.3 C; minimum available memory was 3,157.7 MiB and minimum free
space 69.087 GiB. Maximum native queue peak was 1/16, writer peak 2/8,
and maximum write time 2.290 s. Maximum observed host-clock offset
change was 1.600 ms and callback-grid residual 7.423 ms; these are
host-side diagnostics, not calibrated timing or ADC continuity.

An exploratory split of CSV apparent peak frequencies at -100 to +20 Hz
(inclusive, based on the earlier central feature) yielded 92, 63, 151
and 154 records per segment, respectively: 460/580 in the central band.
Of the 97 event starts during 19:00–20:00 UTC on 30 December, 93 were
outside that band, including consecutive 120-second limit records
near +1.5 kHz and subsequent activity near +1.1–1.3 kHz. All 13
`long_limit`, five `review_long` and one `interrupted` records in
the pilot were outside the exploratory central band. This concentration
and event splitting merit spectral-context and local-transmission
review; they do not establish the RF origin. Do not equate event counts
or central-band membership with meteors, independent events or shower
activity. No tuning or filtering change is justified by this split.

Evidence: `rtl-campaign-pilot-20261230T131731Z-evidence.zip` (SHA-256
`f0b473aba8110ceafc281727ad55363d528f974dd48ff90daeed909bfc93c80d`).
Its 33 exported files passed ZIP CRC checks; the audit, metadata,
host-monitor, health and event ledgers were compared offline. Original
NPZ payloads are not included, so the Pi integrity audits were not
independently rerun. Preserve the full original pilot outside scientific
data roots. This passes segmented 24-hour engineering validation for
the tested configuration, not scientific admission or field deployment.

## Remaining work

The six-hour and segmented 24-hour Pi 4 trials have passed engineering
review for the tested configuration. Additional endurance testing is
not required before campaign planning unless configuration or evidence
changes. Retain the 60-second ordinary guard, six-hour segment limit
and explicit test-only admission policy. Scientific admission and
field qualification remain pending.
A growing queue or combined processing ratio at or above one does not
demonstrate sustainable operation even if a finite audit passes.

Traceable or otherwise independently justified frequency calibration
near the observation band, RF response/gain characterization, documented unknown-loss
and exposure policy, admission to reporting and separately authorized
deployment are distinct gates. Do not remove the finite test guard or
merge the RTL and Airspy campaign strata merely because these functional
tests passed.
