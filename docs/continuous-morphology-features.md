# Experimental continuous-spectrum morphology features (phase 1a)

**Status:** measurements only, version 0.1.0, hardware-free tests. This is
not a new classifier version. `classify.py`, `classify_context.py`, the
combined rules, frozen v0.2/v0.3 and their validation artifacts remain
unchanged. No event rejection, re-detection, physical confirmation,
shower assignment, dashboard integration or acquisition change.

## Motivation

The existing tools already measure local event morphology, decay,
continuous near-frequency persistence and longer drifting tracks.
`diagnose_spectrum.py` measures a contiguous strong component around a
local seed; v0.3 changes only the width gate. The new complementary
measurements address simultaneous persistent spectral bands and transients
superimposed on a variable background. A recurrent frequency or presence
of an interfering signal does not by itself establish the origin of an
individual finite transient. Absolute Doppler and UTC are identities and
coordinates here, not decision features.

## Desktop usage

Use a stable, separate copy of a closed (or documented interrupted)
session. Do not execute on the active campaign Pi. Preserve the originals
and their checksums. The `--closed-copy` argument is an explicit assumption,
not proof of closure or scientific campaign admission. The same source
format versions as the existing context tool are supported. Synthetic
and `_TEST` sessions require `--allow-simulation`.

```bash
python morphology_features.py --session copied-sessions/SESSION_ID --closed-copy --output-dir analysis/SESSION_ID-features01
```

For an initial development sample, add `--event-id E000001 --event-id
E000002` (replace the IDs with actual candidates). Selection uses original
IDs, not labels. An absent, duplicate or unknown requested ID is an error.
There is no selection by frequency, intensity, review label or time of day.
A fresh output directory outside the source session is mandatory.

## Window, alignment and quality

- Reuse the bounded NPZ reader and spectral/time-axis validation from
  `classify.py` and `classify_context.py`; do not change their behavior.
- Anchor the frame grid on original event start plus half the stored hop.
  The event frame count is rounded from its timestamp duration; allow at
  most min(2 ms, hop/4) disagreement. Use half-open expected grid windows.
- Use floor(15 s / hop) expected context frames separately before and after
  the event, excluding a guard of ceil(0.25 s / hop) frames on each side.
  The guard reduces immediate onset/tail leakage into the context baseline;
  it is not an assertion that the signal has ended after 0.25 s.
- Within each region, accept only valid frames in the event segment,
  without a stored broadband flag and with fewer than 20% bins at or above
  8 dB over archived global noise. Overlapping slots, incompatible axes
  or unaligned timestamps withhold all measurements. Missing frames are
  counted in the expected denominator, not replaced with zeros or
  interpolated. No temporal trajectory is fitted across a gap.
- All event frames and at least 95% of expected frames on **each** context
  side must be clean. Flagged original events and peak bins off grid or
  without the full +/-2-bin neighborhood are not evaluable. The gate is
  intentionally strict and applies to all measurements this increment.
  Missing/invalid data are not interpreted as absence of interference.
- The entire spectral inventory is indexed, using bounded reads and
  archive time-axis headers; a malformed header aborts because its unknown
  time bounds could affect any window. A malformed selected archive also
  aborts. Missing context or empty spectra yield explicit per-event status.
  No timestamp reconstruction, session repair or inference of clock
  accuracy is attempted; source admission for scientific rates is separate.

## Numerical definitions

R(t,f) = archived quantized bin power / 10 - archived `noise_dbfs`
(in dB). This is not the original adaptive per-bin SNR. The reference
B(f) = max(median of pre-side R, median of post-side R), evaluated per bin
on clean frames, and C(t,f) = R(t,f) - B(f). Taking the larger side median
is conservative when background differs before and after the event. It can
also suppress genuine sustained echoes. The 8 dB R and 6 dB C thresholds
are provisional descriptive cutoffs, not validated acceptance rules.

