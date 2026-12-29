# Ursids 2026 — multicomponent development replay, run 01

**Date:** 2026-12-29 UTC
**Scope:** post-hoc numerical development check, not an independent review,
component detection accuracy, source classification or campaign rate.

## Sources and protocol

The frozen 120-candidate morphology development sample and the 21 additional
members of the recurring 15.23 s duration cluster were joined by original
session ID and candidate ID. The 28 duration-family members comprise seven
previously reviewed candidates and 21 additional candidates selected by
recorded duration. The combined sample therefore contains 141 unique
candidate identities across 11 sessions and 294 continuous NPZ archives.
No new data were acquired. Explicit opt-in was used to measure original
`review_long` events under the unchanged phase 2b gate.

- Original input ZIP SHA-256:
  `c41776a40aa6efd9da591c81e9392627b80eb3ac41756e8fa56137203d4a5c85`.
- Additional duration-cluster input ZIP SHA-256:
  `7160ce97510d3f9179ea64c704e303716d440aa7394c02486efa490e189ff759`.
- Independent support-region extractor 0.1.0, schema 1:
  `95109669dca69f1f031b2680a3f0abd748f8a8867b640b3db92664c0826abb13`.
- External reproducibility script (`replay_ursids_multicomponent_run01.py`):
  `2dd80221e95d320bd11d163e2fc73108d722b24c5277094b908beb8f4ccda14f`.
- Result ZIP SHA-256:
  `ce9007a1bdd72d657471fe502a62a3806eeb437e8f2d2b73b79ae142df6f420a`.

The replay verifies both frozen ZIP hashes, payload hashes, source-code
hashes, exact selection/identity joins, per-session archive inventories
and output digests. The ZIP includes all per-session gate and region
tables/manifests, joined candidate and region CSV files, source selection
and export manifests and a run manifest. It contains no copy of raw NPZ.
Execution: Linux, Python 3.12.16 and NumPy 2.3.5. Windows and CI replay
remain pending; no field hardware validation is claimed. Full Linux
regression: 493 tests run, 9 skipped, no failures or errors; 23 new
multicomponent-specific tests also passed after clean patch application.

## Results

| Description | Result |
|---|---:|
| Original candidate identities | 141 |
| Original quality candidate / review_long | 110 / 31 |
| Quality-gate and region-analysis success | 140 |
| Withheld for insufficient context | 1 |
| Resource-limited events | 0 |
| Candidates with >=1 reported region | 133 |
| Passed events with zero reported regions | 7 |
| All connected mathematical regions | 19,877 |
| Single-frame regions counted but not tabulated | 15,219 |
| Regions reported (>=2 frames) | 4,658 |
| Reported regions with exactly two frames | 3,583 (76.92%) |
| Ambiguous reported regions | 148 |
| Candidates whose separately reported regions overlap | 81 |

The full-band dual threshold has a substantial burden of short connected
regions, particularly in long events. A large number may be background
fluctuations or fragmented support. No independent negative-window
analysis has yet quantified that burden. **Neither 4,658 regions nor 81
candidates with graph overlap are estimates of physical sources or mixed
meteor/RFI cases.** A passed gate with no reported region is not proof of
signal absence.

For all 28 recurrent duration-family candidates, the graph contains a
region spanning every event frame (713–715 frames), having a
representative peak within ±2 bins of the original peak in every frame.
This succeeds where the earlier unambiguous single-ridge method stopped at
branch ambiguities. The full-duration graph regions retain branch flags;
they are not resolved physical trajectories. There are 2,100 reported
regions across these 28 events, of which 1,904 are exactly two frames.

## C13: preserved coexisting structure

Original candidate `20261223T205849Z_e618b0/E000938`, UTC start
2026-12-25 01:01:59.501Z. This candidate was previously examined in the
recurring duration family. The support graph reports 81 regions, including:

| Region ID | Start–end relative to original event (s) | Frames | Peak frequency (Hz) | Peak C (dB) | Branch nodes |
|---|---|---:|---:|---:|---:|
| R000001 | 0.0000–15.2320 | 714 | -1140.625 | 27.45 | 27 |
| R000023 | 4.2027–4.8853 | 32 | -343.750 | 26.01 | 0 |
| R000027 | 5.0133–5.1200 | 5 | -355.469 | 18.12 | 0 |

R000001 has a representative near the recorded peak in every frame; it
has 12 multirun frames, and both event boundaries censor its duration.
R000023 is disconnected from the full-duration region and lasts 0.6827 s
of supported hop time. It does not enter the original peak neighborhood.
R000027 is later and disconnected; the graph deliberately does not bridge
the gap or assume that it belongs to R000023.

This preserves the additional short feature observed in the full-band
spectrogram instead of suppressing it with a whole-event duration rule.
It does not establish that the components result from two independent
physical sources, or that the short component is a meteor. The
remaining regions must not automatically be treated as independent
signals.

## Limitations and following increments

- Thresholds and step size are retained from development measurements;
  no threshold has been optimized against this sample. The graph admits
  all links and cannot resolve crossing, branch or source identity.
- Full-band graph measurements deliberately retain small regions; the
  76.92% two-frame fraction motivates a matched non-triggered control
  experiment. Compare the observed false-support burden at comparable
  duration, noise and context before introducing any region review rule.
- The 141 original events are a development set, not a random campaign
  sample or independent validation. Evaluate separately on a new human
  review holdout and keep mixed/unknown signals.
- No detector, classifier, archive format, event counts, exposure, shower
  association or acquisition settings were changed.

## Maintainer Windows verification

2026-12-29: 493 tests run, 10 skipped, no failures or errors. Module SHA-256 matches the Linux scientific replay. Scientific replay on Windows remains unverified.
