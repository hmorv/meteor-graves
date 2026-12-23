# Spectral diagnostic: development follow-up to frozen v0.2.0

Record: spectral-heldout-run01, 23 December 2026.

This is a post-hoc development analysis, not a new classifier release or
a new held-out validation. The three v0.2 evaluation sessions now inform
development, so must not be used as independent evaluation data for v0.3.

## Provenance and completeness

The maintainer ran diagnostic 0.1.0 on desktop Windows x64, Python 3.11.9
and NumPy 1.24.4. The three original stopped-session copies and frozen
upstream outputs were used. All 936 records were present, had diagnostic
status ok and matched every field of the original frozen comparison CSV.
The diagnostic output hashes, frozen refinement and comparison hashes,
frozen source hashes and parameters, and diagnostic implementation hash
were checked. All 100 visual reference records joined to unique candidate
identities; the previous review TSV was reconstructed to the identical
SHA-256 of the saved CSV. Raw NPZ archives were not independently replayed
in this follow-up; the desktop tool reports its replay.

| Session | Candidates | Eligible for v0.2 refinement |
|---|---:|---:|
| 20261222T023057Z_9276eb | 580 | 462 |
| 20261222T193317Z_2b81f0 | 109 | 86 |
| 20261223T013512Z_7328ea | 247 | 191 |
| Total | 936 | 739 |

No original suggestions, review labels, acquisition or scientific counts
were changed.

## Gate failures among eligible records

| Exact cleanliness-gate failure combination | Count |
|---|---:|
| None | 567 |
| Total strong-bin width only | 111 |
| Total width and localized fraction | 35 |
| Localized fraction only | 21 |
| Broadband flag only | 5 |
| Total | 739 |

The 172 failed cleanliness checks correspond to the frozen reason
insufficient_clean_evidence. Of these, 146 fail the total-width gate;
111 fail only that cleanliness gate. Passing cleanliness does not imply
passing the subsequent context, persistence or morphology requirements.

Of the eight visually probable reviewed insufficient-clean-evidence
records, six fail only total width and two fail both width and localized
fraction. Three of the eight have a median contiguous component width
of at most five bins, and five still exceed that width. Most excess
strong bins in these particular cases are part of the local contiguous
component, rather than distant dispersed bins alone. Five also have
near-peak excess below 20 dB.

## One-factor counterfactual (not implemented)

Retain every frozen v0.2 suggestion and only consider existing unknown
records eligible for refinement with total_strong_width as their sole
failed cleanliness gate. Require a measured median contiguous local
component width <= 5 bins, leaving all other cleanliness, context,
persistence, short/extended duration, localization, peak and decay
conditions untouched. The local component is the contiguous strong run
around the strongest bin within the existing +/-2-bin neighborhood; it
is not a physical bandwidth or a tracked ridge.

46 of the 111 width-only failures satisfy the alternative width gate.
17 additionally satisfy all unchanged remaining v0.2 conditions:
10, 4 and 3 candidates in the three sessions respectively. All 17 have
local component active fraction 1.0 in the exported diagnostic. Only
one (B089) was included in the original blind sample and was reviewed
as visually probable; the other 16 lack that visual assessment.
No classification changes have actually been made. This is a
counterfactual replay of exported gates, not an independent analysis
of NPZ data or an implemented v0.3 executable.

| Suggestion | Frozen v0.2 | Width-only counterfactual |
|---|---:|---:|
| meteor_like | 258 | 275 |
| unknown | 634 | 617 |
| carrier_like | 44 | 44 |

The additional 17 would represent a 6.6% increase in suggestions, not
meteor counts. B089's earlier visual label does not validate the other
16 or establish an accuracy estimate.

For comparison only, allowing the same one-factor width substitution
or leaving the original width gate passed, while also lowering the
20 dB promotion cut to 15 dB, would produce 229 new suggestions among
the current unknowns (10 of these were reviewed: five visually probable
and five unknown). This exploratory sensitivity check is not a proposed
production threshold; the visual unknowns are not confirmed negatives.
The result illustrates why changing multiple gates at once makes
interpretation harder.

## Next steps

- First inspect the 16 unreviewed width-only counterfactual additions
  in a mixed blinded diagnostic sample, including unchanged positives,
  ambiguous transients and interference controls. Treat the full set
  as development data. Keep reviewer decisions separate and seek
  independent human review.
- If supported, implement the narrow additive rule in a separate
  experimental executable, preserving all frozen v0.2 suggestions.
  Record gate provenance, require valid context and a measured local
  component, explicitly test dispersed bins, broad components,
  coincident carriers, recurrence, invalid frames and gaps. Do not
  automatically loosen localization or peak-excess thresholds.
- Study weaker short transients and wider localized components separately;
  consider longer-context analysis of persistent/long echoes separately.
- Freeze the eventual v0.3 rules before selecting a fresh session-level
  holdout. Include non-triggered windows for separate evaluation of
  detector performance and assess review disagreement.
- Do not deploy the diagnostic or any experimental refinement on the
  campaign acquisition Pi.

## Private artifacts

Keep the original diagnostic ZIP and private candidate list outside public
Git. SHA-256 of spectral-heldout-run01.zip:
`9dd6e15cab83365b6ee45c29510c06f3750da465529a74db01f9f65185632a4b`.

See the preceding classifier-heldout-validation.md record for the
original frozen runs and blinded review artifact checksums.
