# Experimental offline candidate classification

Status: three analytical milestones (each version 0.1.0), experimental dashboard integration and independent v0.2.0 comparison. Not a validated
meteor classifier. No change to acquisition, live candidates, review
decisions, dashboard, daily statistics or production services.

## Usage

The implementation files now reside in `meteor_graves/analysis/`.
The frozen classifier, diagnostic and observation-helper bytes and SHA-256
values are unchanged. Existing root-level commands below continue to work;
the corresponding `python -m meteor_graves.analysis.<module>` commands
also work from the checkout root. Use a complete checkout so the legacy
imports and their actual implementations remain together.

Use a **stable copy of a closed session** on a separate computer. Preserve
its original data and checksums. The CLI requires explicit acknowledgement
of this assumption; it cannot establish that a source is closed. Interrupted
but no longer changing sessions may be analyzed. Do not run it on the active
campaign Pi.

```bash
python classify.py --session copied-sessions/SESSION_ID --closed-copy --output-dir analysis/SESSION_ID-run01
```

A new output directory outside the source session is mandatory. Existing
outputs are never overwritten. The CSV and manifest are independent of
the original events.csv and review/manual_review.csv. A missing or unreadable
event archive produces an unknown suggestion with a reason; malformed event
tables or duplicate identities abort rather than silently dropping rows.
Explicit --allow-simulation is required for synthetic sessions; never combine
them with field results. Supported source versions are 1.0.0, 1.1.0, 1.1.1
and experimental 1.2.0-dev with compatible arrays (see the compatibility
section below). This is format compatibility, not scientific parity.
Campaign reporting has stricter closed-session admission rules.

## Method and limitations

Only the event NPZ is loaded. It contains limited context (typically around
two seconds before onset and up to the release interval afterward).
Continuous spectra are addressed by the independent context tool below;
robust aircraft association, fragmentation validation, non-triggered windows
and dashboard integration remain future milestones.
No raw IQ, physical meteor lifetime, calibrated SNR, velocity or shower
membership can be recovered. The method is a triage aid, not admission
or rejection of a physical meteoric origin.

Validate array types, frame dimensions, frequency and temporal spacing,
validity of the event frames, segment identity and agreement with the event
start/end. Reject discontinuous or incompatible inputs. Compute power
excess from quantized bin power divided by ten minus archived global noise;
this is not the detector's original adaptive per-bin SNR.

The thresholds below are provisional and intentionally not optimized on
the campaign. All are recorded in the manifest (other fixed code rules
are identified by the classifier version and source hash).

- A strong cell exceeds or equals 8 dB above the archived global noise.
- Analyze valid frames inside the event, and up to 0.5 s of context on each
  side. Minimum clean context is 0.4 s before and 0.15 s after; recorded
  broadband-veto frames in that context prevent a positive transient/carrier
  suggestion.
- The near-peak band comprises the nearest bin to the original peak frequency
  and two bins on each side.
- Occupancy is the fraction of context frames containing a strong cell in the
  near-peak band; unavailable values are blank in CSV.
- Localized fraction is the fraction of event frames whose strongest bin is
  within the near-peak band and exceeds the strong-cell threshold.
- A broad event frame has at least 20% strong bins or the stored broadband
  veto flag. Median strong occupied Hz is strong-bin count times bin spacing,
  not a contiguous signal bandwidth or calibrated spectral width.
- Frame maxima span is max minus min frequency of the strongest bin in
  each event frame, even when it is noise or an unrelated signal; it is not
  a Doppler track or velocity.

Rules in order:

| Suggestion | Criteria |
|---|---|
| unknown | Original live quality is not candidate |
| broadband_like | At least half the event frames are broad |
| unknown | Insufficient clean context |
| carrier_like | Before and after occupancy each at least 60%, and at least 80% localized event frames |
| meteor_like | Four or more event frames, duration at most 1 s, before and after occupancy at most 20%, at least 80% localized frames, no broad event frames, full near-peak band available |
| unknown | All other cases |

Short events with overlapping FFT frames are not independent samples;
the four-frame rule is a conservative triage threshold, not a significance
test. Long echoes and drifting/difficult signals can remain unknown.
Persistence is not proof of a carrier; a localized transient can have
non-meteor causes. A weak signal can escape the morphology rules. No
score is calibrated as a probability. Do not discard unknowns or infer
false-positive rate or sensitivity from these suggestions.

