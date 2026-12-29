# Ursids 2026 — blind morphology review, holdout run 01

**Date:** 2026-12-29 UTC  
**Station:** Meteor GRAVES, EA6AJT, JM19HN, Palma de Mallorca  
**Status:** completed within-campaign descriptive holdout; no physical-source validation or classifier promotion.

## 1. Frozen design and review integrity

The experiment compares 60 logged candidates with 60 matched windows from the same
sessions. The control grid has the same central duration and frequency reference as
its candidate, within 900 seconds, with no registered candidate overlapping the
central control interval plus guard. The design has six duration-by-band strata,
ten pairs per stratum (short <=0.25 s, middle >0.25–2 s, long >2 s; inside/outside
the frozen selection band). It uses 266 mutually disjoint spectral archives
from seven sessions; development archive and candidate exclusions and the two
clock-discontinuity UTC hours were applied by the frozen plan. This is a deliberately
balanced sample, not the distribution of candidates in the campaign.

One reviewer (EA6AJT) completed 120/120 anonymized windows in packet
`ursids-blind-20261229-1a989545d1f7` between 17:52:45.250 and 18:49:34.086 UTC.
All requested identifiers, statuses, label enums and reviewer metadata passed
validation. Confidence was high for 81, medium for 30 and low for 9. None was
marked unreviewable. The exact original CSV was frozen at 18:51:07.236 UTC before
the analyst opened the correspondence for this analysis. The resulting label
freeze manifest preserves the original digest and timestamps.

B001 is explicitly marked assisted in the original reviewer notes. Before
unblinding, a sensitivity analysis excluding its **entire matched pair** was
specified. B001 was the candidate in H041 (0.256 s); the matched control was B117.
Neither label was edited or replaced. General review guidance and one reviewer
mean that this should not be described as fully independent human assessment.
No other individually assisted cases were identified in the submitted review.

## 2. Visual labels after unblinding

Counts refer to windows, not confirmed echoes or sources.

| Primary morphology | Candidate (n=60) | Control (n=60) |
|---|---:|---:|
| No clear structure | 1 | 47 |
| Finite transient | 37 | 6 |
| Persistent or rectangular | 12 | 4 |
| Multiple or complex | 2 | 0 |
| Ambiguous | 8 | 3 |
| Unreviewable | 0 | 0 |

59/60 candidates versus 13/60 controls received a label other than no clear
structure. However, the six transient-labelled controls explicitly describe
visible signals outside the central markers (B029, B039, B048, B066, B088, B097).
B008, an ambiguous control, likewise explicitly describes structure outside.
The labels are kept unchanged: the recorded primary morphology may describe the
surrounding context, whereas the graph measures only the central interval.
This is a protocol limitation, not evidence that the reviewer was wrong. A future
packet should require the primary label to refer to the central interval and
record context-only structure separately. No post-unblinding relabeling is used.

| Optional physical interpretation | Candidate | Control |
|---|---:|---:|
| Meteor-compatible | 18 | 1 |
| Other-signal-compatible | 8 | 1 |
| Indeterminate | 34 | 58 |

These are subjective compatibility labels, not physical ground truth. Across all
windows 92/120 were indeterminate. In particular, all 18 meteor-compatible
candidates cannot be counted as verified meteors. The sample cannot estimate
campaign-wide meteor purity, radio-interference contamination, sensitivity,
specificity or the shower's activity.

### Duration and band strata

| Stratum (20 pairs per duration) | Candidate finite transient | Candidate persistent/rectangular | Candidate meteor-compatible | Candidate other-compatible | Control no clear structure |
|---|---:|---:|---:|---:|---:|
| Short | 13 | 2 | 1 | 1 | 15 |
| Middle | 13 | 2 | 8 | 1 | 17 |
| Long | 11 | 8 | 9 | 6 | 15 |

| Band (30 pairs per band) | Candidate finite transient | Candidate persistent/rectangular | Candidate meteor-compatible | Candidate other-compatible | Control no clear structure |
|---|---:|---:|---:|---:|---:|
| Inside | 25 | 1 | 15 | 0 | 24 |
| Outside | 12 | 11 | 3 | 8 | 23 |

