# Ursids 2026 — continuous morphology development replay, run 02

**Date:** 2026-12-29 UTC  
**Scope:** development sample only; not a full-campaign analysis, independent validation or ground truth.

## Provenance and reproducibility

Replay of the unchanged run 01 selection: 120 original candidates in 11
sessions, 244 original continuous-spectrum NPZ archives. The selection includes
72 originally stratified and 48 targeted candidates; 12 non-triggered visual
controls remain outside the candidate extractor. No additional candidate
selection or acquisition was performed.

- Frozen input ZIP SHA-256: `c41776a40aa6efd9da591c81e9392627b80eb3ac41756e8fa56137203d4a5c85`.
- Run 01 results ZIP SHA-256: `f7f03c79f21c1eca08706a7de643b36eb2119cd950a647d59e9aa55a0124c229`.
- Run 02 results ZIP SHA-256: `44a30986a9385be6e541befe8d6140e2f6e3a3fc3ceab5f6374ff7bc453e7384`.
- Extractor: 0.3.0, schema 3, phase 2b; explicit opt-in to measuring original
  `review_long` events under unchanged spectral/time/coverage quality gates.
- Run 02 executed using Python 3.12.16 and NumPy 2.3.5 on Linux. Run 01 used
  Python 3.11.9 and NumPy 1.24.4 on Windows.
- `replay_ursids_morphology_run02.py` verifies the above input and baseline
  ZIPs, frozen plan, payload checksums, source code hashes, candidate IDs,
  per-session source provenance and schema 2 comparison. Its SHA-256 is
  `3ac239f037fb18b4b059e2530aa9da20f23eb7a5bb1b2620936f065a778b94d1`.
- Results ZIP contains the copied selection/export manifests, per-session
  feature files and manifests, joined CSV, comparison JSON and run manifest.
  Keep the original ZIPs separately.

Full suite: 432 tests run, 9 skipped, no failures or errors in Linux.
A clean application of the phase 2b patch to the delivered phase 1b baseline
also passed all 53 morphology tests. Windows/CI verification remains pending.

## Regression comparison

| Measurement status | Run 01 | Run 02 |
|---|---:|---:|
| ok | 109 | 119 |
| flagged_live_event | 10 | 0 |
| insufficient_context | 1 | 1 |
| Total | 120 | 120 |

All 7,700 compared CSV cells are exactly identical: all 68 previous joined
fields for each of the 110 original `candidate` rows, and 22 selection,
identity, archive and coverage fields for each of the 10 `review_long` rows.
No numeric tolerance was needed. Original qualities are preserved. The
10 additional measurable rows reflect the explicit opt-in, not corrected
labels or verified meteors. R096 still lacks sufficient pre-context.

| Ridge status | Run 01 | Run 02 |
|---|---:|---:|
| ok | 43 | 43 |
| ambiguous_link | 25 | 32 |
| insufficient_support | 37 | 40 |
| no_seed | 4 | 4 |
| not evaluated | 11 | 1 |

The new diagnostics describe an unambiguously linked fragment without
resolving branches, filling gaps or changing legacy shape/slope abstention.
28 of 32 ambiguous-link rows now have >=4 linked frames and fragment
measurements (21 of 25 original ambiguous-link candidates and all seven
newly evaluable rectangular-tone candidates). Across these 28, the median
linked fraction is 55.24% (range 2.66–94.59%). Each of the 40 directional
ambiguous stops has two competing link options in its first failed frame.
An ambiguity is not resolved by contrast rank.

## Descriptive comparison with the preliminary visual review

The group names below come from the earlier preliminary AI visual
inspection (`ursids_review_preliminary.csv`), not independently established
physical classes. The same images influenced development. These are
descriptive associations and not classification accuracy.

| Preliminary morphology | Rows | Ridge ok | Ambiguous link | Insufficient support | No seed | Not evaluated | Fragment measurements |
|---|---:|---:|---:|---:|---:|---:|---:|
| Localized pulse or finite burst | 62 | 25 | 7 | 30 | 0 | 0 | 29 |
| Sweep and tail | 16 | 5 | 10 | 0 | 0 | 1 | 15 |
| Rapid frequency sweep | 13 | 8 | 4 | 1 | 0 | 0 | 11 |
| Persistent multitone | 11 | 0 | 0 | 7 | 4 | 0 | 0 |
| Rectangular steady tone | 7 | 0 | 7 | 0 | 0 | 0 | 7 |
| Longer frequency drift | 6 | 4 | 0 | 2 | 0 | 0 | 4 |
| Complex or variable finite burst | 5 | 1 | 4 | 0 | 0 | 0 | 5 |
| Total | 120 | 43 | 32 | 40 | 4 | 1 | 71 |

### Long events

The seven preliminary rectangular-tone rows (R008, R052, R061, R063, R073,
R114, R132; duration 15.2107–15.2533 s) all have dual-threshold near-peak
occupancy 100%, shared near-bin persistence 0–0.2845% and peak local
contrast 22.66–28.86 dB. All have ambiguous links, with only 2.66–35.01%
uniquely linked support. Their fragment contrast plateau fractions range
68.42–97.87%. They illustrate why a high-contrast, finite, approximately
flat signal is not sufficient evidence of meteoric origin; even the
duration cluster must not be used as an automatic rejection criterion.

The other three long rows (R022, R079 and R105; 21.4827, 59.392 and 113.152 s)
were visually described as persistent multitone. Their shared near-bin
persistence is 99.29%, 90.75% and 29.45%; dual-threshold near-peak occupancy
is 0.298%, 1.796% and 0.716%. All have insufficient ridge support (1–2
frames). Continuous context provides evidence complementary to the
triggered emission, without identifying its source.

### Sweep-and-tail fragments

Of the 16 preliminary sweep-and-tail candidates, 15 are measurable;
all 15 have fragment descriptors (5 unambiguous and 10 ambiguous). Of
the 10 ambiguous cases, 8 have enough linked frames for early/late
third fits. R021, R076, R082 and R093 show a negative early fragment
slope followed by zero late slope (four additional examples over the
three legacy unambiguous examples); R040 retains a negative late slope.
R069, R092 and R118 have zero early and late fragment slopes. R042 and
R120 lack enough linked frames for thirds. R096 fails the context gate.
A fragment may be only a small portion of the event (R082: 16.49%);
these slopes are not measurements of the whole event or a physical
trail lifetime.

## Limits and next step

No external-source identity, confirmed meteor count, shower attribution,
classification accuracy, or ZHR can be inferred from this replay. The
triggered sample is not a representative denominator for contamination.
The original review is preliminary and not blinded to development.
The observed duration concentration may reflect instrument/signal or
triggering behavior; its cause has not been established. No absolute
frequency or date veto, new classifier, acquisition change, or rule
threshold has been introduced.

After local regression/CI verification, freeze this measurement schema.
Review representative ambiguity and long-duration cases at full spectral
resolution, including the guard region and adjacent context. Establish an
independent, blinded human-reviewed holdout with controls from other
periods before any decision-layer validation. Preserve unknown/mixed
cases and keep the development sample separate from independent testing.
