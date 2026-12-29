# Offline morphology classifier — design proposal

**Project:** Meteor GRAVES — EA6AJT (JM19HN)  
**Status:** Proposed; not implemented or validated by this document  
**Design revision:** 0.1.0  
**Date:** 2026-12-29

## 1. Purpose and scientific limits

The live detector identifies changes in the received spectrum compatible with
candidate echoes. This offline component evaluates the morphology and quality
of those candidates using recorded spectral context. It does not change the
acquisition process, re-detect events, identify a physical source with certainty,
or confirm individual meteors or shower membership.

A radio signal may be produced by meteor scatter, a different moving reflector,
another transmitter, local RFI, or an instrumental artefact. Even a localized
transient with a changing Doppler trace and a narrowband tail is not unique to a
meteor. The classifier must therefore retain uncertainty, competing evidence
and abstentions rather than force a binary meteor/non-meteor decision.

Use the terminology and scientific limits in `scientific-methodology.md` and
the input semantics in `data-format.md`. This proposal extends those documents;
it does not replace them.

### Motivation from the Ursids 2026 campaign

In the frozen observation snapshot ending 2026-12-29 at 11:08:28 UTC:

- The detector recorded 6,346 candidates in 24 production sessions.
- 5,529 candidates had peak apparent Doppler within the exploratory interval
  -402.19 to -332.19 Hz. This concentration is not itself a valid RFI veto.
- A preliminary AI-assisted visual review covered 120 candidates and 12 control
  windows. Sixteen cases showed a sweep followed by a finite trail-like feature;
  thirteen of those were inside the exploratory band. Eleven cases showed
  persistent multitone morphology. Twenty-eight candidates across the full
  snapshot shared three nearly identical recorded durations around 15.23 s.
- Those observations motivate features and test cases; they do not establish
  ground truth, a physical meteor count, a statistically representative sample,
  or classifier accuracy. The whole inspected Ursids snapshot is exploratory
  development evidence, not an independent holdout.

See the campaign analysis and review exports and the separately preserved
preliminary review CSV. Keep exact source identifiers and hashes in any run
that uses these data.

## 2. Scope and output contract

### In scope

1. Read existing production candidate records and continuous spectral archives.
2. Extract versioned, deterministic numerical features from the original arrays.
3. Record morphology flags and competing evidence, including missing evidence.
4. Suggest an interpretation only when the evidence is sufficiently strong and
   consistent with a frozen rule set.
5. Produce review queues, diagnostics, and exposure-normalized **candidate**
   statistics, with provenance.

### Out of scope

- Any change to thresholds, acquisition, gain, FFT, calibration or the live event
  segmentation algorithm.
- New event detection, reconstruction of missing data, recovery of raw IQ or
  phase, automatic timestamp repair, and automatic meteor trajectory inference.
- Automatic confirmation of meteor origin, classification as a specific shower,
  estimated meteoroid mass, height, speed, or conversion to optical ZHR.
- A universal frequency or duration blacklist based on the current campaign.

### Three separate output layers

| Layer | Meaning | Example |
|---|---|---|
| Data quality | Whether the observation is usable for a particular feature or decision | `complete`, `partial_context`, `unassessable` |
| Observed morphology | Multi-label evidence measured from spectra | `localized_transient`, `sweep_to_tail`, `persistent_tone`, `multitone_comb` |
| Provisional interpretation | Evidence-based suggestion, not physical ground truth | `meteor_compatible`, `persistent_emission_like`, `unknown`, `mixed` |

Keep a manual review label separate from the automated suggestion and preserve
the existing review vocabulary: `meteor_probable`, `aircraft`, `carrier`,
`broadband_rfi`, `unknown`. Do not create a `meteor_confirmed` automatic class.
Only a separate, documented independent confirmation procedure could justify
that term.

No probability or numeric confidence score is exposed in v0.1. An unvalidated
heuristic score is not a probability that a meteor occurred.

## 3. Processing architecture

