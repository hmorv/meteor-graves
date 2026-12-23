# Frozen classifier v0.2.0: held-out candidate comparison

**Record:** heldout-run01 / blind-heldout-run01, 23 December 2026.

**Status:** completed exploratory candidate-only evaluation against a blind
AI-assisted visual reference; not independent expert validation or a release
gate for physical meteor detection. The sample is retired from independent
evaluation of any subsequent version once its outcomes inform development.

## Inputs and protocol

The maintainer ran the frozen v0.1.0 morphology, context and combined tools
and the v0.2.0 refinement on three stable copies of stopped detector 1.1.1
sessions, distinct from the two earlier development sessions. The sessions
ended after acquisition queue overflow/restart; a closed copy does not imply
a clean acquisition shutdown. None was used to select the frozen v0.2 rules.

| Session (UTC start and suffix) | Candidates | v0.1 meteor_like | v0.2 meteor_like | Changed |
|---|---:|---:|---:|---:|
| 20261222T023057Z_9276eb | 580 | 82 | 156 | 74 |
| 20261222T193317Z_2b81f0 | 109 | 18 | 31 | 13 |
| 20261223T013512Z_7328ea | 247 | 41 | 71 | 30 |
| Total | 936 | 141 | 258 | 117 |

The full paired population has 44 carrier-like suggestions in both versions,
751 unknown in v0.1 and 634 unknown in v0.2. All 117 changes are unknown to
meteor-like (107 decay hints and 10 strong very-short hints). These are
candidate counts, not counts of physical meteors or rates.

A deterministic stratified random sample (seed 20261223) was prepared from
the completed comparison tables. The four mutually exclusive strata,
population sizes and sample sizes are listed below. The private key with
session/event identities, suggestions and hashes was withheld during
visual review. The reviewer saw pseudonymous event spectrograms and event
windows only, not the classifier output or absolute event timestamps.
Review labels and individual notes were saved before the key was supplied.
The review was performed by the same AI assistant involved in classifier
development, not by an independent human expert. The label
`meteor_probable` means visually compatible, not confirmed physical origin.

The 100 image SHA-256 values were checked against the key; all matched.
The review IDs were unique and matched the key exactly; session/event
identities were unique. The saved visual review hash was checked before
joining. The refinement comparison CSV hashes were checked against their
manifests. Source NPZ bytes were not independently replayed for this
evaluation. Original acquisition files and frozen classifier code are not
changed by this record.

## Observed results

| Stratum | Population | Sample | meteor_probable | unknown | carrier |
|---|---:|---:|---:|---:|---:|
| Retained meteor_like | 141 | 25 | 24 | 1 | 0 |
| Promoted unknown to meteor_like | 117 | 40 | 37 | 3 | 0 |
| Retained unknown | 634 | 25 | 11 | 13 | 1 |
| Retained carrier_like | 44 | 10 | 0 | 3 | 7 |
| Total | 936 | 100 | 72 | 20 | 8 |

No sample was unreadable or assigned aircraft/broadband RFI. This does not
establish their absence in the population. Do not treat unknown as a
confirmed negative.

Counts by suggestion and visual reference (columns in the order
meteor_probable, unknown, carrier):

| Version | Suggestion | meteor_probable | unknown | carrier |
|---|---|---:|---:|---:|
| v0.1 | meteor_like | 24 | 1 | 0 |
| v0.1 | unknown | 48 | 16 | 1 |
| v0.1 | carrier_like | 0 | 3 | 7 |
| v0.2 | meteor_like | 61 | 4 | 0 |
| v0.2 | unknown | 11 | 13 | 1 |
| v0.2 | carrier_like | 0 | 3 | 7 |

Exact category agreement maps meteor_like to meteor_probable, carrier_like
to carrier, and unknown to unknown. This is descriptive agreement, not
physical truth or sensitivity/specificity.

| Metric | v0.1 | v0.2 |
|---|---:|---:|
| Unweighted exact category agreement | 47/100 | 81/100 |
| Visual agreement among meteor-like suggestions | 24/25 (96.0%) | 61/65 (93.8%) |
| Share of visually probable sample suggested meteor-like | 24/72 (33.3%) | 61/72 (84.7%) |

37/40 (92.5%) of sampled promotions were visually compatible; three were
unknown and none was labeled carrier. The result supports further testing
of the v0.2 rules but does not establish a physical false-positive rate.

### Design-weighted descriptive estimates

The sample deliberately overrepresents changed suggestions. For each
stratum use weight N_h/n_h (population/sample size); sum weights for the
desired reference/suggestion combination and divide by the sum of weights
in the relevant denominator. The weights sum to 936. Fractional weighted
counts are estimates, not observed counts.

