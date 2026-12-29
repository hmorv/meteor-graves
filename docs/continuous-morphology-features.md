# Experimental continuous-spectrum morphology features (phases 1a, 1b and 2b)

**Status:** measurements only, version 0.3.0 (schema 3), hardware-free tests. This is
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
  side must be clean. By default, flagged original events are not evaluable. With the explicit
  development-only `--include-review-long` option, only the original
  `review_long` flag is admitted in addition to `candidate`; all other
  quality flags remain excluded. Peak bins off grid or without the full
  +/-2-bin neighborhood are still not evaluable. The data quality gate
  remains unchanged for every admitted event.
  Missing/invalid data are not interpreted as absence of interference.
- The entire spectral inventory is indexed, using bounded reads and
  archive time-axis headers; a malformed header aborts because its unknown
  time bounds could affect any window. A malformed selected archive also
  aborts. Missing context or empty spectra yield explicit per-event status.
  No timestamp reconstruction, session repair or inference of clock
  accuracy is attempted; source admission for scientific rates is separate.

## Phase 1a numerical definitions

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
fragmentation and mixed-source emissions require additional descriptors and
review. Unavailable measurements are empty CSV fields, not numeric zero.

## Phase 1b: time-linked ridge and envelope measurements

The new `morphology_ridge.py` module uses the same complete, clean event
frames and the same per-bin reference B as phase 1a. It does not change
phase 1a definitions, gates, thresholds or column order. Within each frame,
form contiguous runs of bins satisfying **both** R >= 8 dB and C >= 6 dB
in the same cell. The strongest C bin of each run is its representative
peak (ties: lower bin). The run length is a count of thresholded cells, not
calibrated bandwidth. A run can contain unresolved simultaneous signals.

1. Seed one candidate-centred ridge at the supported run peak within +/-2
   bins of the original recorded peak having the greatest C over the event
   (ties: earliest frame, then lower bin). If multiple qualifying run peaks
   are in that neighbourhood at the selected seed frame, report ambiguity.
   No seed means there is no such supported anchored run, not no signal.
2. Follow the ridge forward and backward in **consecutive** event frames.
   A link requires exactly one supported run peak within four bins of the
   preceding linked peak. Zero choices stop that direction (`no_link`);
   multiple choices stop it (`ambiguous_link`), without choosing by power.
   Reaching the first/last recorded event frame is `event_boundary`.
   No gap is bridged, and the strongest unrelated distant line is ignored.
3. Require at least four linked frames and no ambiguous link to publish
   slope or intensity-shape descriptors. The contiguous supported fragment
   may be much shorter than the event. Report its fraction and offsets;
   do not interpret a partial track as the complete candidate. The original
   all-event-frames-clean gate still applies. Support absence is distinct
   from missing/invalid input.
4. Signed slope is the median of pairwise frequency differences divided
   by time separation (Theil–Sen slope). Use at most 32 deterministically
   equally indexed points spanning the linked fragment, including both ends;
   residual MAD uses all linked frames. The first and last floor(N/3)
   points have separate slopes and spans, requiring four frames per third.
   These describe earlier and later motion, not a fitted turning point.
5. The contrast envelope samples C at each linked peak (not the varying
   strongest bin of the full spectrum). Report level, spread and fraction
   of frames within 3 dB of the fragment peak, plus first/last floor(N/4)
   contrast medians. A flat high-occupancy envelope can occur in both
   meteoric and non-meteor signals; it is not a rectangular-pulse label.

At the campaign's nominal resolution (11.71875 Hz/bin, 21.333 ms hop),
the four-bin link limit corresponds to 46.875 Hz per adjacent frame, about
2,197 Hz/s. This provisional numerical bound is **not** a physical velocity
limit or a criterion for meteoric origin. Steeper sweeps, crossings,
fragmentation and competing components can remain unlinked or ambiguous;
even a continuous unique link can switch between unresolved sources. The
first/last thirds and the plateau margin are provisional descriptive choices,
not tuned thresholds. Absolute frequency and date are not predictors.