```text
Immutable observations + frozen inventory
    |
    v
Read-only session / archive adapter
    |-- integrity audit and missing-data flags
    v
Context extraction around each existing candidate
    |
    v
Versioned spectral feature extractor (pure functions)
    |-- morphology and quality feature records
    v
Conservative rule evaluator (separate, versioned configuration)
    |-- evidence for alternative interpretations
    |-- conflict detection / abstention
    v
Derived analysis run + independent manual review
    |
    v
Matched-UTC exposure-normalized comparisons (exploratory until validated)
```

The feature extractor must be testable without receiver hardware, live services,
the rule evaluator or a GUI. Its results must not depend on the predicted shower
period. The rule evaluator consumes the feature schema rather than opening the
source archives itself.

Before implementation, inspect the current development branch for existing
offline classification, report, archive-reader and review utilities; reuse their
stable interfaces rather than creating duplicate parsers or pipelines. Suggested
module names below are logical responsibilities, not an assertion about the
current repository contents.

## 4. Input and integrity requirements

### Inputs

- `session.json`: detector version, sampling rate, FFT parameters, hop, frequency
  grid and reference, site and hardware provenance.
- `events.csv`: session + event ID, recorded start/end UTC, reported duration,
  peak-bin spectral excess, apparent peak/min/max Doppler, trigger hits, quality,
  segment and event archive reference when available.
- `spectra/S*.npz`: timestamps, spectral power, apparent Doppler grid, valid,
  broadband, segment and per-frame noise information (where present).
- Frozen analysis/inventory manifest, explicit session and time inclusion rules,
  known clock-step exclusions, and optional human review data.
- Any external corroboration must be imported separately with its own provenance.

Use the pair `(session_id, event_id)` as the immutable key. Candidate IDs are not
globally unique. Read closed, atomically published NPZs only and never alter
original observations. Verify array lengths, shape, dtype, finite axis values,
frequency grid, valid flags and segment/timing boundaries. Accept historical
schema variations only through documented adapters; absent values remain null.

For a live snapshot, record its exclusive UTC cutoff and the frozen list of
source files before reading. Do not mix newer archives into an earlier run.
Record event CSV digests, source archive inventory and checksums/provenance of
the archives actually used (prefer one hash computation per unique archive).
Log malformed entries, missing paths, overlaps, gaps, changed files and all
reasons for skipping/abstaining. A partial input is not a clean negative.

### Context windows

Use the recorded event start/end when these are present and validated. Preserve
reported detection duration as a separate quantity. Do not infer physical trail
lifetime from CSV duration. Use nominal frame timestamps and split at
acquisition discontinuities; never interpolate across gaps or segments.

Initial proposed context: 15 s before event start and 15 s after event end,
matching the review export. Add a configurable longer context (e.g. 60 s on each
side) for persistence/recurrence diagnostics where the existing files permit.
Allow a guard interval around the event when estimating the background; the
guard is a development configuration parameter, not a physical threshold.

Measure pre-event and post-event coverage separately. Proposed initial quality
gate: at least 95% of requested valid exposure on both sides for an automated
persistence decision, with no overlapping timestamps or unhandled acquisition
boundary through the event. Feature-specific gates may differ. This is an
engineering starting value to test and freeze before evaluation, not an
empirically established scientific threshold. A recorded event may remain
reviewable even where a particular automated decision must abstain.

Honor valid/broadband masks, the original time reference, and explicitly known
clock incidents. Do not silently clamp overlapping exposure or set missing
features to zero.

## 5. Spectral representations and measurements

All features are computed on the numerical NPZ arrays, not PNG pixels. The
continuous archive stores quantized power spectra, not raw IQ. With 192 kS/s,
the reference FFT is 16,384 points, Hann window and 4,096-sample hop:
11.71875 Hz/bin, 21.333 ms hop and approximately 85.33 ms analysis window.
Adjacent overlapped frames are not independent observations. Use actual
per-session metadata, not hardcoded reference values.

Let P(t,f) = power_db_x10(t,f)/10. If the per-frame noise estimate N(t) is
available and valid, compute R(t,f) = P(t,f) - N(t). If a documented fallback is
used for visualization or a feature, flag it explicitly (e.g. robust
contemporaneous frequency median). Do not equate R with the adaptive per-bin
SNR/trigger excess used by the live detector.

