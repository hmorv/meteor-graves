# Ursids 2026 — exploratory comparison of transient and persistent shapes

**Date:** 2026-12-29 UTC  
**Station:** Meteor GRAVES — EA6AJT, JM19HN  
**Status:** post-unblinding exploratory development analysis; no new classifier,
physical identification, receiver deployment or detector change.

## 1. Scope and provenance

This is a follow-up to `ursids-blind-review-holdout-run01.md`. The original
blind labels, selection and feature/component results are unchanged. The
previous holdout was frozen before unblinding; any rule proposed using the
comparisons below must nevertheless be assessed on a **new holdout**.
The present analysis is not independent validation of a subsequent rule.

Compare only the candidate member of each of the 60 original pairs for the
two primary manual morphology labels of interest. The original reviewer
described morphology, not proven meteor or interference sources. Exclude
B001 and its entire assisted pair H041. The resulting two-label cohort is
36 finite transients and 12 persistent/rectangular candidates (48/60 original
candidates). Other morphology labels are not changed, recoded or analysed as
one of the two groups. None of these 48 candidates fails the frozen feature
or graph gate. H002's candidate B037 passes, so it remains in the
single-window analysis; H002's control B113 fails, so the matched-context
analysis excludes the entire pair (36 transient-candidate and 11
persistent-candidate pairs). A sensitivity summary excluding H002 is provided.
No new data were acquired.

The Python standard-library wrapper checks the exact source result ZIP
SHA-256 and every previously recorded output digest. It joins the original
review labels, gate measurements, graph rows and window identities, verifies
unique IDs, expected group sizes and matched duration/stratum fields, and
writes separate outputs. No source extractor is reimplemented or modified.
No threshold is fitted.

- Source result ZIP SHA-256:
  `1a0948f37cdcae2e7cc7896e0ee04f056fcd5bcbfe4a67708b084cdeacb04312`.
- Original submitted labels SHA-256:
  `9158da2fa7a7d5d6ef75450cbc78a3e011c17dedef4fa8d1b7e0b74820a7d31a`.
- Source feature version 0.3.0/schema 3 and graph version 0.1.0/schema 1.
- Exploration script SHA-256:
  `133696b0be2d465b0c97d4eef8b475a34d817ad9e1b1fa46317692c231e40d57`.
- Two fresh runs on Python 3.12.16/Linux produced byte-identical CSVs,
  summary and manifest. This is a desktop analysis of existing results,
  not a new field validation or a full repository regression run.

## 2. Numerical definitions

The main descriptors retain the existing definitions:

- **Near-peak contrast IQR:** 75th minus 25th percentile across the central
  event frames of the contrast near the original peak (±2 FFT bins),
  referenced to the greater of the pre/post median backgrounds per bin.
  This measures intensity variation in dB, not source identity.
- **Region plateau fraction:** proportion of a reported region's frames whose
  maximum contrast is within ±3 dB of that region's median frame-peak contrast.
  Select at most one reported region touching the original peak neighborhood,
  maximizing near-peak support frames, then support frames, then peak contrast,
  then lexicographic region ID. This is an analysis summary, not a component
  or source classifier. A frame's local maximum can belong to a different
  branch; the region is not a resolved path.
- **Shared near-bin occupancy:** maximum across peak-neighborhood bins of
  the smaller of pre and post fractions of frames exceeding the existing 8 dB
  noise-referenced cutoff. Both contexts are nominally 15 s with excluded
  guards. This summary does not establish contiguous through-event support.
- **Shared persistent bands:** count of contiguous groups of bins exceeding
  the existing shared occupancy criterion (0.6). This may refer to a band
  different from the candidate's peak. Multiple bands do not equal multiple
  physical emitters.
- **Ridge linked fraction:** unambiguously linked part of the central event;
  a low fraction may reflect ambiguity. Fragment slope is only defined on
  evaluable linked fragments. No missing value is replaced by zero.