## Derived outputs

- suggestions.csv: one row per original candidate ID, original UTC start and
  quality, separate suggestion, reason, archive status, archive SHA-256 when
  bytes were available, and descriptive features. Missing features are blank.
- manifest.json: completion marker, schema version, algorithm version and code
  hash, UTC execution time, environment, session and detector version,
  simulation flag, parameters, hashes of input metadata/CSV and output CSV,
  counts including unavailable archives. Event hashes are in suggestions.csv.

Treat a run without a valid matching manifest as incomplete. The tool reads
each input archive once and hashes those bytes; it checks metadata and event
CSV again before writing. It does not create a consistent snapshot of a
live session or hash unconsumed continuous spectra. The tool has 64 MiB limits
per file and expanded NPZ archive. Keep the results and source copies
separately, along with the exact code revision.

## Validation and next steps

The synthetic fixtures exercise narrow transients, persistent signals, broad
signals, short ambiguous events, uncertainty, invalid data, missing context,
output isolation, and provenance. They are unit tests, not estimates of field
classification performance. The developer's two historical 1.0.0 copies can
be used for integration smoke tests, not ground truth.

Before using suggestions in a campaign result, validate against a
predefined, representative human-reviewed sample of candidates and
non-triggered windows; report selection, errors and uncertainty. Compare
per-class precision and recall where reference labels are defensible,
including the unknown category. Keep manual labels independent and avoid
tuning on the eventual held-out test data.