Among the ten long inside-band candidates, all ten were marked finite transient
and nine meteor-compatible. This is an interesting association with the frozen
band stratum, not physical identification and not justification for rejecting
all out-of-band signals. Assessments can be influenced by frequency and duration,
and the sample is intentionally stratified.

## 3. Frozen feature and support-graph replay

The standalone analysis wrapper uses feature version 0.3.0/schema 3 and
component version 0.1.0/schema 1 without modifying either. It verifies source
files, input ZIP, plan, exporter, all exported payloads, original event rows,
archive identity/time bounds and grid before measurements. The original
`review_long` flag is admitted only by the existing offline opt-in and all
previous quality gates are retained. The candidate's peak-frequency anchor is
also used for its matched control; the control has its own time grid and
continuous data. The graph returns instrumental time-frequency support regions,
not independent physical sources. The wrapper computes descriptive summaries
without fitting thresholds. It uses no classifier or artificial event in the logs.

119/120 windows pass the quality gate. H002 control B113 fails with
`incomplete_event` (5581 of 5591 clean central frames, both side coverages 1.0).
The paired graph analysis therefore withholds both H002 members while keeping
their visual labels. The candidate B037 was persistent/rectangular and marked
other-signal-compatible. The gate failure alone does not identify the cause of
the ten rejected frames. The original visual packet's frame availability and
the stricter graph clean-frame gate are different checks.

### Matched graph results

59 pairs have two admissible graph measurements, providing 147.307 s of central
grid exposure on each side. All counts below use these 59 complete pairs.

| Measurement | Candidates | Controls |
|---|---:|---:|
| At least one reported region (>=2 frames) | 59/59 | 43/59 |
| At least one reported region near matched peak | 56/59 | 8/59 |
| A reported region spanning all central frames | 41/59 | 1/59 |
| Median longest-region support (frames) | 14 | 2 |
| Median longest-region support fraction | 100% | 2.11% |
| Median central near-peak contrast (dB) | 18.05 | 4.02 |
| Single-frame regions (sum) | 3382 | 3465 |
| Exactly two-frame regions (sum) | 710 | 704 |
| Regions of three or more frames (sum) | 236 | 48 |
| All reported regions (sum) | 946 | 752 |

The candidate longest-region fraction exceeds its paired control in 57/59
pairs; two tie and none reverse. The median paired difference is 93.10
percentage points. Near-peak contrast is higher in 57/59 pairs (median paired
difference 14.79 dB). The longest-region difference persists by duration:
19/20 short, 20/20 middle, 18/19 long complete pairs favour candidates.
The long stratum contributes 130.368 s of the 147.307 s exposure, so pooled
region totals are strongly influenced by long windows. Contributions from
overlapping FFT frames and regions within one window are not independent.
The full region table also includes the graph-admissible candidate from H002;
it has 2292 reported rows and must not be summed directly to reproduce the
paired totals without filtering complete pairs.

The large difference in near-peak support and continuity is consistent with the
trigger detecting localized signal structure rather than only unstructured noise.
It is partly expected: windows are selected by detection and their central
boundaries and peak anchor come from that detection, whereas controls lack such
a trigger. A full-window support region therefore does not imply a persistent
external signal. Equally, a near-peak region is not proof of meteor origin.
Region counts alone are insufficient: one- and two-frame regions are common in
both groups. No inferential p-values are supplied, because of shared capture
conditions, heterogeneous strata and the trigger-conditioned design.

### Relation to the visual morphology

Single-window summaries by visual label exclude the assisted B001 only
(the other member of H041 remains in this particular non-paired descriptive
table). Quality-admissible candidate finite transients (n=36) have median longest
support fraction 100%, central near contrast 19.23 dB, and median number of
regions of at least three frames 1. Persistent/rectangular candidates (n=12)
have corresponding medians 96.2%, 16.63 dB, and 2.5 regions. Ambiguous candidates
(n=8) have median longest support fraction 100%. The two complex-labelled
candidates have a median 10.5 regions of at least three frames; n=2 is too small
for a reliable decision rule. In particular, central continuity does not
separate finite from persistent/rectangular candidates. This supports measuring
contextual persistence and shape separately rather than promoting a single
continuity threshold or raw region count to physical classification.

