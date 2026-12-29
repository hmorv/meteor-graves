# Ursids 2026 — matched non-triggered control development run 01

Date: 2026-12-29 UTC  
Station: EA6AJT, JM19HN, Meteor GRAVES  
Status: development evidence only; no classifier decisions, production changes, physical source labels, or meteor-rate estimates.

## Objective

Measure the background incidence of short time-frequency support regions reported by the experimental phase 3a multicomponent graph. Compare the selected triggered development candidates with same-session, duration-matched windows without a recorded trigger in the central interval plus guard. The control designation is not a negative meteor label: a physical signal can exist without a recorded trigger.

## Frozen design and integrity

The selection was frozen before spectral measurement, with seed 20261229. From 141 phase 3a development candidates, one previously quality-withheld candidate (R096) was not eligible. The remaining 140 were eligible; 139 received a control and R116 was unmatched after bounded search. All 28 rectangular-family targets were matched at selection time. Controls were selected on the same session and time grid, within ±900 s of the associated candidate, using original event metadata, archive availability, and time exclusions; no spectral contrast, power, or component output was used to choose the control start. Central windows plus guards exclude every original recorded event in the frozen log. Expanded control windows are mutually disjoint within each session and avoid the known excluded UTC hours. Context may contain other recorded events, consistently with the original background procedure.

The received control delta contained 279 new spectral archive files, 22 frozen session/CSV payloads, the exact selection plan and export manifest; 20 required archives were reused from the two previous input bundles. All payload lengths and SHA-256 digests, the frozen plan digest, prior result and input bundle digests, source code fingerprints, original event identities, frame geometry, and requested time exclusions were checked before analysis. The control archive inventory and actual NPZ timestamp bounds agreed.

- Control delta SHA-256: `ad9b5dd173f443e480dfae5e1c49b5b8d2b643975a6745c863e730e36c56be56`
- Selection plan SHA-256: `765156301d8f34310f5f84d718199632a3219847c91d80b355f0e9a025b959e4`
- Phase 3a results ZIP SHA-256: `ce9007a1bdd72d657471fe502a62a3806eeb437e8f2d2b73b79ae142df6f420a`
- Component implementation SHA-256: `95109669dca69f1f031b2680a3f0abd748f8a8867b640b3db92664c0826abb13`

The complete fingerprints, versions, output checksums and parameter dictionaries are included in `analysis_manifest.json`.

## Measurement

Reuse the unchanged `morphology_features.window_features` quality gate and the phase 3a `aligned_event` and `support_regions` functions. A control grid is explicitly defined by its independently chosen start and the matched candidate frame count, hop, frequency anchor, segment, context (15 s per side) and guard (0.25 s rounded up to frames). The original candidate row supplies metadata/eligibility only; no synthetic event is written to the observation tables. Frames must be valid, non-broadband, in the same segment and pass the existing broadband-excess gate; full central coverage and at least 95% clean context are required on both sides. A per-bin conservative background uses the maximum of the two context medians. Support requires at least 8 dB noise-referenced excess and 6 dB local contrast, with the original phase 3a consecutive-frame linkage limit of four bins. Report regions spanning at least two frames; retain single-frame counts separately. A graph region is not a physical source.

Anchor-dependent metrics (near original peak, within ±2 bins) intentionally reuse the *candidate-selected* frequency. That asymmetry and the selection of candidates by the live detector make these metrics descriptive, not unbiased evidence of meteor membership.

## Attrition

| Outcome | Count |
|---|---:|
| Original graph-evaluable targets | 140 |
| Frozen controls | 139 |
| Complete evaluable pairs | 137 |
| Matched controls withheld by unchanged quality gates | 2 |
| Unmatched target | 1 |

The two withheld controls had incomplete clean central coverage, with no missing timestamp slots:

- Q009 / C20 / E003121: 558 of 715 clean frames; 157 broadband-flagged frames.
- Q091 / R107 / E000039: 4 of 5 clean frames; one broadband-flagged frame.

Q113 / R116 / E003905 remained unmatched. No replacement was sought after looking at spectral data. Candidate metrics for all 140 eligible targets are retained in the pair table, but paired results below use only the 137 complete pairs.

## Paired results

Both groups have exactly 659.072 s of central frame exposure (30,894 frames at a nominal 21.333 ms hop). Region counts are sums over the matched development windows, not campaign incidence rates.

| Descriptive metric | Triggered candidates | Non-triggered controls |
|---|---:|---:|
| Single-frame regions (not reported graph regions) | 14,897 | 15,689 |
| Two-frame regions (42.667 ms nominal support) | 3,519 | 3,418 |
| Regions of three or more frames | 1,064 | 354 |
| Reported regions (>=2 frames) | 4,583 | 3,772 |
| Two-frame share of reported regions | 76.78% | 90.62% |
| Windows with any reported region | 130/137 | 76/137 |
| Windows with a region spanning the full central interval | 115/137 | 1/137 |
| Median longest reported region (frames) | 8 | 2 |
| Median longest-region window fraction | 100% | 0.420% |
| Median near-anchor contrast (dB) | 19.97 | 3.99 |