In addition, estimate a robust per-frequency context baseline B(f) from eligible
pre-event context and, separately, post-event context. The differential view
D(t,f) = R(t,f) - B(f) measures local changes; the original noise-referenced view
R is retained so a persistent line is not erased by baseline subtraction.

Use configurable diagnostic masks (proposed sensitivity checks at 6, 9 and
12 dB above the chosen reference). These are *feature-extraction* parameters,
not the detector threshold or proven false-alarm probabilities. Do not use
them as final classification cutoffs without development and holdout
validation. Record the chosen mask/reference and feature availability. Reject
non-finite or insufficient data rather than fabricating a baseline. Preserve
units (Hz, seconds, dB, fractions) and precision.

## 6. Feature families

### A. Quality and coverage

- Valid seconds and fractions during event, pre-context and post-context.
- Frame count, frequency-bin spacing, hop duration, FFT-window duration,
  broadband-veto fraction, segment/clock discontinuity flags.
- Exact source archive references, clipped spectral/time boundaries and
  baseline/fallback flags.
- Availability/eligibility of each feature and reason for missing values.

### B. Signal occupancy and localization

- Estimate signal support using an explicit diagnostic mask in time-frequency
  space near the reported event, allowing connected components and ridges to
  extend beyond the initial narrowband neighborhood when justified.
- Measure pre-event, event and post-event occupancy separately:
  `occupied_valid_frames / eligible_valid_frames`. For a narrowband feature,
  measure occupancy of the aligned peak-frequency neighborhood and its
  continuation; record the actual neighborhood width in bins/Hz.
- Contrast of event power vs robust pre-event background, occupied bandwidth,
  temporal extent, peak/median level and signal-to-context contrast.
- Check nearby components and other frequencies, including unrelated
  simultaneous signals. Persistence elsewhere in the spectrum is not enough
  to reject the candidate.

### C. Temporal morphology

- Rise and decay measures, temporal asymmetry, finite duration of the connected
  signal support, fragmentation, multiple components, and whether the feature
  extends beyond the recorded event.
- Measure power evolution using noise-referenced levels and explicitly defined
  eligible frames, with saturation/clipping flags where detectable.
- Characterize flat plateaus with robust spread, onset/ending sharpness and
  frequency stability. Do not exclude a signal merely for being long; genuine
  meteor-associated echoes may be short or long.

### D. Frequency ridge and sweep-to-tail morphology

- Track supported contiguous time-frequency components rather than choosing an
  unconditional strongest bin in every frame. Permit both sweep directions.
  Evaluate multiple components and report unsuccessful/ambiguous tracks.
- Extract robust slope (Hz/s), frequency excursion (Hz), curvature or piecewise
  slope change, fitted residuals, support/continuity, and number of usable
  frames. Use the actual time axis and grid; no fit across acquisition gaps.
- Estimate a finite narrower or more stable portion following a rapid sweep,
  including its onset, duration, frequency spread, contrast and whether there
  is a genuinely preceding supported sweep. Label this `sweep_to_tail`.
- Account for finite FFT-window resolution and overlap. Require adequate
  time-frequency support for a slope or piecewise fit; an isolated two-frame
  peak is not resolved independent evidence of a head echo. Short localized
  pulses remain a legitimate morphology but may be unassessable for other
  features.
- Never translate apparent Doppler directly into meteoroid velocity. Absolute
  offset and sweep sign are not meteor-class requirements.

### E. Persistent emissions, multitone patterns and broadband disturbances

- Measure aligned narrowband support before and after the candidate, including
  continuity and modulation. A stable line that is present before and after
  the event is stronger evidence of persistence than a tail after onset alone.
- Identify simultaneously occupied, separated narrow peaks persisting in the
  context. Measure number of components, spacing, spacing regularity, and
  overlap with the candidate. A regular multitone comb is a diagnostic pattern,
  not proof of a particular transmitter or RFI source.
- Measure fraction of bins with simultaneous excess, time-local broadband
  signatures and detector veto flags. Keep the logged veto and the offline
  morphological feature separate.