| Feature(s) | Meaning |
|---|---|
| `*_clean_frames`, `*_coverage` | Accepted frames and fraction of expected frames for each region |
| `pre_near_occupancy`, `post_near_occupancy` | Fraction of clean context frames with any near-peak bin R >= 8 dB |
| `shared_near_bin_fraction` | Largest near-peak value of min(pre, post) per-bin strong occupancy |
| `shared_persistent_band_count` | Adjacent runs of bins for which both side occupancies are >= 0.60, across the archived band; adjacent FFT bins count as one band |
| `persistent_band_spacing_median_hz`, `persistent_band_spacing_mad_hz` | Median and median absolute deviation of adjacent band-center spacings (at least three bands); center is the bin of maximal shared occupancy, ties select the lower bin |
| `pre_multiband_occupancy`, `post_multiband_occupancy` | Fraction of clean context frames with at least two of the shared bands simultaneously strong (requires two identified bands) |
| `event_near_excess_peak_db`, `event_near_excess_occupancy` | Peak and strong occupancy of per-frame maximum R in +/-2 bins around original recorded peak |
| `event_near_contrast_peak_db`, `event_near_contrast_occupancy` | Peak and fraction of event frames for which the maximum C in the same near band is >= 6 dB |
| `event_near_contrast_median_db`, `event_near_contrast_iqr_db` | Median and interquartile range of per-frame near-band maximum C |
| `event_near_contrast_first_quarter_db`, `event_near_contrast_last_quarter_db` | Median of that series for the first/last floor(N/4) frames; requires at least four event frames |

A band-count or nearly regular spacing is **not** by itself a comb or
carrier identification. Quantized FFT leakage can broaden or merge bands.
Near-band C can expose new emission superimposed on a persistent tone,
but cannot identify its source. Nearby candidates may contaminate the
median; none are silently removed. The near-peak maximum is not a
coherent Doppler ridge. Intensity quartiles are not a physical decay
constant or proof of a rectangular pulse. Long events, sweeping signals,
fragmentation and mixed-source emissions require further descriptors and
review. Unavailable measurements are empty CSV fields, not numeric zero.

## Outputs, provenance and limits

`morphology_features.csv` contains one row per selected original candidate
(session ID + candidate ID, in UTC order), coverage/status, contributing
window archive paths and measurements. It contains no suggestion or manual
label. `feature_status=ok` means only that the data passed the above
quality gate. `manifest.json` records exact numerical parameters, versions,
source CSV/metadata and continuous archive SHA-256, code hashes, selection,
status counts and output digest. The manifest is written last; verify the
CSV digest before accepting any run. The two-entry archive cache bounds
repeated decompression; each file and expanded NPZ is limited to 64 MiB,
and the aligned float32 window to 64 MiB and 20,000 frames. Temporary
arrays add memory overhead. The header pass hashes the full archive
inventory (including unselected windows), so selected-ID mode still scans
all continuous archive files. The archive index is in memory; no throughput
claim or Pi resource validation is made.

Selected archive bytes are checked against the indexed SHA-256 on loading,
metadata and event bytes are reread, and the final filename inventory and
file size/mtime/inode signatures are checked. This detects ordinary changes,
not adversarial mutation with preserved metadata, nor does it transactionally
snapshot an active session. Use only a stable copy.

## Validation and following increments

Synthetic tests check isolated transients, a steady carrier-like tone,
regular separated persistent bands with a superimposed transient, asymmetric
background, intensity change, frequency and reference-level invariance,
guard exclusion, cross-chunk alignment, gaps, invalid frames, different
segments, shifted grid, overlap, missing/corrupt input, selection, input
mutation and output isolation. These test measurement definitions, not
physical meteor identification. No field performance has been established.

1. Run this extractor on original continuous archives for the previously
   reviewed Ursids candidate sample. Treat this as a **development** sample;
   compare measured patterns, coverage failures and independent visual
   review, not classification accuracy. Non-triggered control windows are
   not candidate IDs and are outside this first increment.
2. Add and test time-linked ridge/sweep-to-tail, temporal support and
   rectangular-envelope descriptors separately, with explicit ambiguity,
   minimum support, continuity and missing-data policies. Avoid a fixed
   absolute frequency veto. Do not infer a trajectory from unrelated maxima.
3. Only after numerical evidence review, freeze a separate ruleset proposal
   and compare with frozen v0.3. Preserve unknowns. Keep every period and
   session used to design/tune features out of subsequent independent
   evaluation; acquire fresh, blinded human-reviewed candidates and controls.
4. Quantify uncertainty and disagreement, including non-meteor compatible
   signals and possible meteor echoes superimposed on interference. Only
   then assess suitability for a retrospective campaign report. Never
   promote candidate morphology to confirmed meteor counts or ZHR.
