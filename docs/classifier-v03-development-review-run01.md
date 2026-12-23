# Experimental classifier v0.3 — blinded development review, run 01

Date: 2026-12-23. Station: EA6AJT, JM19HN.

Status: **development evidence; rule proposed, not implemented or independently validated.**

## Scope and method

This follow-up uses the three closed-copy sessions in the previous 936-candidate
v0.2 evaluation and spectral diagnostic run. Those sessions are now development
data for v0.3. No acquisition settings or original records were changed.

The proposed change replaces the v0.2 median count of all strong spectral bins
with the median width, in bins, of the contiguous above-threshold component around
the strongest bin within the frozen peak neighborhood (±2 bins), using only
event frames with an active component. The component expands to its full
contiguous extent without bridging holes. It is not a fitted bandwidth or
time-linked ridge. The strong excess threshold remains 8 dB and the width
limit remains five bins. Missing components must not count as zero width.
All other v0.2 promotion gates, including the 20 dB minimum local peak,
remain unchanged.

The sample excluded all 100 candidates in the previous blinded review.
The reviewer (ChatGPT, visual inspection only) received 40 anonymized
spectrograms without identities, timestamps or automated suggestions.
The review CSV was fixed before opening the correspondence key. All 40
unique IDs matched and the SHA-256 digest of every image matched its key
entry. Candidate identity, archive digest and frozen v0.2 suggestion also
matched the diagnostic table. No previous reviewed candidate occurred in
the new 40-image sample.

## Results

| Stratum | Eligible population (excluding prior review) | Reviewed | Meteor probable | Carrier | Unknown |
|---|---:|---:|---:|---:|---:|
| Proposed width rescue | 16 | 16 | 16 | 0 | 0 |
| Existing meteor-like controls | 116 | 8 | 7 | 0 | 1 |
| Width failure, not rescued | 89 | 8 | 8 | 0 | 0 |
| Carrier controls | 34 | 8 | 0 | 8 | 0 |
| Total reviewed | — | 40 | 31 | 8 | 1 |

All images were readable. The sole ambiguous label was C034 (a narrow,
nearly uniform intensity transient). No aircraft or broadband-interference
label was assigned. The carrier label describes visual morphology, not
an identified transmitter.

The previous review also labeled the remaining proposed rescue, B089
(session 20261222T023057Z_9276eb, E000020), meteor probable. Thus all 17
projected promotions have a compatible AI visual label across the two
review rounds. This is not a precision estimate from an independent
test set.

The eight non-rescued width controls were also visually meteor probable.
Seven had local component median width above five bins; five were below
the unchanged 20 dB peak gate, with overlap between those groups. The
result motivates further investigation of missed events, but not further
threshold changes on this same sample.

## Counterfactual replay

Replay of the existing gate diagnostics gives the following projected
suggestion counts; this is not an executed v0.3 classifier run.

| Session | Candidates | v0.2 meteor-like | New promotions | Proposed v0.3 meteor-like |
|---|---:|---:|---:|---:|
| 20261222T023057Z_9276eb | 580 | 156 | 10 | 166 |
| 20261222T193317Z_2b81f0 | 109 | 31 | 4 | 35 |
| 20261223T013512Z_7328ea | 247 | 71 | 3 | 74 |
| Total | 936 | 258 | 17 | 275 |

Unknown: 634 -> 617. Carrier-like: 44 -> 44.
Meteor-like: 258/936 (27.56%) -> 275/936 (29.38%), an increase of
17 suggestions (+6.59% relative to v0.2). These are candidate counts,
not meteor rates or shower membership estimates.

## Decision and follow-up

Proceed with an isolated experimental v0.3 implementation on the offline
classifier development branch, retaining v0.1 and v0.2 results and
provenance. Change only the specified width gate. Add tests for disconnected
strong bins, genuinely broad connected components, absent local components,
edge cases, context validity, unchanged peak and recurrence gates, and
preservation of previously assigned labels. Replay the three development
sessions and verify the exact projected 17 promotions. Do not silently
promote the eight non-rescued controls.

Freeze the implementation and evaluate it on newly selected closed sessions
that were not used for v0.3 development. Use independently human-reviewed,
predefined sampling across suggestions and ambiguous candidates; include
non-triggered windows if estimating detector-level performance. Do not
treat the current AI labels as expert ground truth, use the sample proportions
as campaign-wide rates, or infer physical meteor identity or Ursid membership.
No production deployment or campaign detector changes are proposed.

## Provenance

Store the original inputs and frozen labels outside Git with the campaign
analysis artifacts. SHA-256:

- blind-v03-development-run01.zip:
  `a00086ca64cd5391c2089b0007e2ec97d0b9e7547106f41b6a89096bf26b9afc`
- blind-v03-development-review-ai-run01.csv:
  `26397513f797e853484008612a395223e1bc256f342a3cb4a283961f533a54ec`
- blind-v03-development-key-run01.csv:
  `98076d6eddd951d50b79d1ad1cf7196c43ca61caa71f6e3aa3b5574ea0b1834c`
- spectral-joined-internal.csv (diagnostic and previous review join):
  `c9ab5ed08d70eb62eb655ed1fdb811b76e7df4bf0d2cbbde586fb095b2924f6c`