- Identify long sloping traces extending beyond the trigger window. Such a
  trace is compatible with a moving reflector, but does not identify an
  aircraft or satellite.

### F. Cross-event recurrence (separate diagnostic stage)

Compare repeated durations, bandwidths, frequency step patterns, recurring
time intervals and spectral templates within appropriately grouped observations.
Group likely fragments/related detections into an episode for evaluation so
that repeated signals do not create misleading independent examples.

Do not use the discovered 15.23 s duration or a particular apparent-Doppler
range as a universal class rule. Candidate recurrence is supporting evidence
only, combined with within-event morphology and quality. Learn or freeze
recurrence criteria on development records, and avoid using future holdout
labels or shower timing to determine them.

Use absolute frequency, UTC hour/date, shower period, receiver identity and
detector version for diagnostics, provenance and stratification, not as direct
meteor/non-meteor predictors in the initial classifier. Validate behavior under
frequency translations and different compatible sample grids.

## 7. Conservative rule evaluation (proposed v0.1 behavior)

Morphology flags may coexist. Each rule produces a reason code, supporting
measurements, conflicting evidence, and a distinct recommendation. The rule set
is frozen and identified by a configuration digest before its evaluation.

| Suggested interpretation | Supporting evidence | Required caution |
|---|---|---|
| `meteor_compatible` | Well-supported localized transient with no aligned pre-existing persistent feature; especially a resolved sweep-to-tail pattern or coherent finite echo evolution | If significant competing RFI/reflector evidence or missing critical context exists, abstain. Not a confirmation or shower assignment. Do not require a head echo for all meteors. |
| `persistent_emission_like` | Aligned narrowband persistence across pre/post context or persistent multitone structure connected to the trigger | Do not reject a separate superposed localized transient. Unknown physical transmitter. |
| `rectangular_tone_like` | Flat, abrupt, stable finite tone plus independent recurrence evidence | Duration alone never sufficient; genuine long echoes are possible. |
| `moving_reflector_like` | Extended coherent frequency drift beyond the detector event or other sustained moving-scatter evidence | Aircraft/satellite identification requires independent corroboration. |
| `broadband_disturbance_like` | Time-coincident spectral disturbance across a broad range of bins, with relevant context | May coexist with a localized echo; do not infer source from the veto alone. |
| `mixed` | More than one incompatible or superposed explanation supported | Preserve components and request review. |
| `unknown` | Inadequate or conflicting evidence, including isolated small/weak transients | No forced negative classification. |
| `unassessable` | Required data missing or invalid for the decision | Keep original candidate and quality reasons. |

Initial numeric thresholds must be developed transparently from test fixtures
and review evidence, then frozen before held-out evaluation. Rule selection
must prioritize low unjustified attribution and explicit abstention, not
maximize the apparent meteor count or manufacture a shower peak. Until a rule
set has passed the agreed validation gates, export features and descriptive
flags only; interpretation suggestions must be marked experimental.

## 8. Derived files and reproducibility

Use a new non-existing analysis directory outside the original data tree:

```text
analysis/<analysis-run-id>/
  manifest.json
  features.csv
  decisions.csv
  candidate_quality.csv
  issues.csv
  review_queue.csv
  hourly.csv
  summary.json
```

- `features.csv`: one record per source candidate, feature-schema version,
  source key, numerical measurements and explicit nulls.
- `decisions.csv`: source key, rule version, suggestion, morphology flags,
  evidence/reason codes, conflicting evidence, abstention and quality state.
  No overwrite of original/manual labels.
- `candidate_quality.csv`: coverage and feature availability, input paths,
  timing/segment issues and eligibility.
- `review_queue.csv`: auditable selected candidates/controls, randomized review
  IDs, selector, stratum size/seed and separate review data.
- `hourly.csv`: raw count, assessable count, morphology/interpretation counts
  and unknown/mixed/unassessable counts with valid exposure. Keep denominator
  definitions and eligible candidate population aligned. Do not divide by zero
  or convert counts to ZHR; use the existing 45 minute criterion for matched
  hourly campaign comparisons and honor known time exclusions.
