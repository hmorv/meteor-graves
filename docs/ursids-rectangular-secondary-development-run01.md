# Ursids 2026 — off-anchor regions in the rectangular family, development run 01

Date: 2026-12-29 UTC  
Station: EA6AJT / JM19HN  
Status: exploratory follow-up to Phase 3b; no code or acquisition change; no classification.

## Question

Do the shorter graph regions coexisting with recurrent rectangular
events differ from the regions in nearby non-triggered controls, when
the dominant original-peak frequency neighborhood is excluded from
both members of each matched pair?

This follow-up uses the already measured Phase 3a and 3b graphs.
The rectangular family was identified earlier in development and is
deliberately oversampled. The analysis is not an independent holdout.

## Frozen inputs and definitions

- Candidate results: `ursids-multicomponent-run01-results.zip`,
  SHA-256 `ce9007a1bdd72d657471fe502a62a3806eeb437e8f2d2b73b79ae142df6f420a`.
- Matched-control results: `ursids-multicomponent-controls-run01-results.zip`,
  SHA-256 `06a3a11df9f15ace2861084d86eff6118c1b0158234c7bf2e72eb3eec739f236`.
- All 28 rectangular family targets retained in the output table:
  27 complete pairs, C20 withheld by the original broadband quality
  gate. No replacements. Both groups have 411.392 s of central frame exposure.
- Verify archive and result payload digests, exact region counts and
  pair identities. The original peak reported in the candidate CSV
  is rounded; use the stored frequency lattice inferred from an exact
  graph bin and verify its consistency. Do not assume a zero-aligned
  frequency grid.
- For both windows, discard from this *comparison only* every reported
  region whose full supported frequency extent intersects the original
  peak's ±2-bin interval (inclusive; bin width 11.71875 Hz). A region's
  extent may include gaps, so this is deliberately conservative.
  Candidate and control use the identical candidate-derived anchor.
  All original graph rows remain intact. This is a geometric descriptive
  subset; sidelobes and other contributions from the main signal may
  remain outside the excluded interval, and genuine overlapping
  contributions can be excluded.
- Graph definitions and original quality gates are unchanged. No
  additional NPZ data transfer or graph fitting was required. Single-frame
  regions were not individually tabulated in Phase 3a and cannot be
  frequency-subsetted here.

## Results

| Region support | Triggered, off-anchor | Matched control, off-anchor |
|---|---:|---:|
| 2 frames | 1,840 | 1,993 |
| 3–4 frames | 155 | 133 |
| 5–9 frames | 4 | 3 |
| >=10 frames | 1 | 0 |
| Total reported regions | 2,000 | 2,129 |

| Window-level measure | Candidate | Control |
|---|---:|---:|
| Median number of off-anchor regions | 74 | 78 |
| Median longest off-anchor support | 3 frames | 4 frames |
| Median of longest region median contrast | 10.65 dB | 10.85 dB |
| Median of maximum per-region median contrast | 12.14 dB | 12.06 dB |
| Pooled largest off-anchor support | 32 frames | 9 frames |

Candidate versus matched-control longest off-anchor support was greater
in eight pairs, equal in 12, and smaller in seven. The two-frame counts
and region-level descriptors show a substantial background population;
they are not an echo count. In contrast with the main full-duration line,
the bulk of off-anchor regions is not obviously different from the
nearby non-triggered windows.

## Exploratory review priorities

For descriptive prioritization only, compare each candidate off-anchor
region jointly with the largest support and largest **median frame-peak
contrast** of any off-anchor region in its matched control. Mark a case
for review if both measures strictly exceed the respective control
maxima in the same region. This is a post-hoc descriptive comparison,
not a cutoff or an accepted signal label. The maxima can belong to
different control regions.

Three candidate windows contain four such regions:

| Candidate / region | Nominal support | Peak frequency | Candidate median contrast | Control maximal support / maximal median contrast |
|---|---:|---:|---:|---:|
| C12 / R000050 | 7 frames (149.33 ms) | -378.906 Hz | 16.99 dB | 3 frames / 11.98 dB |
| C13 / R000023 | 32 frames (682.67 ms) | -343.750 Hz | 19.83 dB | 4 frames / 11.82 dB |
| C13 / R000027 | 5 frames (106.67 ms) | -355.469 Hz | 14.75 dB | 4 frames / 11.82 dB |
| C19 / R000018 | 4 frames (85.33 ms) | -355.469 Hz | 13.11 dB | 3 frames / 11.91 dB |

Only C13's 32-frame region exceeds the largest support observed across
all 27 off-anchor control windows (9 frames). C12 and C19 are weaker
priority examples because their support falls within the pooled control
range. The suspect off-anchor regions peak in the relatively narrow
-379 to -344 Hz range, close to the recurrent frequency band observed
in the campaign. This motivates comparison with other times and
frequency-specific background measurements, not an attribution to a
meteor or an emitter. C13's two disconnected contributions are retained
separately; no temporal link or independent physical source is inferred.

## Interpretation and limitations

- The typical short region coexisting with a dominant rectangular burst
  resembles background in this selected development sample. A large
  count of graph regions is not evidence of many mixed-source events.
- At least one clear longer off-anchor structure remains in the sample.
  The original whole-event duration flag must not erase the possibility
  of a shorter contribution. Even that contribution might originate
  from an external RF source or the same physical phenomenon.
- The comparison is conditional on detector-selected anchor, family
  selection, same-session matching, and clean data coverage. Controls
  are non-triggered windows, not source-confirmed negatives. The two
  maxima on a single control are noisy order statistics. The pooled
  maximum is sample-specific; neither comparison provides a false
  alarm rate, significance test, label, or rejection criterion.
- The FFT frames overlap. Nominal hop support is not independent
  observations or a calibrated physical lifetime.
- No detector, classifier, thresholds, graph settings, original
  event identities, scientific admission, or counts changed.

## Recommended next increment

Use the paired review examples to audit the graph regions visually with
a fixed contrast scale and local spectral context. Then freeze an
independent sample outside the selected 141 development candidates,
preferably from a different observing period. Define blinded
morphology labels and uncertainty explicitly, stratify by duration
and frequency without inspecting spectra, and compare prospective
control windows. A source attribution requires additional evidence,
such as independent simultaneous observations or identifiable RF
characteristics. Do not deploy a new rejection threshold before that
validation.

## Reproduction

The external script `analyze_ursids_rectangular_secondary_regions.py`
uses Python 3.11+ standard library only and the two frozen result ZIPs.

```bash
python -B analyze_ursids_rectangular_secondary_regions.py \
    --candidates ursids-multicomponent-run01-results.zip \
    --controls ursids-multicomponent-controls-run01-results.zip \
    --output rectangular-secondary-run01
```

The packaged `rectangular_secondary_pairs.csv` includes all 28
rectangular targets and their statuses; `summary.json` contains
the exact numerical comparison, input fingerprints, script digest,
and CSV digest. Two hosted Linux Python 3.12.16 executions produced
identical CSV and JSON bytes. Boundary checks for the frequency exclusion
and empty-region summary passed. Windows and field validation are not
claimed. The script is diagnostic and does not change repository code.