References for future methodology:
- Calders & Lamy (2014), Automatic detection of meteors in the BRAMS data,
  [IMC proceedings](https://orfeo.belnet.be/handle/internal/6852).
- [BRAMS Radio Meteor Zoo](https://brams.aeronomie.be/outreach/zoo).
- [Echoes / Ebrow classification preferences](https://gabb.it/echoes/01_ebrow_prefs.html).

No third-party implementation code is incorporated.

## Continuous-spectrum context (second milestone)

The independent experimental `classify_context.py` tool uses the continuous
`spectra/S*.npz` archive. It does not replace the first milestone, change
`suggestions.csv`, read manual review decisions, or modify any source file.
Use the same closed copy, but choose another new output directory:

```bash
python classify_context.py --session copied-sessions/SESSION_ID --closed-copy --output-dir analysis/SESSION_ID-context01
```

The same source-version constraints and simulation opt-in apply. This is
offline work for a separate computer, not a scheduled campaign Pi service.

### Continuous context rules

- Anchor the grid on the original UTC event boundaries and recorded hop.
  Inspect up to 10 seconds on either side (excluding the event itself),
  with floor(10 / hop) expected frame centres per side. Account for rounding
  to milliseconds using a tolerance of min(2 ms, hop/4).
- Only accept frames in the same recorded acquisition segment, initialized
  and neither broadband-vetoed nor broad (at least 20% bins at or above
  8 dB over archived global noise). Require at least 80% clean coverage on
  **each** side. Do not interpolate absent frames or count them as quiet.
  Duplicate frame slots, incompatible axes or detected misalignment prevent
  a positive suggestion. Original flagged candidates remain unknown.
- Examine the two bins on each side of the original peak bin plus that bin.
  The shared persistent fraction is the largest, across these five bins,
  of the smaller of the two per-side strong-cell fractions. A fraction at
  least 0.6 yields a `persistent_narrowband_like` suggestion, unless the
  drifting-track test also passes in which case return unknown.
- For track hints, collect the strongest spectral bin per clean frame when
  it is at least 12 dB above global noise and within 200 Hz of the event
  peak. Form 0.5 s buckets, requiring at least half the nominal frames
  with usable maxima in each bucket and eight populated buckets on each
  side. Fit a straight line to bucket median times/frequencies for events
  no longer than 10 s. Require absolute slope at least 3 Hz/s, at least
  80% residuals within two bins, predicted span at least three bins, and
  prediction at the event midpoint within two bins of the recorded peak.
  This yields `drifting_track_like`, a morphology hint possibly consistent
  with an aircraft or other drift, not an aircraft identification.
- Record nearby original candidate IDs when non-overlapping intervals in
  the same segment are at most three seconds apart and peak frequencies
  differ by at most two bins (plus 0.02 Hz rounding tolerance). Links are
  symmetric. This is not a grouping algorithm or proof of a shared signal;
  no candidate is merged or discarded.
- Otherwise return unknown. Absence of persistent or drifting signatures
  is not evidence that the origin was meteoric.

The straight-line track test is provisional, not a generalized track
association method; crossing, curved, interrupted or weak signals may be
missed. Frequency offsets and drift are apparent measurements, not velocity.
The thresholds are recorded in the manifest and are not calibrated.
The tool does not detect new events or estimate echo lifetime or meteor
rates. Context coverage measures available clean frames in these particular
windows; it is **not** observing exposure for activity-rate calculations.

### Provenance and resource usage

The tool scans the named continuous archives of the copied session, hashing
each compressed file it reads, inspecting timestamp arrays, and decompressing
the spectral matrix only for archives overlapping a candidate/context interval.
It retains reduced frame information per candidate in memory. Up to 64 MiB
per compressed or expanded NPZ is allowed; long runs can use substantial disk
I/O and memory. Run per session on a separate computer, not on the active Pi.

It creates context.csv (one row per candidate, independent context suggestion,
reason, clean coverage, occupancy, track features and nearby IDs) and
manifest.json (completion marker with code, metadata and event-table hashes,
per-archive hashes/status, parameters and output checksum). It checks the
file inventory and metadata/event-table bytes again before publishing, but
does not guarantee a consistent snapshot of concurrently changing archive
contents. Use stable copies. Corrupt/unreadable named archives suppress
positive suggestions for the whole run; missing archives result in incomplete
coverage where needed. A valid matching manifest is required for use.

The context and event-only manifests are distinct products, not equivalent
schema revisions. A future dashboard can join these by session and candidate
identity after verifying provenance; automated suggestions must not replace
manual review.

Synthetic unit tests cover persistence across chunks, drifting and stationary
tracks, insufficient context, segment boundaries, overlaps, corrupt inputs,
neighbor links and provenance. Tests on copied historical observations are
integration smoke tests only. Independent scientific performance evaluation
and dashboard integration remain pending.

## Combined triage (third milestone)

Use the same stable closed session copy and the two completed runs. The
combiner does not load spectral matrices again, run detection, edit manual
review, group candidates or modify the report. Example complete workflow
(choose fresh output directories for each execution):

```bash
python classify.py --session copied-sessions/SESSION_ID --closed-copy --output-dir analysis/SESSION_ID-morph01
python classify_context.py --session copied-sessions/SESSION_ID --closed-copy --output-dir analysis/SESSION_ID-context01
python classify_combined.py --session copied-sessions/SESSION_ID --closed-copy --morphology-dir analysis/SESSION_ID-morph01 --context-dir analysis/SESSION_ID-context01 --output-dir analysis/SESSION_ID-combined01
```

All inputs must be separate directories. Preserve the source directory name,
original metadata and event-table bytes. Run the two upstream tools from the
same checkout; the combined tool requires matching upstream classify.py
hashes, supported 0.1.0 versions, their known parameters and schema version 1.
Source metadata/CSV hashes must agree with both manifests. The tool verifies
the two output CSV hashes, exact row identity (session, version, candidate ID,
UTC start and quality), complete candidate sets, declared counts, compatible
labels/reasons, context coverage and symmetric nearby IDs. It rechecks these
input file bytes before publishing. Malformed or incompatible inputs abort
rather than silently dropping candidates. Use --allow-simulation at all three
stages for synthetic sources only.

### Ordered decision policy

The rule table is provisional, designed conservatively without calibration to
the campaign. A valid context result requires at least 80% clean coverage
on each side and either a specific pattern or the explicit
`no_specific_context_pattern` reason.

| Condition (first match wins) | Combined suggestion / reason |
|---|---|
| Original quality is not candidate | unknown / flagged_live_event |
| Event archive unavailable | unknown / event_archive_unavailable |
| Context reports conflicting patterns | unknown / conflicting_context_evidence |
| Context unusable (incomplete inventory, coverage or incompatible grid) | unknown / context_unusable |
| Persistent context and meteor-like or broadband-like morphology | unknown / conflicting_morphology_context |
| Persistent context and carrier-like morphology | carrier_like / local_and_continuous_persistence |
| Persistent context and unknown morphology | carrier_like / continuous_persistence_only |
| Drift context and any non-unknown morphology | unknown / conflicting_morphology_context |
| Drift context and unknown morphology | drifting_track_like / continuous_drift_only |
| No specific context pattern and meteor-like morphology | meteor_like / localized_transient_no_specific_context_pattern |
| No specific context pattern and carrier-like morphology | carrier_like / local_persistence_only |
| No specific context pattern and broadband-like morphology | broadband_like / broad_event_no_specific_context_pattern |
| Otherwise | unknown / ambiguous_evidence |

A missing pattern is not evidence of meteoric origin. A local transient
retains its morphology hint only when context is usable and no specific
contradictory pattern was found. A drifting track is not an aircraft
identification; broad or persistent signatures are not proof of interference.
Unknown does not mean non-meteor. Nearby candidate IDs are retained for review
but neither change the decision nor imply that two candidates are one event.
No probability or numerical confidence is claimed. Every result explicitly
requires independent review, including the non-meteor-like suggestions.

### Outputs and limits

- combined.csv: original candidate identity and quality, combined suggestion
  and decision reason, explicit review_required=yes, morphology and context
  suggestions and their reasons, event archive status/hash, context coverage,
  and nearby IDs. Input order is the original events.csv order.
- manifest.json: completion marker, combined algorithm/version and source
  code hashes, source metadata/event hashes, exact upstream manifest and CSV
  hashes, upstream versions, rule policy, simulation flag, counts by suggestion
  and reason, output checksum and execution environment.

The combiner verifies derived-file integrity and source-table consistency,
not authenticity or scientific correctness of upstream results. It does not
rehash original NPZ files; their provenance remains in the upstream runs.
Retain those exact manifests, CSVs, source archives and code revision. Do not
combine runs from changing sessions or reuse stale results after replacing
archives. A run without a matching completion manifest is incomplete.
Counts are counts of candidates in one derived run, not meteor detections,
rates, observing exposure or shower assignments.

Synthetic tests exercise the ordered rules, full three-tool workflow, source
and derived checksum mismatches, candidate-set/identity mismatches, invalid
coverage and links, archive failure, simulation, empty runs and output
isolation. Historical smoke tests do not establish classification accuracy.
Before statistical use or deployment, review a predefined representative
sample and non-triggered windows under the documented scientific protocol.

## Dashboard integration (fourth milestone)

Generate a daily HTML report from the same **stable closed session copies**
on a separate computer. Provide completed combined runs explicitly:

```bash
python daily_report.py --data-dir copied-sessions --date 2026-12-22 --output-dir analysis/reports --with-spectrograms --combined-run analysis/SESSION_ID-combined01
```

Repeat `--combined-run PATH` once for each analyzed session represented in the
requested report. The output root must be separate from the observation tree
and the combined runs. A supplied run that does not match a unique session in
the report, is synthetic, incomplete, corrupt, stale or incompatible aborts
generation before the report files are written. Runs are not automatically
discovered; sessions without an explicitly supplied run are **not analyzed**,
distinct from a classifier result of unknown.

The loader verifies supported schemas, policy, source metadata/event hashes,
combined CSV checksum, complete candidate identity and counts, valid evidence
labels/reasons, decision consistency and the matching UTC-day subset.
It records the declared upstream hashes, combined run and loader hashes.
It does not rehash original NPZ spectra or read upstream run files; it is
not an authenticity check or independent scientific validation. Preserve
those files and the stable source copies for reproduction. Never reuse
derived results after replacing source archives. The report is still not
a consistent snapshot of changing files.

The HTML-only presentation data contains full-day suggestion counts and
filter-dependent counts, automatic label filtering and conflict filtering,
per-candidate evidence in the viewer, nearby IDs (not merged), and a static
provenance/decision table. The review queue uses an existing draft if present,
otherwise the original classification; Next pending moves forward within the
current sorted filtered candidate list. Editing a draft does not change
the automatic suggestion or scientific totals. Pending filters are refreshed
when the viewer closes. Export drafts explicitly for durable storage.
Without the optional run inputs the automatic suggestion section is absent.

The existing summary.json v2, events.csv, hourly.csv and manual review export
schemas are unmodified; candidate data exports do not include automatic
suggestions. The independent combined.csv remains the scientific triage
artifact. Report-wide exposure, raw candidate rates and manually assessed
probable echo counts are untouched. No scheduled updater, service or detector
change is included. This is a desktop offline workflow until independently
validated.

## Experimental comparative refinement v0.2.0

The independent `classify_v2.py` tool implements a fifth, opt-in milestone.
The three v0.1 executables and their output schemas are unchanged. The new
tool recombines verified v0.1 morphology and context runs in temporary
storage, checks the upstream context code hashes against the current
checkout, rehashes the available continuous archives against their inventory
and verifies event archives against v0.1 hashes before deriving features.
A changed, missing or unavailable continuous archive aborts the refinement.
Original event archives already marked unavailable by v0.1 stay unknown.
As before, use a stable, closed source copy; this is not a transactional
snapshot or an authenticity guarantee. It reads the full archived inventory
and is not intended for the active campaign Pi.

```bash
python classify_v2.py --session copied-sessions/SESSION_ID --closed-copy --morphology-dir analysis/SESSION_ID/morphology --context-dir analysis/SESSION_ID/context --output-dir analysis/SESSION_ID/refinement-v02
```

Use existing matching v0.1 runs, or create them with the commands above.
Choose a fresh output directory outside all input directories. Synthetic
inputs still require explicit `--allow-simulation`. Keep the old combined
run; no existing result is overwritten.

The experiment only revisits v0.1 combined `unknown / ambiguous_evidence`.
It preserves other v0.1 suggestions, including flags, unavailable evidence,
persistent or drifting context, and conflicting evidence. This iteration
does not attempt to downgrade weak v0.1 meteor-like suggestions. Positive
refinement requires all of the following: usable clean local context, no
broad event/context frames, a peak on the grid away from its edges, at least
80% localized event frames, median at most five strong bins, quiet pre-event
context, no nearby candidate links, and pre/post occupancy at most 20% in
the continuous context. The absence of a specific continuous pattern is
not itself evidence of a meteor.

Additional rules, in order (provisional engineering thresholds, not
calibrated probabilities):

| Suggestion / reason | Additional evidence |
|---|---|
| meteor_like / strong_localized_very_short_transient | 2–3 event frames all localized, at least 20 dB near-peak excess above archived global noise, quiet local post-context |
| meteor_like / localized_transient_with_decay | At least four frames, duration at most 10 s, at least 20 dB near-peak excess; post-context endpoint below 8 dB and at least 4 dB below peak, plus a 4 dB drop to the late-event median or a decaying occupied local post-context |
| unknown | Otherwise; flat long signals or insufficiently clean evidence are not promoted |

The limits do not assert physical meteor lifetime or statistical
significance. Adjacent FFT frames overlap. The amplitude fade is a
descriptive criterion; it can also occur in non-meteor signals. Local post
context is limited to 0.5 s, and the post endpoint is the median of the final
third of its available clean frames. Consequently real long echoes may
remain unknown. The algorithm never merges candidates or changes live
segmentation.

New outputs are independent:

- `comparison.csv`: original identity, baseline and refined suggestions and
  reasons, explicit change and review flags, original event archive hash,
  amplitude and occupancy features, descriptive slope/span of localized
  strong frame maxima, and frequency recurrence counts.
- `frequency_bins.csv`: counts of original events at each exact logged
  apparent peak-frequency value (including flagged events). The comparison
  table additionally includes same-frequency session counts and other
  candidates within ±60 s and ±2 bins (with CSV rounding tolerance).
  These diagnostics are descriptive only; no special frequency band is
  automatically vetoed. The slope is a least-squares fit to localized
  maxima, not a velocity estimate or an independent continuous track.
- `manifest.json`: completion marker, hashes of the outputs, original
  metadata/events, upstream manifests/tables, regenerated baseline CSV,
  code hashes, explicit parameters, candidate and change counts, environment.

### Dashboard comparison

Use the original v0.1 combined run and the matching v0.2 refinement
explicitly, repeating both options for every paired session on the UTC day:

```bash
python daily_report.py --data-dir copied-sessions --date 2026-12-22 --output-dir analysis/comparison-reports --with-spectrograms --combined-run analysis/SESSION_ID-combined01 --refinement-run analysis/SESSION_ID-refinement02
```

Choose a separate report output tree to retain the earlier HTML reports.
Do not pass a refinement without its matching combined run. The report
verifies the entire session's candidate identity, source metadata/event
hashes, artifact hashes (including frequency bins), matching upstream and
baseline CSV hashes, declared code provenance, version, frozen parameters,
counts, recurrence and consistency of exported decision evidence. It
rejects malformed, stale, duplicate or unmatched runs before writing report
files. The report does not reread upstream files or rehash/replay NPZ
analyses; hashes and exported evidence are not proof of authenticity or
physical meteor identity. Keep both original runs and immutable copies.

The comparison panel shows v0.1 and v0.2 counts on the **same paired UTC-day
subset**; candidates without a supplied refinement are not compared, not
unknown. Separate filters select v0.2 suggestions and changed, unchanged or
not-compared candidates. Use the existing pending review filter in
combination with Changed suggestion to revisit only revised candidates.
The viewer shows both labels, reasons, amplitude/decay evidence and
descriptive recurrence (whole-session same-frequency and local ±60 s
counts). Static comparison tables and provenance remain available without
JavaScript. Drafts are independent of all suggestions; export drafts for
durable storage. Candidate and review CSV exports retain their old schemas.
The original v0.1 panel still describes its own coverage. Original report
schemas, manual decisions, scientific counts, exposure, rates, scheduled
reporting and detector remain unchanged. The frozen v0.2 thresholds are
not altered by dashboard integration.

### Development and evaluation protocol

A preliminary blind visual AI review of 53 stratified candidates from two
interrupted detector 1.1.1 sessions found 17/22 v0.1 meteor-like suggestions
visually compatible, and 8/30 v0.1 unknowns visually compatible. Neither
review nor these proportions establish physical truth or classifier accuracy.
These observations motivate the new hypotheses; the review sample is a
development set, not a held-out test. Do not place private observation files
or review keys in the repository.

On 23 December 2026 the maintainer ran the frozen v0.2.0 refinement on all
118 candidates from those two closed detector 1.1.1 copies (64 and 54
candidates). The v0.1 baseline and upstream run checksums match the preserved
results. Output hashes and candidate identities were independently checked
against the exported tables; original NPZ bytes were not independently
re-examined during this result comparison.

| Suggestion | v0.1.0 | v0.2.0 |
|---|---:|---:|
| meteor_like | 22 | 41 |
| unknown | 95 | 76 |
| carrier_like | 1 | 1 |

All 19 changes are unknown to meteor-like (16 decay hints, three very-short
hints). Five changes are within the previously reviewed stratified sample;
all five were visually assessed as meteor probable. The other 14 changed
candidates have not undergone that blind visual assessment. Agreement with
the 53 AI-assisted visual decisions increases from 40/53 to 45/53; agreement
among the 25 visually probable candidates increases from 17/25 to 22/25.
The five v0.1 meteor-like suggestions visually assessed as unknown remain
unchanged. Three visually probable candidates remain unknown.

These are descriptive development-set results, not estimates of accuracy,
sensitivity, precision, false-positive rate or field improvement. The
review influenced the development hypotheses, the sample was stratified,
and only five human decisions were available. Freeze v0.2.0 as tested
without adjusting thresholds to recover the remaining three cases.

Freeze the new parameters before running an independently selected sample
from later sessions (including non-triggered windows and uncertain examples
under the scientific methodology). Preserve the v0.1 and v0.2 outputs
and report disagreements by stratum. A changed suggestion is not necessarily
an improvement; manual/expert review and independent evidence remain required.

### Frozen v0.2.0 held-out comparison (23 December 2026)

See [held-out validation](classifier-heldout-validation.md) for the recorded
936-candidate population, 100-candidate stratified blind AI-assisted review,
category agreement, design-weighted estimates, artifact checksums and
proposed separate v0.3 investigation. No thresholds were changed. These
results are not independent expert confirmation, and the reviewed sessions
are no longer independent evaluation data for any refinement informed by
them.

### Spectral gate and local component diagnostic

The independent `diagnose_spectrum.py` tool (diagnostic version 0.1.0,
not classifier v0.3) requires the existing frozen v0.2 refinement and its
matching upstream morphology/context directories. Run on a desktop with
stable closed session copies only, using a fresh output directory:

```bash
python diagnose_spectrum.py --session copied-sessions/SESSION_ID --closed-copy --morphology-dir analysis/SESSION_ID-morphology --context-dir analysis/SESSION_ID-context --refinement-dir analysis/SESSION_ID-refinement --output-dir analysis/SESSION_ID-spectral-diagnostic
```

The command verifies output checksums and replays unchanged v0.2 in a
temporary directory, including upstream/archive inventory verification.
It checks matching frozen provenance, identities, discrete decisions,
frequency statistics and numerical features (relative tolerance 1e-7,
absolute tolerance 1e-6 for nondiscrete features). It aborts on mismatch
instead of attaching measurements to stale results. The source must stay
closed and unchanged; this is not an active-session snapshot mechanism.
Replay can be I/O-intensive, so never run it on the campaign receiver.
A simulation requires explicit `--allow-simulation` and remains separate
from field results.

Outputs:
- `spectral_diagnostics.csv`: one row per original candidate, all original
  frozen comparison columns unchanged, eligibility, context reason and
  coverage, independent gate states and local component measurements.
  Unavailable archives retain their original rows with not-evaluable
  gates and blank measurements.
- `manifest.json`: completion marker, hashes of diagnostic and frozen
  inputs/output, parameter definitions, software environment and gate
  failure counts among candidates eligible for v0.2 refinement. Gate
  counts overlap; do not sum them to obtain rejected candidate counts.

Gate values are pass/fail/not_evaluable. They report the individual
conditions, even if the original ordered decision exited earlier or the
candidate is not eligible. The cleanliness gate conjunction is checked
against the frozen implementation; the original decision is replayed.
A missing continuous occupancy fails the existing quiet-context
requirement; missing local occupancy/tail metrics are not evaluable.

The spectral measurements use the same strong-cell threshold as v0.2
(8 dB above archived global noise, not live SNR). Per event frame, choose
the strongest bin within +/-2 bins of the logged peak; if strong, expand
to the entire contiguous strong run without bridging holes. Record the
median/max bin count, median occupied width (bin count times spacing),
seed span, and strong bins outside the run on active frames. The active
fraction denominator is all event frames; component statistics use only
frames with a strong local seed. If none exist, the active fraction is
zero and width/dispersion metrics are blank, rather than zero-width
observations. Outside bins may be noise, interference or another part of
a real signal; the metric does not classify them.

This per-frame neighborhood component is not a time-linked ridge, fitted
physical bandwidth, trajectory or a new decision rule. In particular, a
trace that drifts away from the neighborhood can be missed. The existing
total strong-bin width still determines v0.2 behavior. The diagnostic
does not modify suggestions, labels, science reports, or production
acquisition and does not establish classifier or detector performance.


### Experimental v0.3 width-only refinement

Run on stable closed desktop copies, with the original morphology, context
and frozen v0.2 refinement directories. Do not run on the campaign receiver.

```bash
python classify_v3.py --session copied-sessions/SESSION_ID --closed-copy --morphology-dir analysis/SESSION_ID-morphology --context-dir analysis/SESSION_ID-context --refinement-dir analysis/SESSION_ID-refinement --output-dir analysis/SESSION_ID-v03
```

This command regenerates the verified diagnostic in scratch, including an
unchanged v0.2 replay, instead of trusting edited diagnostic CSVs. The output
must be fresh and separate from the four input directories. Simulation
requires explicit `--allow-simulation`. Sources must remain closed and
unchanged; no snapshot of active sessions is provided.

Only a v0.2 unknown with ambiguous v0.1 evidence can be promoted. The
original total-width gate must have failed and all other original cleanliness,
context and short/extended promotion gates must pass. Replace the failed
width check with a median contiguous local component width of at most five
bins, using active frames only, as defined above. A missing component is
not evaluable. The 8 dB strong-cell threshold, 20 dB minimum local peak,
context vetoes, duration and decay rules remain unchanged. No prior
non-unknown suggestion is downgraded or relabeled.

Outputs:

- `comparison_v03.csv`: all diagnostic columns, unchanged, plus
  v3_suggestion, v3_reason, v3_changed (relative to v0.2), and
  gate_local_component_width.
- `diagnostic_manifest.json`: the regenerated diagnostic provenance.
- `manifest.json`: completion marker, schema and refinement versions,
  source/upstream/frozen hashes, algorithm and diagnostic code hashes,
  parameters, environment, counts and output checksums.

The new filename/schema is distinct from the dashboard v0.2 input.
Explicit opt-in presentation support is described below. Scientific outputs
remain unchanged.

See [blinded development review](classifier-v03-development-review-run01.md)
for the 40-candidate review. Executing the v0.3 decision function on the
existing checksum-verified 936-row diagnostic tables reproduced the 17
projected promotions (10, 4 and 3 by session), increasing meteor-like
suggestions from 258 to 275; unknown from 634 to 617, carrier-like unchanged
at 44. This is diagnostic-table replay, not an end-to-end rerun from the
original field NPZ files. The maintainer subsequently completed full source replay; see
[replay run 01](classifier-v03-replay-run01.md). Fresh independent
human-reviewed evaluation remains necessary. None of these
suggestions are confirmed meteors or shower-specific rates.

### Opt-in v0.3 dashboard comparison

For each session present on the requested UTC day, supply its verified
combined, frozen v0.2 and v0.3 run directories:

```bash
python daily_report.py --date 2026-12-22 --data-dir copied-sessions --output-dir reports-v03 --with-spectrograms --combined-run analysis/SESSION_ID-combined --refinement-run analysis/SESSION_ID-refinement --v3-run analysis/SESSION_ID-v03
```

Repeat each option per session. A supplied v0.3 run requires its matching
v0.1 and v0.2 comparison, distinct directories, and a matching observation
session. Only the candidates on the requested UTC date appear in the
comparison; whole-session manifest counts remain in the provenance detail.
Missing v0.3 coverage is "not compared", not "unknown". The separate v0.1 /
v0.2 comparison remains available, and the v0.3 section compares all three
versions over the identical v0.3 paired set. Its changed status is relative
to v0.2. Filters, candidate table, mobile cards and viewer expose v0.3
suggestions, transitions and component width evidence. Review drafts remain
independent; scientific CSV and JSON outputs are unchanged.

The loader verifies output hashes, matching frozen v0.2 rows, upstream
provenance, local v0.3/diagnostic code hashes, reconstructed diagnostic CSV
hash, inventory, counts and exported decision evidence. It does not read
the archived NPZ spectra or independently rerun the analysis. Keep the
original stable copies and full upstream classifier artifacts for replay.
The supplied artifacts are not cryptographically signed. No classifier runs
are triggered by report generation, and no new scheduler, detector or Pi
deployment is involved. Independent scientific review remains pending.


## Detector 1.2.0-dev compatibility

The morphology, context and combined entry points now admit experimental
1.2.0-dev metadata alongside previous detector versions. No decision rules,
thresholds, feature calculations or classifier version labels changed.
These three source hashes and downstream provenance therefore differ from
historical frozen runs. Retain the original manifests and regenerate the
complete chain together using the matching checkout; do not combine runs
with incompatible source hashes. Use the [campaign report](campaign-report.md)
for strict async terminal accounting and separate detector-version strata.
Standalone classifier execution remains a closed-copy triage operation, not
a certification of archive completeness. Daily dashboard ingestion of async
suggestions is not included in this compatibility change.


For explicit daily-dashboard presentation of experimental 1.2.0-dev
classifier runs, use a stable, cleanly closed copy that passes the campaign
admission checks. The dashboard additionally checks matching terminal
accounting and source stability, and records the health-log hash. No
classification rules change; ordinary daily reports may still describe
open or failed sessions without attaching these async suggestions.
See [offline reporting](offline-reporting.md#experimental-asynchronous-session-support).

On 25 December, an exploratory direct invocation of the event-only
morphology function on ten supplied clips returned three meteor_like and
seven unknown suggestions. See [checkpoint](ursids-campaign-checkpoint-20261225.md).
This was not a closed-copy classifier run or independent validation, and
must not be treated as a v0.3 result. Retain the frozen rules, original
labels and historical evaluation artifacts.