| Added feature(s) | Meaning |
|---|---|
| `event_dual_near_occupancy` | Fraction of event frames with at least one near-peak cell meeting both cutoffs |
| `ridge_status` | `no_seed`, `ambiguous_seed`, `ambiguous_link`, `insufficient_support`, or `ok`; blank if phase 1a quality prevents evaluation |
| `ridge_left_stop`, `ridge_right_stop` | Directional stopping reason; blank without an unambiguous seed |
| `ridge_linked_frames`, `ridge_event_fraction` | Count and fraction of consecutive uniquely linked event frames; zero without an unambiguous seed |
| `ridge_start_offset_s`, `ridge_end_offset_s`, `ridge_support_s` | Half-open supported fragment offsets from event start and duration (hop-based) |
| `ridge_band_edge_frames` | Linked peaks within four bins of the stored band boundary (potential truncation) |
| `ridge_median_width_bins` | Median contiguous dual-threshold run width on the linked fragment |
| `ridge_span_hz`, `ridge_net_shift_hz`, `ridge_max_step_hz`, `ridge_same_bin_step_fraction` | Frequency range, signed end minus start shift, largest absolute single-frame step, fraction of steps remaining in the same bin |
| `ridge_slope_hz_s`, `ridge_line_residual_mad_hz` | Bounded robust line slope and median absolute deviation of frequency residuals |
| `ridge_early_slope_hz_s`, `ridge_late_slope_hz_s`, `ridge_early_span_hz`, `ridge_late_span_hz` | Signed slopes and frequency ranges of the first and last thirds of the linked fragment (each >=4 frames) |
| `ridge_excess_peak_db`, `ridge_contrast_peak_db`, `ridge_contrast_median_db`, `ridge_contrast_iqr_db` | Linked peak power relative to archived noise; peak, median and IQR contrast relative to context |
| `ridge_contrast_peak_minus_median_db`, `ridge_contrast_plateau_fraction` | Crest above median contrast and fraction of linked frames within 3 dB of peak contrast |
| `ridge_contrast_first_quarter_db`, `ridge_contrast_last_quarter_db` | Median contrast in first and last floor(N/4) linked frames |

In schema 2, only support/stop/edge fields may be populated for an ambiguous
link or a short supported fragment. The schema 2 shape and slope fields
remain blank in schema 3 for these cases. A slope of
zero is a measured absence of net trend under this estimator, not a carrier
identification. The ridge follows **only the original event interval**,
not the guard or longer context. An event-boundary stop is censored: the
signal could continue outside the trigger. Thus this increment cannot
measure true onset/rise/fall times or physical trail lifetime, and the
early/late slopes are only sweep-to-tail *descriptors*, not confirmation of
a specific meteor morphology. No raw IQ recovery or adaptive live baseline
reconstruction is attempted.

## Phase 2b: long-event admission and ambiguity diagnostics

For a frozen development subset, repeat the same command with
`--include-review-long`. This is not a relabeling or a relaxation of the
coverage, spectral or frame-quality requirements. Original live quality
is preserved and the opt-in policy and measured counts are recorded.
No source label or acceptance decision is produced.

Schema 3 appends diagnostic fields without changing the existing definitions.
An ambiguous seed is not followed; the number of options and position of
the provisional strongest seed are diagnostic only. At the first failed
link in either direction, record competing supported components without
choosing a branch, widening the step limit or bridging a gap.