- **First-minus-last-quarter contrast:** difference between previously
  measured near-band median contrasts in first and last central quarters,
  where enough frames exist. Positive means the first quarter is stronger;
  this is not a fitted exponential decay or physical echo lifetime.

For each metric, the result records valid support n, median, quartiles
(linear interpolation), extrema, and descriptive comparisons. Selection is
based on the original labels, not feature values. Duration and band groups
retain the frozen plan's strata. Ordinal comparison counts enumerate all
finite-transient/persistent pairs **within the same stratum**, not the
original candidate-control matches. The same candidate can occur several
times, so these counts are dependent descriptive comparisons, not independent
trials, not sensitivity/specificity, and not a classifier validation.
No significance tests are applied.

## 3. Candidate shape measurements

Median [Q1, Q3]. Counts in parentheses are valid measurement counts.

| Descriptor | Finite transient (n=36) | Persistent/rectangular (n=12) |
|---|---:|---:|
| Duration, s | 0.309 [0.085, 2.112] | 9.088 [1.445, 16.229] |
| Near-peak contrast IQR, dB | 5.49 [3.05, 8.81] | 1.98 [1.04, 2.83] |
| Near-region plateau, % | 54.3 [38.9, 77.4] (36) | 99.9 [94.7, 99.9] (9) |
| Near-region contrast IQR, dB | 5.10 [2.70, 7.36] (36) | 1.12 [1.01, 2.05] (9) |
| Shared near-bin occupancy, % | 0.28 [0.28, 0.75] | 0.57 [0.14, 27.9] |
| Ridge linked fraction, % | 89.5 [50.0, 100] | 11.3 [2.1, 24.4] |
| First-minus-last-quarter contrast, dB | 1.96 [-1.05, 5.75] (28) | 0.32 [-0.01, 1.21] (10) |
| Absolute fragment slope, Hz/s | 0 [0, 0] (28) | 0 [0, 0] (7) |

The two most useful descriptive features here are central contrast variation
and graph plateau fraction. Small IQR and large plateau fraction characterize
a stable-amplitude rectangular shape. They are complementary summaries of
related amplitude data, not independent evidence. Both can occur in two or
three frames for short events without implying a physically stable signal.

All 36 finite transients have a reported region that approaches the peak.
Three persistent/rectangular candidates (B085, B047, B072) have no such region;
they retain their visual label, and region-specific quantities remain missing.
They have ridge status `no_seed` and near-peak median central contrast
2.75, 2.86 and 4.64 dB. Their shared near-bin occupancy is 71.8%, 94.6%
and 40.7%, respectively. Substantial background persistence can suppress
context contrast. No near-region result therefore means no region under the
current contrast/graph definitions, **not** absence of a signal.

Ridge status is `ok` for 12/36 transient candidates and 0/12 persistent
candidates (7 ambiguous links, 3 no seed, 2 insufficient support). Full ridge
slope is therefore unavailable in the persistent group. Fragment slopes
have median absolute value zero in both groups, with 28/36 vs 7/12 valid
estimates. The linked fraction reflects extractor behavior rather than
Doppler physics; its difference must not be used as evidence of meteor origin.
The central quarter contrast difference is not a reliable general direction
discriminator (its pooled direction reverses in the small within-stratum
comparison). The optional human tail tag appears in 23/36 transients and
0/12 persistent candidates; this partly restates visual morphology criteria.

## 4. Duration and frequency confounding

| Duration stratum | n transient / persistent | Median contrast IQR, dB (T / P) | Median near-region plateau, % (T / P) |
|---|---:|---:|---:|
| <=0.25 s | 13 / 2 | 1.83 / 0.86 | 100 / 100 |
| >0.25–2 s | 12 / 2 | 6.21 / 3.38 | 49.7 / 71.0 (P n=1) |
| >2 s | 11 / 8 | 6.38 / 1.84 | 53.2 / 99.8 (P n=6) |
| >0.25 s combined | 23 / 10 | 6.38 / 2.51 | 52.8 / 99.7 (P n=7) |

