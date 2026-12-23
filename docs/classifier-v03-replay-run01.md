# Experimental classifier v0.3.0 — full source replay, run 01

Date: 2026-12-23. Station: EA6AJT, JM19HN.

Status: **technical replay verified on the development sessions; independent
scientific evaluation remains pending.**

## Scope and environment

The maintainer ran the new offline classifier on three closed session copies
using Windows x64, Python 3.11.9 and NumPy 1.24.4, as reported by the supplied
manifests. The inputs were the previous morphology, context and frozen v0.2
runs and the original session archives. The v0.3 tool replays the frozen v0.2
analysis and regenerates the spectral diagnostic before applying its width-only
refinement. The acquisition detector version is 1.1.1, simulation false.

The supplied artifact is `classifier-v03-run01.zip`, SHA-256:

`3f5bd2ef2ae6fe1d910e229ef027450a5d9b2b89cd6c273185331f8a49aa063a`

The reviewer verified the supplied outputs against the saved diagnostic and
v0.2 artifacts and the local implementation, rather than independently
rerunning the raw field NPZ archives. These archives were not present in the
uploaded result ZIP. The reported execution environment comes from the
manifests.

## Verification

- ZIP integrity and declared output SHA-256 hashes passed.
- All three sessions, 936 candidate identities and all diagnostic rows matched.
- All seven code hashes in each v0.3 manifest matched the local source files
  byte for byte, including the unchanged classifier dependencies.
- All diagnostic manifests matched the previous spectral diagnostic manifests
  except for the execution timestamp. The diagnostic table SHA-256 hashes
  were identical to the previously saved tables.
- The frozen v0.2 manifest and comparison hashes matched the earlier
  classifier-heldout-run01.zip, as did each upstream morphology and context
  manifest/table hash.
- Running the v0.3 comparison function on the previously saved diagnostic
  tables reproduced each of the uploaded comparison_v03.csv files byte for byte.
- Per-session and combined suggestion counts agree with the rows and manifests.
- The set of 17 changed (session ID, candidate ID) pairs matches exactly the
  projected width-rescue sample (16 new development-review candidates and
  B089 from the earlier blinded review).
- All changes are unknown -> meteor_like. No earlier non-unknown suggestion
  was downgraded or relabeled. No manual classification was generated.

## Results

| Session | Candidates | v0.2 meteor-like | v0.3 meteor-like | New promotions |
|---|---:|---:|---:|---:|
| 20261222T023057Z_9276eb | 580 | 156 | 166 | 10 |
| 20261222T193317Z_2b81f0 | 109 | 31 | 35 | 4 |
| 20261223T013512Z_7328ea | 247 | 71 | 74 | 3 |
| Total | 936 | 258 | 275 | 17 |

| Suggestion | v0.1 | v0.2 | v0.3 |
|---|---:|---:|---:|
| meteor_like | 141 | 258 | 275 |
| unknown | 751 | 634 | 617 |
| carrier_like | 44 | 44 | 44 |
| broadband_like | 0 | 0 | 0 |
| drifting_track_like | 0 | 0 | 0 |

Eight promotions satisfy the very-short-transient rule, and nine satisfy
the extended decaying-transient rule. The v0.3 suggestions account for
29.38% of the 936 candidates, up from 27.56% in v0.2 (+6.59% relative).
These are candidate suggestion fractions, not confirmed meteor rates.

Promoted IDs grouped by session:

- 20261222T023057Z_9276eb: E000207, E000243, E000298, E000339, E000376,
  E000410, E000462, E000465, E000496, E000553.
- 20261222T193317Z_2b81f0: E000013, E000018, E000020, E000094.
- 20261223T013512Z_7328ea: E000079, E000105, E000136.

Classifier source SHA-256 (`classify_v3.py`):
`38a47e38a600cd0939bb890bb85e7d1482892c08888f5913c13486077568d3be`.

## Decision

Freeze v0.3.0 for a new independent evaluation. The earlier three sessions
were used to motivate and assess the width gate and must not be used again
as an independent test set. The current review labels are AI-assisted
morphology judgments, not independent expert ground truth. Predefine new
closed sessions, sampling strata, review protocol and comparison metrics
before inspecting the new results. Preserve inconclusive labels and require
human review. Do not infer meteor velocity, shower membership, detector
sensitivity or optical ZHR from these suggestion counts.

No acquisition changes, live-session copying or Raspberry Pi deployment
are required. The dashboard integration remains a separate task, and the
scientific reporting workflow must continue to distinguish suggestions
from manual review and valid exposure.

See also [blinded development review](classifier-v03-development-review-run01.md).