| Added feature(s) | Meaning |
|---|---|
| `ridge_seed_candidate_count` | Number of supported peaks near the original peak in the selected seed frame; 0 if no seed |
| `ridge_seed_offset_s`, `ridge_seed_relative_hz`, `ridge_seed_contrast_db` | Seed frame center relative to event start, frequency relative to recorded peak and seed contrast |
| `ridge_{left,right}_stop_offset_s`, `ridge_{left,right}_stop_options` | Center of first failed frame relative to event start, and number of possible links; 0 for no link; blank at the censored event boundary |
| `ridge_{left,right}_stop_option_span_hz`, `ridge_{left,right}_stop_contrast_gap_db` | Frequency span of alternatives and strongest-minus-second-strongest contrast, only for two or more options |
| `ridge_fragment_span_hz`, `ridge_fragment_net_shift_hz`, `ridge_fragment_slope_hz_s`, `ridge_fragment_line_residual_mad_hz` | Existing numerical definitions applied to the uniquely linked fragment only, if >=4 frames |
| `ridge_fragment_early_slope_hz_s`, `ridge_fragment_late_slope_hz_s`, `ridge_fragment_early_span_hz`, `ridge_fragment_late_span_hz` | First/last thirds of that fragment, only if each has >=4 frames |
| `ridge_fragment_contrast_median_db`, `ridge_fragment_contrast_iqr_db`, `ridge_fragment_contrast_plateau_fraction`, `ridge_fragment_contrast_first_quarter_db`, `ridge_fragment_contrast_last_quarter_db` | Existing envelope definitions on the fragment only, if >=4 frames |

Fragment measurements may be available even when `ridge_status` is
`ambiguous_link`; the original schema 2 slope and shape fields remain
withheld. Interpret fragment offsets and coverage together, not as the
whole candidate's trajectory. No new guard-region metrics, branch-resolution
logic or source attribution is introduced.

## Outputs, provenance and limits

`morphology_features.csv` contains one row per selected original candidate
(session ID + candidate ID, in UTC order), coverage/status, contributing
window archive paths and measurements. It contains no suggestion or manual
label. `feature_status=ok` means only that the data passed the above
quality gate. `manifest.json` records exact numerical parameters, versions,
source CSV/metadata and continuous archive SHA-256, code hashes, selection,
status counts and output digest. Schema 2 appends the phase 1b fields to the
schema 1 columns and records the separate `ridge_parameters`,
`ridge_status_counts` (including `not_evaluated` for failed quality gates)
and module hash. Schema 3 appends 25 diagnostics and records the explicit
long-event admission policy. Existing schema 1 and 2 outputs remain
independently valid; do not silently concatenate files of different schema versions. The manifest
is written last; verify the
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
mutation and output isolation. Phase 1b adds signed sweeps, constant and
decaying envelopes, sweep-to-tail fixtures, unsupported and ambiguous
links in both directions, short fragments, translation invariance,
bounded robust slope, dual-cutoff and cross-archive trajectory tests.
Phase 2b adds opt-in and unchanged-default quality tests, branch diagnostics,
short-support abstention and fragment equivalence tests. These test measurement
definitions, not physical meteor identification. No field classification
performance has been established.

1. Run this extractor on original continuous archives for the previously
   reviewed Ursids candidate sample. Treat this as a **development** sample;
   compare measured patterns, coverage failures and independent visual
   review, not classification accuracy. Non-triggered control windows are
   not candidate IDs and are outside this first increment.
2. Examine the phase 1b support fractions, ambiguities, early/late slopes
   and envelopes against that development sample, including very short or
   steep-sweep candidates. Assess whether additional guard-region metrics
   or alternative bounded links are warranted before changing definitions.
3. Only after numerical evidence review, freeze a separate ruleset proposal
   and compare with frozen v0.3. Preserve unknowns. Keep every period and
   session used to design/tune features out of subsequent independent
   evaluation; acquire fresh, blinded human-reviewed candidates and controls.
4. Quantify uncertainty and disagreement, including non-meteor compatible
   signals and possible meteor echoes superimposed on interference. Only
   then assess suitability for a retrospective campaign report. Never
   promote candidate morphology to confirmed meteor counts or ZHR.