For the frozen >0.25 s bins, plateau behavior is substantially more
separated, but the duration distribution is still unequal. At <=0.25 s
both group medians are 100%, consistent with the very few supporting frames.
This boundary is the previous sampling stratum, **not a new eligibility rule**.

There are 24 transients and only one persistent/rectangular candidate inside
the selection band, versus 12 and 11 outside. Within the six original
duration-by-band strata, only four contain both classes:

| Stratum | T / P | Persistent lower contrast IQR / comparisons | Persistent higher plateau / comparisons (ties) |
|---|---:|---:|---:|
| Short, outside | 6 / 2 | 9/12 | 4/12 (8 ties) |
| Middle, inside | 7 / 1 | 7/7 | 7/7 (0 ties) |
| Middle, outside | 5 / 1 | 5/5 | 0/0 (not measurable) |
| Long, outside | 1 / 8 | 8/8 | 6/6 (0 ties) |
| Total | | **29/32** | **17/25 (8 ties)** |

For IQR, 29 comparisons favour lower variation in persistent cases and 3
reverse. For plateau, 17 favour higher stability and eight tie, with no
reversals among available comparisons. These counts reuse observations:
the long outside cell has just **one** transient candidate, and the middle
inside cell just **one** persistent candidate. Exact duration and signal
conditions still differ within each bin. Do not interpret these counts as
percent correctly classified, physical false-positive rates, or robust
generalization to another campaign.

Removing H002 (the longest persistent example) yields median IQR 5.49 vs
1.50 dB and near-region plateau 54.3% vs 99.9% (persistent region n=8).
The principal amplitude findings are not contingent on this one candidate.

## 5. Context persistence is a separate phenomenon

Four of twelve persistent/rectangular candidates contain at least one band
persistent in both side contexts under the existing definition; none of
the 36 transients has such a band. But eight persistent/rectangular
candidates have zero shared persistent bands. Two of those four candidates
(B112 and B017) also have persistent bands in their matched control; that
background alone cannot identify the triggering structure.

Table of representative contextual cases:

| Blind candidate | Shared near-bin occupancy | Shared persistent bands | Matched control bands |
|---|---:|---:|---:|
| B085 | 71.8% | 3 | 0 |
| B047 | 94.6% | 5 | 0 |
| B072 | 40.7% | 0 | 0 |
| B112 | 0.57% | 1 | 2 |
| B017 | 0.14% | 3 | 3 |

The matched-context analysis uses 47 complete pairs, with periodic detections
or other signals in a control still possible. In the 36 transient pairs,
median shared near-bin occupancy is 0.28% in candidate and control.
In the 11 persistent pairs it is 0.57% versus 0.28%; median paired difference
0.14 percentage points. Median maximum side occupancy (strong presence on
either side) is 1.85% versus 1.49% in transient pairs, and 1.56% versus 1.14%
in persistent pairs (median paired difference 0.28 percentage points in each).
The distribution is heterogeneous: B085/B047/B072 are strong contextual cases,
but a stable rectangular burst can be absent on both sides. A median pooled
occupancy obscures that distinction. No single context-presence filter rejects
all persistent/rectangular-looking candidates.

## 6. Recurring 16.2-second rectangular examples

Four visually persistent/rectangular candidates collected on three dates
show similar central duration and amplitude stability. This subgroup was
noticed **after unblinding**, not chosen by a frozen rule.

| Blind ID | UTC start | Duration (s) | Recorded peak (Hz offset) | Plateau fraction | Graph branch nodes |
|---|---|---:|---:|---:|---:|
| B045 | 2026-12-22 13:22:24.772 | 16.192 | -1316.41 | 99.87% | 9 |
| B058 | 2026-12-23 21:33:55.939 | 16.213 | -1292.97 | 99.74% | 28 |
| B055 | 2026-12-27 16:28:25.955 | 16.277 | -1316.41 | 99.87% | 13 |
| B077 | 2026-12-27 20:49:03.928 | 16.277 | -1234.38 | 99.87% | 25 |

