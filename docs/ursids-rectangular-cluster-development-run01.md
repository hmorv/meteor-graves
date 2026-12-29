# Ursids 2026 — recurring 15.23 s narrowband burst family

**Date:** 2026-12-29 UTC  
**Status:** exploratory, post-hoc development investigation; no physical source assignment or validated rejection rule.

## Population and selection

The frozen campaign snapshot from 2026-12-21 to 2026-12-29 11:08:28.765244 UTC (exclusive) contains 6,346 recorded candidates, not confirmed meteors. Of 59 candidates with recorded duration >10 s, 28 have exactly one of the following rounded durations:

| Duration (s) | Event frames | Count |
|---:|---:|---:|
| 15.2107 | 713 | 4 |
| 15.2320 | 714 | 13 |
| 15.2533 | 715 | 11 |
| Total | | 28 |

The 28 rows occupy seven sessions, appear across eight dates (December 21–28), represent 28/6,346 (0.44%) of recorded candidates and 28/59 (47.46%) of the >10 s rows in this snapshot. These are counts, not exposure-normalized event rates or an estimate of all interference. All original rows are `review_long`. Their peak-frequency offsets span -1,351.56 to -835.94 Hz (18 different FFT bins). The effective recorded hop is 21.333 ms, release interval 0.25 s and maximum event duration 120 s in the seven sessions. The duration calculation runs from the first to last hit plus one hop; it does not add the release interval. Thus the configured maximum event duration does not directly explain this cluster. No claim is made that every possible software or instrumental effect has been ruled out.

The first seven events were already examined in the Ursids morphology development sample. The 21 additional events were selected solely by membership of the observed duration cluster, **not** by their spectral shape or classifier output. This is post-hoc within-campaign corroboration, not an independent holdout or a representative random sample.

## Provenance

The station export completed at 15:09:19 UTC on 29 December 2026 and contained 50 additional continuous NPZ archives, five frozen session metadata/CSV prefixes, and the selection and export manifests. The exporter was paced at 2 MiB/s and did not alter observations. Combined with the exact original input bundle, the selected 28 events use 69 continuous NPZ files across seven sessions.

SHA-256:

- Campaign snapshot ZIP: `1b175c2aec29b24fcb4228b39f46d53a0bc18d79506babd6c314baad67fafad1`
- Original morphology input ZIP: `c41776a40aa6efd9da591c81e9392627b80eb3ac41756e8fa56137203d4a5c85`
- Additional duration-cluster ZIP: `7160ce97510d3f9179ea64c704e303716d440aa7394c02486efa490e189ff759`
- Additional selection plan: `cab3f0beb9781c49b7c04b4e1c53e1904e51fb78c936cf64c3a6939a391daa05`
- Station export script: `8a1253722aa35cb10e9807b42c8886f81e53dec562795b56b0af7c62bc8ae3fb`
- Desktop analysis script: `ae60641303efe5fffc031857a5db6db9b6fcf49dff4242d548ccdd069468c244`
- Result ZIP: `a5402ffc4957e5d34998731c249689be56fbdb2c253df433cc412ad7601749fe`

Both input ZIP hashes, all payload digests, frozen metadata/CSV prefixes, original event identities, archived inventory and phase 2b source hashes were verified. The exact feature extractor 0.3.0/schema 3 was run with explicit `include_review_long=True`; code and numerical quality gates were unchanged. The separate analysis script also verifies the context-aligned measurements against phase 2b and records the Python/NumPy/Matplotlib versions, source hashes and output digests. It executed on Linux, Python 3.12.16, NumPy 2.3.5, Matplotlib 3.10.8. No Windows replay has been performed for this separate script.

## Observations

All 28 passed the existing data-quality gate, and all 28 had complete 12-frame guard coverage on each side. All 28 show a sustained narrowband component in the fixed-scale context contrast spectrograms; the 21 additional candidates reproduce the rectangular pattern of the seven original development examples.

| Descriptor | Minimum | Median | Maximum |
|---|---:|---:|---:|
| Event near-band dual-threshold occupancy | 100% | 100% | 100% |
| Shared persistent near-bin fraction | 0% | 0.28% | 0.43% |
| Median near-band context contrast (dB) | 19.08 | 23.06 | 26.22 |
| Near-band contrast IQR (dB) | 0.96 | 1.17 | 2.41 |
| Fraction within ±3 dB of own event median | 90.18% | 99.72% | 100% |
| Onset contrast step (dB) | 11.65 | 17.24 | 23.37 |
| Offset contrast step (dB, positive decrease) | 10.29 | 18.42 | 27.87 |
| Uniquely linked ridge fraction | 2.66% | 16.32% | 53.44% |

