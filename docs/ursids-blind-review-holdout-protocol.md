# Ursids 2026 — archive-disjoint blinded review holdout protocol

Frozen on 2026-12-29 UTC, after the phase 3a–3c development runs and
before loading any spectral arrays from this new cohort.

## Scope

This is a **within-campaign, archive-disjoint held-out morphology
review**, not a source-confirmed meteor/RFI validation. The campaign
and receiver are identical to the development data. An independent
observing campaign is still needed for temporal generalization.

The phase 3a graph, phase 2b gate, and frozen classifier remain
unchanged. No acceptance threshold, acquisition setting, or meteor
count is modified.

## Frozen sampling procedure

- Input: fixed Ursids snapshot ending 2026-12-29 11:08:28.765244 UTC.
  Original event logs (including flagged records) and session metadata
  are taken from the previously frozen exact CSV prefixes and bytes
  for 11 sessions. Candidate selection uses only metadata, duration,
  the previously defined suspect-band label, and archive/time coverage.
- Quota: 10 pairs in each of six strata (duration <=0.25 s,
  >0.25–2 s, >2 s; each crossed with inside/outside the previously
  defined recurring-frequency band). The quota is a design choice
  for exploratory comparison, not a population-weighted estimate.
- Seed: 20261230. Process scarce strata first, randomize candidates
  in each stratum, and check pair availability using archive
  metadata. Select a same-session equal-frame-duration non-triggered
  control within ±900 s, with no recorded event in its central
  interval plus guard. Never choose on power or graph/classifier scores.
  Context does not have to be event-free, consistent with prior analyses.
- Demand contiguous metadata coverage for 15 s context on both sides
  and a guard of 0.25 s rounded up to frames; exclude explicitly
  invalid hours and windows extending into unqualified hours.
  Never reuse a raw spectral archive from any of the previous
  development source/controls or review images recorded in the
  previous review index. Never reuse an original development target.
  Also require all spectral archives within this cohort to be disjoint.
- The six strata yielded 10 pairs each. In total 60 candidate
  windows and 60 control windows in seven sessions, requiring 266
  previously unused NPZ archives (~199.46 MiB). The exclusion inventory
  has 583 old archive paths and 141 old event identities. Maximum
  absolute control offset 883.63 s. The selector's second run
  yielded exactly the same plan bytes.
- Plan SHA-256:
  `1a989545d1f7544cc324029a59964b37ecc21bb16e3925737b3608842c8b62a1`.
- Actual spectral quality has not been evaluated. Failures in export,
  archive integrity, time/frequency alignment, or the unchanged
  quality gates must be reported; no replacements after the frozen
  plan and no silent deletion of cases.

## Blinded labeling workflow (to be implemented on transferred data)

The identity mapping is frozen in the selection plan. Preserve it as a
separate audit key, outside the review interface. A reviewer must not
inspect the mapping, metadata, paired identities, original records,
classification output, or graph results before completing their labels.

1. For each of 120 shuffled blind identifiers, show a common
   full-band time-frequency view, using identical pre/post context
   and central-window boundaries, fixed scales and identical rendering
   rules for both kinds of window. Do not mark the original peak,
   disclose timestamps/session identifiers, indicate trigger status,
   or display graph annotations. Allow zoom without changing source
   data. Clearly mark invalid or missing frames rather than interpolate.
2. Keep descriptive morphology and physical interpretation separate.
   Record exactly one primary morphology description:
   - `no_clear_structure`: no clear central feature against context.
   - `finite_transient`: localized or finite narrowband or swept
     structure, with no obvious persistent central contribution.
   - `persistent_or_rectangular`: steady, drifting, repeated, or
     abruptly bounded long narrowband structure.
   - `multiple_or_complex`: multiple features or complex structure
     preventing a single descriptive label.
   - `ambiguous`: visible structure but insufficient confidence
     to choose another descriptive label.
   - `unreviewable`: unusable data or rendering; state the reason.
3. Separately record optional observations: narrowband / sweep /
   tail / multiple bands / broadband / continuous before or after
   central interval / uncertain; one or more may apply. Record
   confidence (low, medium, high) in morphology, not source identity.
   If a physical interpretation is offered, use only
   `meteor_compatible`, `other_signal_compatible`, or
   `indeterminate`. Meteor-compatible is not meteor-confirmed.
4. Save the original independent reviewer labels with the blind ID,
   review date, reviewer pseudonym and notes. If two reviewers are
   available, do not reconcile or reveal identities until both label
   sets are frozen. Report disagreement if observed. Unclear and
   unreviewable labels must not be forced into binary classes.
5. Freeze labels and record hashes before revealing the mapping
   and recovering the triggered/control distinction. Apply the
   unchanged quality gates and graph measurements; no tuning on
   these labels is permitted if they are to remain a held-out check.

## Analysis plan

Report selection and quality attrition per stratum and all 60 planned
pairs. Compare blinded morphology distributions between triggered
and non-triggered windows and describe the previously defined
phase 3a/3b metrics (reported region burden, 2-frame count, longest
region, near-anchor contrast and overlap), with exact exposure and
matched-pair denominators. Compare measurements by descriptive label;
keep ambiguous/unreviewable cases explicit. If two reviewers complete
the cohort, report label agreement and disagreements prior to any
reconciliation. Do not infer detection accuracy or a false alarm rate
for physical meteors solely from this sample. Its balanced strata
are not representative of the original campaign proportions.

A future independently collected observation period (e.g. the
Quadrantids), using fixed acquisition and a protocol frozen before
examining the data, is required to assess temporal generalization.
Independent simultaneous observations or identifiable RF signal
characteristics are required for defensible physical source labels.

## Reproducibility

The selector uses Python 3.11+ standard library only and pins all
input ZIP hashes (the original review ZIP is pinned by the previous
base selection plan). The exact plan and script are stored separately.
The original frozen plan contains the blinded identity key; do not
commit it to the repository or disclose it before completing labels.

The exporter embeds the plan, verifies original CSV prefixes, metadata
and archive size/mtime, copies only the 266 planned spectral archives
and rechecks the ZIP payload SHA-256 digests before atomic publication.
It is read-only with 2 MiB/s nominal pacing and a 5 GiB free-space
reserve. The export logic passed synthetic checks for unchanged
prefixes, payload integrity, changed sources, and no-clobber behavior.
Real station export remains pending.

This protocol is a new prospective analysis plan, not implemented
classifier behavior or an observed result.