The aggregate two-frame region rates were 5.339 and 5.186 per central second, a candidate/control ratio of 1.030. The two-frame counts are therefore similar in this paired development sample; this does not prove that the sets share the same physical mechanism, nor that every such region is noise. A control contained more two-frame regions than its candidate in 45 pairs; 31 tied and 61 had more in the candidate. A longer longest region was observed in the candidate in 128 pairs, with five ties and four control-greater pairs.

The exposure is heavily concentrated in long windows: 37 pairs lasting >2 s account for 635.968 s (96.5% of the paired exposure). The overall regional count is thus not representative of the short-candidate population.

### Duration strata

| Window duration | Pairs | Two-frame counts (candidate / control) | >=3-frame counts (candidate / control) | Median longest frames (candidate / control) |
|---|---:|---:|---:|---:|
| <=0.25 s | 73 | 42 / 28 | 48 / 0 | 3 / 0 |
| >0.25 to 2 s | 27 | 70 / 69 | 39 / 9 | 18 / 2 |
| >2 s | 37 | 3,407 / 3,321 | 977 / 345 | 714 / 4 |

In the shortest stratum, 66/73 triggered windows and 18/73 controls contained at least one reported region. Absence of control >=3-frame regions in these 73 selected short windows does not establish a general threshold or justify rejecting genuine very short echoes.

### Rectangular-family comparison

27/28 pairs were evaluable; C20's control was withheld. Within these 27 pairs, 27 candidate windows had a full-window region, versus zero controls. Median longest region support was 714 frames (15.232 s) versus four frames (85.333 ms). Both groups contained reported regions in every window. The two-frame region totals were 1,840 and 2,026, respectively. Persistent support therefore distinguishes these triggered structures from their nearby window background, whereas abundant tiny graph fragments do not.

The fixed C13 example, already discussed in phase 3a, is illustrated in `C13_matched_control.png` using the same contrast scale and time/frequency extent. Its candidate has one persistent region near -1140.625 Hz and the previously measured shorter contribution near -344 Hz. The matched control has a longest support of four frames. C13 contains 74 two-frame regions and Q023 contains 80. The contrast plot is clipped to 0–30 dB and ±2 kHz for display; the graph uses the entire archived band and unchanged thresholds. The cyan dashed line marks the candidate's peak-frequency anchor, reused in both panels. Neither the rectangular main structure nor the shorter region has a confirmed physical source.

## Interpretation and limitations

1. Strong evidence that isolated and two-frame graph regions have a substantial non-triggered background population in this development sample. Do not equate the raw graph-region count with an echo count.
2. Triggered windows have much longer support, including full-window regions in the rectangular family. This observation is partly conditioned on live trigger acceptance and segmentation, so it cannot distinguish meteor echoes from aircraft, terrestrial interference, or other real RF sources.
3. The near-peak anchor is selected by the original trigger, creating a selection asymmetry. The contrast difference is not an independent classifier validation.
4. Same-session, nearby matching limits some temporal confounding but does not guarantee independent observations, equal propagation conditions, or known signal-free controls. The development targets, including deliberately oversampled rectangular events, are not a representative random campaign sample. No inferential p-values, diagnostic accuracy, false-positive rate, or shower association is claimed.
5. The unchanged quality gate withheld two broadband-contaminated controls. Attrition is disclosed rather than replacing controls post hoc. One eligible target had no matched window. The station remains unchanged.

## Next development step

Keep all original region outputs and frozen classifier decisions. Investigate morphology at the *region* level, not via a global duration rejection: use the background-supported short-fragment distribution as a reference, describe persistent narrowband structures separately, and inspect shorter contributions in the presence of dominant regions. Develop an independent review set spanning plausible meteoric morphology, persistent/transient RF interference, and ambiguous signals, with class assignment and holdout rules fixed before evaluation. A second independent observation period (e.g. the Quadrantid campaign) can test generalization; non-triggered windows alone cannot supply source truth.

## Reproduction and deliverables

Run the supplied standalone analysis on stable copies (Python 3.11+ with NumPy and optionally matplotlib), using the exact phase 3a source fingerprint and previous replay package:

```bash
python -B analyze_ursids_multicomponent_controls.py \
  --repo /path/to/phase3a-source \
  --base ursids-morphology-input.zip \
  --delta ursids-rectangular-delta.zip \
  --results ursids-multicomponent-run01-results.zip \
  --controls ursids-multicomponent-controls-delta.zip \
  --output controls-run01 --plot-c13
```

The analysis was run in the hosted Linux environment using Python 3.12.16; two runs reproduced identical numerical summaries. No Windows tests or repository merge are implied. Output `matched_pairs.csv` includes the 140 eligible targets with pair status and measurements; `control_regions.csv` includes all 3,772 reported control regions; `summary.json` includes paired descriptive statistics and duration strata. `analysis_manifest.json` records output hashes and exact method provenance. The existing candidate results ZIP supplies the original region table. No repository code, acquisition settings, or original observations were modified.