- `manifest.json`: source snapshot and evidence hashes, session versions,
  feature/rule configuration/schema digests, code commit, environment,
  selection/validation split, execution UTC, excluded intervals, complete
  inventory and output checksums.
- Record every source candidate exactly once in the output, including failures.
  Stable output ordering, deterministic tie-breaking, explicit units and
  stable missing-value semantics are required.

Candidate classification is conditional on detection by the existing live
algorithm. It cannot characterize missed meteors or detection efficiency by
itself. Non-triggered windows are separate control records and not guaranteed
negative examples.

## 9. Validation strategy

### Gate A — numerical and software verification

Create independent synthetic spectral fixtures, with known inserted components
and documented timing/frequency grids. Include multiple deterministic seeds and
a sweep over realistic amplitudes, durations, slopes, signs, noise levels and
background conditions. Test at least:

- Noise only, short weak and strong transients, smooth finite decay, long
  variable finite echoes, both sweep directions and sweep-to-tail structures.
- Persistent single tone with transient power variation and regular multitone
  comb; simultaneous localized transient over a persistent signal.
- Rectangular tone, long drift, repeated/fragmented detections and broadband
  disturbance; no forced causal labels for ambiguous cases.
- Frequency translation, different valid frame-hop/grid values, low or absent
  noise reference, insufficient support and missing arrays.
- Exact boundaries, overlapping archives, clock steps, invalid/warm-up frames,
  missing context, truncated files, non-finite values and mixed sessions.
- Deterministic results, one output row per input candidate, explicit
  abstentions, no source modification, and bounded cache/memory usage.

For synthetic fixtures, assess known component recovery and erroneous
morphology flags. Do not present synthetic component accuracy as physical
meteor classification performance. A compatible meteor-like synthetic trace
can test the expected behavior of a feature, not establish real detection
efficiency.

### Gate B — development review

Use the existing 132-window export only as exploratory development data:
72 original stratified candidates, 48 targeted diagnostic candidates and
12 windows with no overlapping recorded event. Do not combine them into a
population-representative labeled sample; the control windows may contain
untriggered signals. Preliminary AI annotations are hypotheses, not truth.

Have human reviewers independently inspect full-resolution plots and relevant
continuous context, blind to shower date and classifier suggestion where
practical. Record reviewer ID, morphology, alternative explanations,
interpretation, confidence and quality. Preserve disagreement and adjudication.
Create a review subset by stratified sampling across SNR, duration, apparent
frequency, UTC hour, receiver/session and detection conditions. Retain
inclusion probabilities/stratum sizes if estimating population proportions.

### Gate C — independent evaluation

Freeze feature definitions, decision rules, thresholds and the evaluation
protocol before inspecting a separate holdout. Keep related spectral episodes
and overlapping windows together; split by contiguous time blocks or sessions
rather than randomly splitting near-identical events. Prefer newly acquired
sessions/campaigns for holdout; the already inspected Ursids data are not an
independent test set.

Report extraction completeness, inter-reviewer agreement, class support,
confusion against adjudicated review labels, per-class precision/recall and
abstention/coverage, uncertainty and failure examples. Distinguish performance
conditional on a suggestion from performance over all candidates. Use
grouped/blocked uncertainty estimates where clustering warrants it. For
population estimates use the sampling design or an appropriate weighted
estimator; targeted examples are diagnostic only. This evaluates agreement with
the review reference, **not accuracy against physically confirmed meteors**
unless independent origin labels exist.

Report separate results on known controlled/synthetic positives and negatives,
as well as operational unknown cases. Set minimum acceptance criteria and
required sample sizes before opening the holdout, based on the measured pilot
and scientific use case. Do not infer an error rate from a handful of examples
or tune the class rules to increase a shower peak.

### Gate D — independent physical evidence and diagnostic experiments

The primary station is a single passive receiver; resolved morphology is not
unique physical attribution. Work toward independent origin evidence without
interrupting production:

- Independently calibrate frequency near the monitored range with a known,
  stable reference and appropriate receiver protection. Preserve calibration
  uncertainty. Do not calibrate on an uncertain meteor candidate.