## 4. Sensitivity excluding assisted pair H041

| Measurement | Candidate | Control |
|---|---:|---:|
| Visual finite transient (59 windows each) | 36 | 6 |
| Visual no clear structure (59 windows each) | 1 | 46 |
| Visual meteor-compatible (59 windows each) | 18 | 1 |
| Near-peak reported region (58 graph-complete pairs) | 55 | 8 |
| Full-window region (58 graph-complete pairs) | 40 | 1 |
| Median near-peak contrast (dB) | 18.17 | 4.03 |
| Median longest-region fraction | 100% | 2.05% |

56/58 complete pairs favour the candidate on longest-region fraction, two tie.
The central descriptive result does not depend on B001.

## 5. Interpretation and next step

The candidate detector and frozen graph distinguish selected signal-bearing
windows from controls at this station and within this campaign. They do **not**
establish that such signals are meteoric. Controls are not guaranteed noise-only,
nor are the manually labelled shapes guaranteed to map uniquely to a physical
propagation mechanism. The same radio environment and selection design remain
shared by development and holdout. The held-out review provides useful evidence
for morphology extraction and for further study, but not a physical classifier
validation set. No tuning, classifier promotion, changes to the detector,
deployment or scientific admission are authorized by this run.

Recommended sequence:

1. Preserve the frozen review, source identity key and paired measurements.
2. Run a descriptive error/overlap audit of contextual persistence, drift and
   ridge/region shape **as development work**; do not optimize a rule on this
   holdout and then report its performance on the same holdout as validation.
3. For the next campaign use a newly frozen independent archive-disjoint packet,
   with separate central/context labels and a second blind reviewer where
   possible. Use adjudication separate from original labels and measure reviewer
   agreement.
4. Seek independent physical evidence such as coincident detections from a
   suitably configured independent station and other documented discriminants.
   Only then evaluate source-level decisions, allowing abstention.

## 6. Reproduction and evidence

The original holdout ZIP is retained separately; the result ZIP includes the
exact submitted labels and all returned tables, the pre-unblinding freeze
manifest, analysis script, both run manifests and this report. Source code must
match the SHA-256 fingerprints in the analysis manifests (not an arbitrary
current checkout). The observed component source fingerprint matches
`95109669dca69f1f031b2680a3f0abd748f8a8867b640b3db92664c0826abb13`.
The analysis ran using Python 3.12.16 and NumPy 2.3.5. Two fresh executions
produced byte-identical copies of all seven non-run-manifest output files.

```text
Holdout ZIP SHA-256:
78d0890913204a48cb918ca41237b573898803ef9375b4a33fb71cc24a63da6b
Frozen selection plan SHA-256:
1a989545d1f7544cc324029a59964b37ecc21bb16e3925737b3608842c8b62a1
Exporter SHA-256:
0c3d059d8d5121081c98557d07fbc4400109ec3e30835fa6569e63557d89511a
Original labels SHA-256:
9158da2fa7a7d5d6ef75450cbc78a3e011c17dedef4fa8d1b7e0b74820a7d31a
Analysis wrapper SHA-256:
2f392c5411b4546cd19ea2741cd2b4ae8616a230935a9de496244fec0565f3c8
```

From an environment with the result bundle unpacked, run (replace the paths):

```powershell
python -B analyze_ursids_blind_holdout.py `
  --input C:\repos\ursids-blind-holdout.zip `
  --labels ursids-blind-review-labels.csv `
  --freeze label_freeze_manifest.json `
  --repo C:\repos\meteor-graves `
  --output replay-run01
```

Use a new output directory. Review `analysis_manifest.json` for hashes and
unchanged parameters; only run-time metadata may differ between identical
runs. `summary.json` contains all strata, the paired sensitivity and group
statistics; `windows_joined.csv` contains the unblinded labels and metrics;
`pairs.csv` is the matched comparison; `quality_gate_features.csv` contains
the original gate outputs; `regions_joined.csv` contains the reported regions.
Preserve the original archive bundle and retain unblinded evidence separately
from any future reviewer packet.
