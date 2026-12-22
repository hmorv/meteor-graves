# Experimental offline morphology suggestions

Status: first development milestone, version 0.1.0. Not a validated
meteor classifier. No change to acquisition, live candidates, review
decisions, dashboard, daily statistics or production services.

## Usage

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
with compatible arrays. This is format compatibility, not scientific parity.

## Method and limitations

Only the event NPZ is loaded. It contains limited context (typically around
two seconds before onset and up to the release interval afterward).
Continuous spectra, aircraft track association, cluster/fragment detection,
non-triggered windows and dashboard integration are future milestones.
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
