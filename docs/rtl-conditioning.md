# Experimental RTL-SDR conditioning

## Scope and rationale

Phase 2 implements a standalone, hardware-independent stage for the proposed
RTL-SDR Blog V4 receiver. It does not change `detector.py`, use an SDR device,
or admit RTL-SDR sessions to scientific reporting. The Airspy path remains
the default. The eventual backend must verify the actual input sample rate
and apply the appropriate timestamp and loss-accounting contract before
passing samples to the recorder.

## Fixed DSP design

| Parameter | Value |
| --- | --- |
| Native nominal complex rate | 1,152,000 samples/s |
| Effective complex rate | 192,000 samples/s |
| Integer decimation | 6 |
| Native interleaving | Unsigned 8-bit I, Q |
| Complex normalization | (code - 127.5) / 128 per component |
| Output dtype | complex64 |
| Filter | 109-tap, symmetric Kaiser-window FIR |
| Design cutoff | 68 kHz |
| Passband | ±40 kHz |
| Stopband | From ±96 kHz |
| Coefficient identity | rtl-1152k-192k-fir-v1 |
| Linear-phase group delay | 54 native samples = 9 effective samples = 46.875 µs |

The coefficients were generated once with SciPy 1.10.1 using
`firwin(109, 68000, fs=1152000, window=("kaiser", 7.85726))` and rounded to
float32. The source stores the coefficients rather than redesigning them
at runtime. The QA limits, evaluated on a dense frequency grid, are
absolute passband deviation below 0.01 dB and stopband magnitude below
−75 dB. These are digital filter tests, not measurements of the analog
receiver's selectivity or calibrated gain. The passband covers the
existing nominal +10 kHz tuning offset and ±2.5 kHz analysis band;
a future adapter must reject configurations outside the validated band.
No frequency translation or automatic gain correction is performed here.

The stream is processed by polyphase FIR decimation with retained real input
history and global decimation phase. Arbitrary complete-IQ block boundaries
must produce the same output as an uninterrupted block. No zero-padding
is used to synthesize startup or shutdown samples. The first valid causal
output is at native index 108 and represents input center index 54.
Subsequent centers advance by six. For an uninterrupted N-sample capture,
the output count is max(0, floor((N - 1 - 108)/6) + 1).

The raw input end index and first output center index are retained in each
conditioned block. For a block with K outputs and first center C, its
effective exclusive end is C + 6K on the native sample grid. Subtract the
raw exclusive end index and divide by the nominal rate to obtain the
offset to add to a raw block-end timestamp. Its value depends on the
decimation phase. This compensates the digital filter/sample-grid delay
only: USB latency, ADC clock error and wall-clock accuracy are not inferred.
Reset the conditioning history at a segment boundary; do not filter across
known or unknown acquisition discontinuities.

## Standalone validation

```sh
python -m unittest -v tests.test_rtl_conditioning
python -m tools.validate_rtl_iq path/to/capture.iq --expected-sha256 HASH
```

The replay utility reads and hashes the original file, reports source bytes,
raw and conditioned sample counts, sample center indices, normalized RMS,
rail-code fraction, elapsed processing time and coefficient provenance.
It does not produce observation archives or modify the source. It rejects
incomplete I/Q pairs, hash mismatches and detected changes to the source
while reading. It is an offline processing test, not a live real-time
benchmark. Rail-code fraction is a diagnostic, not a calibrated clipping
measurement.

Development validation on Linux x86_64 (Python 3.11.18, NumPy 1.24.4,
SciPy 1.10.1 and Matplotlib 3.7.5): eight new tests passed; the full unittest
discovery ran 390 tests in 45.119 s, with 381 passes, nine optional browser
skips and zero failures.

Automated tests use deterministic tones, broadband synthetic input,
out-of-band aliasing signals and synthetic raw byte files. They cover
conversion scale, coefficient response, filter delay, chunk boundaries,
reset and digest validation. A two-second hardware capture with 2,304,000
native complex samples (4,608,000 bytes) should yield 383,982 conditioned
complex samples, with first center 54 and last center 2,303,940.
The 18 fewer samples relative to the nominal 384,000 are due to the
full-support/no-padding policy, not reported lost USB samples.

## Reported preliminary USB checks (28 December 2026)

A separate Raspberry Pi 3 Model B running WPSD (32-bit Debian Bookworm
userspace) was used for short functional checks. The local Osmocom RTL-SDR
build was tag v2.0.2, commit
`619ac3186ea0ffc092615e1f59f7397e5e6f668c`.
The maintainer's console output identified a Blog V4 with an R828D tuner.
A 20 s `rtl_test` run at 1.152 MS/s reported zero minimum lost samples per
million; that diagnostic is not proof of loss-free acquisition. A separate
finite `rtl_sdr` capture at 143.040 MHz, nominal 1.152 MS/s and requested
28.0 dB gain produced exactly 4,608,000 bytes, with reported SHA-256
`746b2a9c8018a98fd7c8319db8a92348183572fc7d217a285f786bdd89d404e2`.
The capture was a functional test without an antenna, not meteor
observation data. Undervoltage warnings were reported when the
receiver was connected. The host therefore remains unsuitable for
hardware endurance qualification until the power issue is resolved.
No changes were made to the active campaign station.

## Reported ARMhf replay validation (28 December 2026)

The maintainer ran the phase 2 tests on the WPSD Pi 3 using system Python
3.11 after installing the NumPy and SciPy packages. All eight tests passed
in 1.748 s. The real capture replay matched the previously recorded
SHA-256 and exact expected sample counts: 2,304,000 native pairs,
383,982 conditioned complex samples, center indices 54 through 2,303,940.
The filter SHA-256 (little-endian float32) was
`50353f794876829941583a97f731a6119a1d1663bd39284b09fe6c91ca6a8403`.
Reported ADC rail-code fraction was 0.0, conditioned normalized RMS was
0.002374955743701205, and offline processing took 1.572679485 s
(approximately 78.6% of the two-second nominal native duration).
This wall-time measure includes replay diagnostics; it is not CPU
utilization, sustained live throughput or scientific performance.

## Remaining integration gates

- Real hardware verification of native rate, tuning, serial, gain,
  asynchronous callbacks and guarded shutdown using the Phase 3 diagnostic.
- Recorder-level timestamp anchoring, discontinuity handling and explicit
  unknown-loss semantics before accepting any RTL-derived observation.
- Sustained live processing and power validation on the intended host.
- RF characterization, frequency correction and comparison with Airspy;
  do not infer receiver equivalence from numerical FIR tests.