| Metric | v0.1 | v0.2 |
|---|---:|---:|
| Estimated category agreement over the 936 candidates | 53.91% | 64.54% |
| Estimated visual agreement among meteor-like suggestions | 96.00% | 94.41% |
| Estimated share of visually probable candidates suggested meteor-like | 25.90% | 46.62% |

These point estimates describe the sampled candidate population against the
same subjective reference. No interval accounting for observer uncertainty
or dependence between candidates is provided. They do not measure detector
efficiency (non-triggered windows were not sampled), meteor flux, optical
ZHR or attribution to the Ursids. Event fragmentation, receiver frequency
calibration, common systematic interference and coverage interruptions
remain unresolved.

## Diagnostic follow-up (development only)

Of the 25 retained unknowns, 11 were visually probable. Breakdown by the
frozen v0.2 reason:

| Reason | Sample | meteor_probable | unknown | carrier |
|---|---:|---:|---:|---:|
| insufficient_clean_evidence | 8 | 8 | 0 | 0 |
| ambiguous_extended_morphology | 11 | 3 | 8 | 0 |
| possible_persistence_or_fragmentation | 5 | 0 | 5 | 0 |
| retained_v1 | 1 | 0 | 0 | 1 |

Cross-check of the eight insufficient-clean-evidence records with the
original derived morphology/context/refinement CSVs:
- All eight have pre/post continuous-context coverage 1.0 and
  `no_specific_context_pattern`.
- All eight have median strong-bin counts above the v0.2 maximum of five
  (range 5.5–15.0).
- Two have localized fractions of 0.5, below the required 0.8.
- Five have near-peak excess below 20 dB, the later promotion threshold.
- All are very short (2–5 event frames, 0.0427–0.1067 s).
- Across all 936 candidates, 172 have insufficient-clean-evidence reason;
  146 of those have exported median strong-bin counts above five.

The current width gate counts all strong bins in a frame across the
archived analysis band. It is not the width of one connected spectral
trace. The observed gate failure does not prove a false rejection: a
brief wide-band disturbance, coincident noise or a genuine short echo
can all raise this statistic. Other cleanliness conditions may fail as
well and are not all identifiable from exported features alone.

## Proposed v0.3 investigation — not implemented

1. Preserve all v0.1/v0.2 source hashes, settings, outputs and prior review
   labels. Do not alter the acquisition service or detector configuration.
2. On desktop closed copies, add a separate diagnostic that records each
   cleanliness gate independently, actual valid/broadband context and
   connected strong-bin width around a time-localized ridge versus total
   strong-bin count. Recheck the eight cases against the event NPZ; include
   other unknowns, all available control categories and synthetic examples.
3. Study frequency-drifting short transients separately from broad impulses,
   multiple simultaneous carriers, noise maxima and fragmented/persistent
   tracks. Do not simply increase the global width limit or lower the peak
   threshold until these alternatives have been evaluated. Retain the
   persistence, gap and archive-integrity safeguards.
4. Freeze any new rules and tests before examining a new independent
   session-level holdout. The present three sessions become development
   data for v0.3; do not reuse them for its independent evaluation.
5. Predeclare sample design, comparison metrics, unknown policy and
   acceptable trade-offs. Include non-triggered windows for separate
   detector performance investigation and obtain independent human review
   of a blind sample; report disagreement rather than overwriting either
   reviewer. Compare identical candidates against the frozen versions.

No acquisition or scheduled reporting deployment is implied. A subsequent
classifier must write separate outputs and preserve review labels and
scientific exposure/rates.

## Private reproducibility artifacts

Keep the following files with the campaign archive outside public Git.
SHA-256 checksums identify the exact inputs and joined output:

| Artifact | SHA-256 |
|---|---|
| classifier-heldout-run01.zip | c8d26be53796f98033e7081db490fcd10b2f4b4c7e931d07316c615e56e407c2 |
| blind-heldout-run01.zip | bd22bc8efe223ee46722f57ad117e4e44ad209e770e893097d21223c8746e8f6 |
| blind-heldout-review-ai-run01.csv | 4574a18e0619304d918cb214dc77411a9fc1de29ba3b9baf2465f943b9a98a4e |
| blind-heldout-key-run01.csv | 79fc8eeeb12aff91d33c85a1cfc0c26be0d1e8290ac4434bd12d3a9d252b4ceb |
| blind-heldout-comparison-run01.csv | b8f34839d300c3314527e1b5540e95dedc966b9ab37df3ef06ee5848ffadd30b |
| classify_v2.py (frozen) | 09896e170b0ac8843ca4734dea89d49d152f35a65056f2b813bab3a914d08c5d |

Preserve the sample preparation script, original closed session copies,
upstream outputs and manifests as well. Hashes identify bytes, not
physical truth or observational authenticity.