The selected region spans every central frame and has a representative peak
in the original peak neighborhood in every frame for all four. All have
branch nodes. Their central contrast IQR is 1.01–1.12 dB and shared near-bin
occupancy is <=0.57%; none has a shared persistent band. The narrow duration
range is 16.192–16.277 s (four examples, range 85.3 ms). Similar measured
duration and shape support a hypothesis of a recurring timed signal family,
but neither a common physical source nor external interference has been
identified. Two are manually other-signal-compatible and two indeterminate.
These four are not the previously investigated 15.23 s duration cluster;
whether they are related requires independent investigation. The original
trigger boundaries also censor the regions. No exact pulse duration,
periodicity, emitter model or source identity follows from these records.

A whole-candidate veto would be premature: a flat, recurring primary region
can coexist with other short structures. The previously documented C13
example demonstrates this risk; B055's original review note also reports
a second signal closer to zero offset. These observations merit independent
component-level review, not automatic promotion of a secondary region to a
meteor. A scientific pipeline must preserve original candidate identities.

## 7. Proposed next step

Retain a descriptive, multi-axis morphology profile instead of a binary
meteor/non-meteor score:

1. **Context**: separate shared carrier-like persistence from finite central
   episodes; retain pre and post occupancy, missingness and guard limitations.
2. **Central envelope**: retain the frozen IQR and plateau measures. Evaluate
   stability by duration/support length; do not extrapolate a flat envelope
   over very short or censored regions. Treat low contrast as insufficient
   support rather than negative meteor evidence.
3. **Trajectory/regions**: keep unresolved link alternatives and separately
   reported secondary structures. Preserve uncertainty when the ridge cannot
   be measured; do not infer a Doppler slope from the span of a branching
   connected region.
4. **Recurrence audit**: inspect original event logs for repeated duration and
   peak-offset distributions (including both the previously described 15.23 s
   family and the newly observed ~16.2 s examples), then review independent
   archived examples with nearby untriggered controls. Avoid naming a specific
   transmitter from duration alone. The repeatability may help design a
   targeted interference investigation.
5. Freeze a new evaluation plan before looking at a separate sample,
   preferably from another campaign such as the Quadrantids, with a second
   blind reviewer and explicit central-vs-context labels. Any decision
   thresholds or abstention policy developed from this run must be locked
   before evaluating that new sample. Independent physical corroboration is
   needed for any claim of meteor/non-meteor origin.

No new automatic rule, live veto, change to frozen v0.3, meteor count,
Ursid membership or campaign purity estimate is produced. The current
evidence supports further investigation of amplitude and recurring shape,
not an operational classifier. Acquisition should remain unchanged.

## 8. Reproduction

Unpack the exploration results separately from the original observations.
With Python 3.11+ and the unchanged original result ZIP:

```powershell
python -B explore_ursids_shapes.py `
  --input C:\repos\ursids-blind-review-holdout-run01-results.zip `
  --output explore-shapes-replay
```

Optional plot (Matplotlib required):

```powershell
python plot_ursids_shapes.py `
  --input explore-shapes-replay\candidate_shapes.csv `
  --output ursids-shape-descriptors.png
```

The plot uses log-duration on the horizontal axis; dotted lines show the
existing duration strata and do not represent classification boundaries.
Coincident points can overlap. The middle panel omits three persistent
candidates whose near-region measure is undefined. The archive contains the
wrapper, plotting script, plot, 48-row candidate table, 47-row matched
context table, descriptive summaries (including missingness, sensitivity,
stratum and ordinal comparisons), manifest and this report. Source input
fingerprints and output digests allow independent replay. Preserve the
original holdout bundle, original labels and original continuous archives
separately. Do not commit raw observation or unblinded review data to Git.