All 28 have zero shared persistent bands under the phase 2b definition. For 27 of 28, the live hit count equals the recorded event frame count (the remaining event has 702/713 hits). The final event quarter median minus the first event quarter median has a median of +0.15 dB. The 21 newly examined examples have a median within-3-dB fraction of 99.72% and median near-band contrast IQR of 1.22 dB, compared with 99.86% and 1.12 dB in the seven prior examples. These are descriptive estimates, not tuned decision thresholds.

At the event boundaries, contiguous dual-threshold support in the 0.256 s guard extends at most one frame before and two frames after the recorded event. None reaches the guard boundary. This measures the local narrowband threshold support, not physical rise/fall time. The edge steps compare the four closest frame centers on either side of the recorded boundary. The 85.33 ms FFT window overlaps adjacent frames, so these points are not independent instantaneous measurements. Context contrast uses the maximum of the two per-bin median noise-referenced context spectra as reference; it is not the live adaptive SNR.

All 28 have status `ambiguous_link` despite visually stable narrowband structure. All have a measurable uniquely linked fragment, but the schema 2 whole-ridge slope/shape remains withheld. This is evidence that ridge ambiguity is not synonymous with a complex or meteoric trajectory. The linker stops at local competing resolved components and does not bridge or select a branch.

## Coexisting components: C13

Session `20261223T205849Z_e618b0`, original event `E000938`, UTC start 2026-12-25 01:01:59.501Z. Recorded duration 15.232 s, 714 hits. In addition to the continuous rectangular component near -1,140.62 Hz, a distinct brief spectral feature is visible near -343.75 Hz at approximately 4.3 s into the event. The latter is the strongest recorded live peak in three consecutive frames centered at approximately +4.2994, +4.3208 and +4.3421 s (live peak SNR approximately 24 dB). Those three frames represent 0.064 s of hop time; they are **not** the full lifetime of the second component. The persistent-within-event rectangular component continues during those frames. No other member has a live above-threshold peak outside ±2 bins of the original peak. The full-band live Doppler span of C13 is 808.59 Hz, compared with at most 35.15 Hz for the other 27 events.

This is direct evidence of simultaneous spectral components in a single original candidate, not confirmation of two independent physical emitters or a meteor. A whole-event duration veto could erase the brief component from the review queue. Preserve the original candidate and separately describe the components.

## Interpretation and next work

A recurrent, time-bounded, stable, nearly rectangular narrowband component is a plausible descriptive family. Its duration consistency and envelope stability make a common timing mechanism plausible. Neither its physical source nor its independence from meteoric propagation is established. Use a descriptive review tag such as `recurrent_rectangular_tone`, not a physical `interference_confirmed` label. Do not apply a blanket frequency, duration or amplitude veto.

Published and amateur technical observations of GRAVES beam sequencing identify illumination-dependent signatures but report different switching intervals. For example, PE1ITR's older description reports a 19.2 s sector scan and 3.2 s steps; an eMeteorNews 2025 report describes 1.6 s switching in its own measurements. These observations do not establish the radar timing or source of the Palma signals in this campaign. References: [PE1ITR, The 143.050 MHz Graves Radar a VHF Beacon](https://pe1itr.com/pdf/The%20143.050MHz%20Graves%20Radar%20a%20VHF%20Beacon.pdf); [eMetN 2025-2, p. 51](https://www.emeteornews.net/wp-content/uploads/2025/03/eMetN2025_2.pdf#page=51).

Recommended next steps:

1. Preserve this post-hoc selection and its results; do not use these 28 events as independent validation.
2. Examine multiple components within a candidate in the full archived band, keeping an explicit mixed/unknown outcome. Validate against synthetic superpositions and real short-transient controls before promoting this diagnostic into the repository.
3. Examine off-cluster long events and matched short signals (including other frequencies and comparable SNR), without tuning a duration gate to the observed 15.23 s values. Independently review full spectrograms.
4. Seek timing-coincident observations at another station and/or the second receiver during a future campaign; compare the source timing, receiver configuration and frequency behavior. A lack of coincidence alone would not prove local interference.
5. Freeze a separate proposal and evaluate it on a fresh human-reviewed holdout. Maintain the original live event counts and all unresolved signals.

No detector, acquisition configuration, original data, frozen classifier, candidate count, shower attribution or ZHR was changed by this analysis.