- Use a separate, validated SDR/antenna chain for simultaneous observation,
  with time and frequency calibration and documented sensitivity differences.
  Verify adequate power/stability first. Co-located agreement supports signal
  reality but does not by itself establish meteoric origin.
- Using only the separate test receiver, compare antenna and terminated-input
  measurements or nearby off-carrier control channels to investigate local or
  receiver-internal artefacts. A negative terminated-input test alone cannot
  rule out external RFI.
- Where available, seek corroboration from independent radio stations and/or
  optical networks, checking timing error and compatible observation geometry.
  A timestamp coincidence alone is insufficient; an absent coincidence does
  not disprove a meteor because stations sample different volumes and have
  different sensitivities.
- For suspected aircraft, use independent traffic/trajectory evidence where
  available, with time and geometry consistency. Missing traffic records do
  not prove meteor origin.

Only after independent evidence and predefined confirmation criteria should a
reviewer use a confirmed physical label. Keep these records separate from the
automated classifier.

## 10. Implementation sequence and gates

1. **Repository audit**: inspect existing offline classifier/analysis utilities
   and their tests, identify reusable archive reader and event schema. Establish
   separate development branch/worktree. Do not change production.
2. **Phase 1 — features only**: implement read-only context and quality adapter,
   pure morphology feature functions, deterministic synthetic tests, versioned
   CSV/JSON outputs. Run a small frozen subset first, then the 132 review
   windows on real archives. Inspect measured features vs visual evidence.
3. **Phase 2 — experimental rule evaluation**: add reason-coded, conservative
   morphology flags, conflicts and abstention. Compare with independently
   reviewed development records; freeze parameters. No training on unverified
   AI labels alone.
4. **Phase 3 — campaign reanalysis**: apply the frozen experimental rule set
   offline to all 6,346 snapshot candidates, with quality and separate
   interpretation counts. Treat this as retrospective exploratory results,
   because the campaign informed the design.
5. **Phase 4 — independent evaluation**: acquire future data without changing
   the primary detector solely to fit labels, evaluate frozen rules on a
   separately reviewed holdout (e.g. a later campaign with compatible
   settings), and document failures, abstentions and uncertainty.
6. **Optional later supervised model**: only after obtaining enough reliable
   multi-session labels and a defensible held-out protocol, compare a
   transparent statistical baseline or learned model with the rules. Retain
   features, quality checks, abstention and independent confirmation procedure.
   Do not assume a neural network resolves causal ambiguity.

For Raspberry Pi work, prefer copied closed archives when practical. Otherwise
run bounded one-archive-at-a-time I/O and low-priority offline analysis; monitor
acquisition health and stop the analysis if it compromises production. A
background job is not risk-free simply because it has low process priority.

### Acceptance for the first implementation

- No changes to the acquisition configuration, files, service or detector
  behavior; derived results are written to a new directory.
- Regression tests on supported Python environments pass, including UTC and
  schema edge cases; deterministic results and audit trail are verified.
- Features are reproducible on a frozen fixture and documented real input
  subset; nulls and quality gate reasons are explicit.
- All selected records are accounted for; unresolved/missing inputs are not
  counted as negatives.
- Full real-data classification and performance claims remain blocked until the
  subsequent evaluation gates have been passed.

## 11. References

- International Meteor Organization, *Handbook for Meteor Observers*,
  Chapter 6, Radio meteor observations.
  https://www.imo.net/files/books/Handbook_for_meteors_observers.pdf
- International Meteor Organization, Radio Observations.
  https://www.imo.net/observations/methods/radio-observation/
- BRAMS (Royal Belgian Institute for Space Aeronomy), Radio Meteor Theory.
  https://brams.aeronomie.be/more/radio-meteor
- BRAMS, Automatic Detection (including documented false detections of
  aircraft and the use of labeled spectrograms).
  https://brams.aeronomie.be/data/data-analysis/automatic-detection

These references support general methodology and known limitations; the rules
and proposed initial parameters in this design are project-specific hypotheses,
not validated parameters transferred from another observing network.
