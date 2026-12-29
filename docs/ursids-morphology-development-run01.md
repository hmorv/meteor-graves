# Ursids 2026 — continuous morphology development run 01

**Status:** exploratory development evidence, 29 December 2026. No new classifier decisions, production changes, physical identifications, rates, or shower attribution. The phase 1b extractor (`morphology_features.py`, feature version 0.2.0, schema 2) remains separate from frozen v0.3.

## Source and reproducibility

The development sample is the fixed 120-candidate selection from the campaign snapshot ending `2026-12-29T11:08:28.765244Z`, across 11 sessions. It comprises 72 stratified candidates and 48 targeted diagnostic candidates; the 12 no-recorded-trigger control windows from the visual review were not processed by this candidate-only extractor. This is not a representative unweighted population sample and is not an independent holdout. The selection is frozen; no labels were used by the numerical extractor.

The maintainer exported 244 continuous spectral NPZ archives using the selective workflow, with original size and mtime compared against the frozen inventory and SHA-256 at export. Exact frozen event CSV byte prefixes and session metadata were verified against the original snapshot. The workflow analyzed materialized, stable selected windows on the desktop, including possible open-session prefixes, not complete sessions. A full scientific session admission or exposure calculation was not attempted. The numerical output reports UTC execution `2026-12-29T14:05:22.075457+00:00`.

The returned `results.zip` passed ZIP CRC, member-set, all declared output SHA-256, exact review/sample identity, per-session CSV reconciliation, and cross-manifest input/archive hash checks. The archived bytes themselves remained on the maintainer's PC; their independent digest recomputation was not performed in this review. All 120 candidate rows joined one-to-one to the earlier preliminary AI-assisted visual review (`ursids_review_preliminary.csv`, 132 records including the controls). The labels are **visual compatibility/hypotheses, not independent human labels or physical ground truth**. The joined CSV preserves original numerical feature strings and appends the visual label, confidence, morphology and notes. No unknowns were relabeled or treated as negative meteor truth.

| Artifact or identity | SHA-256 |
|---|---|
| `results.zip` | `f7f03c79f21c1eca08706a7de643b36eb2119cd950a647d59e9aa55a0124c229` |
| returned `features_joined.csv` | `74e0a450bc8ea668e6ec49d05e0e33ce5845a6094db88c74cb77275d565f939e` |
| embedded selection plan | `2561b9acd23a6f478f439fc49e49784075100406594fe28abd244f20aa029a31` |
| tested one-off workflow | `98617f7e80446ce4820d9e45c1712f43844b24bd125db6cfb0d46a354050e328` |
| station bundle (reported by desktop, not available for local rehash) | `c41776a40aa6efd9da591c81e9392627b80eb3ac41756e8fa56137203d4a5c85` |
| rendered preliminary visual CSV (text supplied by file reader, not original-byte checksum) | `9bd34c39f4e946a245f1d71eb7cdf9404525b7ee6e83b07aa750e72f52b9a221` |
| joined development CSV | `c54913ba8002d34d5d2f116359a99158e26c6c784f442551bee8682d0736c88c` |

## Measurement availability

Phase 1a/1b data-gate results: 109/120 `ok` (90.83%), 10 `flagged_live_event` (8.33%) and 1 `insufficient_context` (0.83%). Ridge outcomes over the whole selected sample: 43 `ok`, 25 `ambiguous_link`, 37 `insufficient_support`, 4 `no_seed`, 11 not evaluated. Among the 109 feature-evaluable candidates, the corresponding ridge counts are 43 (39.45%), 25 (22.94%), 37 (33.94%), and 4 (3.67%). These are coverage/ambiguity outcomes, not classification or rejection rates. Of the 37 cases with insufficient ridge support, 35 have only two or three recorded event frames and cannot satisfy the four-frame minimum; two longer events have short linked fragments.

| Preliminary visual morphology | Selected | Feature ok | Ridge ok | Ambiguous link | Insufficient support | No seed | Not evaluated |
|---|---:|---:|---:|---:|---:|---:|---:|
| Localized pulse / finite burst | 62 | 62 | 25 | 7 | 30 | 0 | 0 |
| Sweep and tail | 16 | 15 | 5 | 10 | 0 | 0 | 1 |
| Rapid frequency sweep | 13 | 13 | 8 | 4 | 1 | 0 | 0 |
| Persistent multitone | 11 | 8 | 0 | 0 | 4 | 4 | 3 |
| Rectangular steady tone | 7 | 0 | 0 | 0 | 0 | 0 | 7 |
| Longer frequency drift | 6 | 6 | 4 | 0 | 2 | 0 | 0 |
| Complex or variable finite burst | 5 | 5 | 1 | 4 | 0 | 0 | 0 |
| **Total** | **120** | **109** | **43** | **25** | **37** | **4** | **11** |

The corresponding preliminary labels are 16 `meteor_probable` (not confirmed), 11 `carrier` (source unverified), and 93 `unknown`. Of these, 15, 8 and 86 respectively passed the feature data gate. The one missing-context case, R096, has zero pre-context coverage, despite complete event and post-context coverage. It was already marked partial in visual review; withholding measurements is correct.

## Persistent background discrimination

The phase 1a `shared_near_bin_fraction` measures the maximum, within +/-2 bins of the recorded peak, of the minimum of pre- and post-side strong occupancy of the **same bin**. `event_near_contrast_peak_db` is peak local contrast against the larger of the two per-bin context medians. `event_dual_near_occupancy` counts event frames with at least one near bin satisfying both raw excess and context-contrast cutoffs. The contrast is not the detector's adaptive per-bin SNR.

The eight feature-evaluable visually persistent multitone cases and the other 101 feature-evaluable cases are non-overlapping in each of these three empirical ranges:

| Measurement | Visual persistent multitone (n=8), median [min, max] | Other evaluable morphologies (n=101), median [min, max] |
|---|---|---|
| Shared near-bin fraction | 79.73% [52.63%, 100%] | 0.28% [0%, 1.56%] |
| Peak near contrast | 6.10 dB [1.69, 10.37] | 23.14 dB [15.31, 49.92] |
| Dual near occupancy | 5.56% [0%, 50%] | 100% [59.15%, 100%] |

Using the already declared 0.60 shared-occupancy threshold as a descriptive comparison, 7/8 evaluable visually persistent cases exceed or equal it, compared with 0/101 other evaluable cases. R068 is the visual persistent case below the threshold (0.5263); it still shows low local contrast. Three other visually persistent cases were **not evaluated**, so the denominator is eight, not eleven. None of the eight produced an evaluable ridge: four had no seed and four insufficient support.

Persistent band count alone is not sufficient: a count >=2 occurs in 6/8 evaluated multitone cases and 8/101 other cases, including R122 (sweep and tail). A background comb anywhere in the band does not identify the origin of a separate finite transient. For R024, the shared near-bin fraction is 100%, four shared persistent bands were identified, their median spacing is 105.47 Hz (MAD 0 at the quantized resolution), and peak contrast is only 5.32 dB. R080 similarly has three bands with median spacing 99.61 Hz and contrast 1.69 dB. These numerical observations agree with the prior approximate 100 Hz visual line spacing, not a physical identification of the emitter.

These very strong separations motivate later context-based triage research, **not an estimated precision, accuracy, specificity or false-positive rate**. The 101 others include 86 unknown and 15 visually meteor-compatible cases; none are independently confirmed. Six of the eight evaluated visually persistent cases were deliberately selected as short later far-band events. In the stratified subset alone, only two evaluated multitone cases and 65 other evaluated cases are available. The observed separation persists there, but the tiny multitone sample and confounding by frequency/time/session prevent generalization. The seven rectangular cases are absent from this numerical comparison.

## Trajectory and finite echoes

15/16 visual sweep-and-tail cases have sufficient feature data coverage. Of those, 5/15 (33.3%) have a supported, unambiguous ridge and 10/15 (66.7%) have an ambiguous link. On all five `ridge_status=ok` cases, the robust whole-fragment slope is zero: a stationary tail or truncated supported fragment can dominate a global slope even when a short initial sweep is visually present. Three of these five have negative early-third slopes followed by zero late-third slope; two have zero early and late slopes. Do not equate zero global slope with a carrier or require a measured sweep as a condition for a candidate to be considered meteor-compatible.

| Review ID | Visual morphology | Observed measurements |
|---|---|---|
| R021 | Sweep and tail | 49.92 dB peak contrast; 0.2845% shared occupancy; ambiguous ridge, 78.26% linked support; shape withheld |
| R056 | Sweep and tail | 42.08 dB contrast; 100% linked support; early slope -415.91 Hz/s, late slope 0 Hz/s; early span 58.59 Hz, late span 0 Hz |
| R122 | Sweep and tail | 38.22 dB contrast; 100% linked support; early slope -183.11 Hz/s, late slope 0 Hz/s; two other persistent bands present in context |
| R032 | Sweep and tail | 35.91 dB contrast; only 64.39% linked support; early and late robust slopes zero. Do not mistake partial tail tracking for full sweep measurement |
| R096 | Sweep and tail | Missing pre-context, excluded from feature analysis |

Among the eight evaluable rapid-sweep ridges, median absolute whole-fragment slope is 503.54 Hz/s (range 274.66–1098.63); among 25 evaluable localized-pulse ridges it is 0 Hz/s (range 0–457.76). This is suggestive numerical agreement with the visual morphology, but the trajectory-evaluable subsets are selected by the link and duration gates. Not all sweeps are recovered. The descriptor measures apparent frequency drift, not physical meteor velocity.

13/16 visual sweep-and-tail cases lie in the previously suspected narrow band -402.19 to -332.19 Hz (all 11 visually persistent multitone cases are outside it). This shared band is not a valid meteor veto. Neither frequency nor campaign date may serve as a source label. A finite transient still has other possible physical origins.

## Review-long feature-gate limitation

All ten `flagged_live_event` rows have original live `quality=review_long`, with 100% clean event, pre and post coverage. Seven are the visual rectangular group (duration 15.2107–15.2533 s, median 15.232 s); three are visibly persistent multitone cases (21.4827, 59.3920 and 113.1520 s). The detector uses `review_long` on a normally closed event whose hit span exceeds ten seconds, rather than as evidence of invalid spectral frames. This is not equivalent to a gap, invalid frame, clock uncertainty, overlap, or unavailable context. Phase 1b currently excludes all non-`candidate` live flags before computing features; hence the rectangular-envelope objective cannot be evaluated for this group. The repeated duration is suggestive of engineered/instrumental timing but not proof of an emitter, and no envelope metrics have been measured for those seven by this run.

## Recommended next increment (not yet implemented)

1. Keep the existing 0.2.0 run frozen. In a separately versioned experimental extractor, separate duration-based live review policy from data validity. Allow `review_long` for explicit offline **measurements only** when all the existing frame, segment, alignment, context and band-edge gates pass. Preserve the original live flag and do not admit it automatically to any meteor-like count; do not extend the exception to unrelated interruption or truncation flags without evidence. Test that valid `review_long` is measured, invalid long data are withheld and legacy `candidate` numerical fields remain unchanged.
2. Add auditable ridge diagnostics for ambiguous and partial paths (for example, candidate branch multiplicity, termination location, seed position and separately labeled unambiguous-fragment metrics). Keep the existing conservative ridge outcome; do not silently link across multiple plausible paths or tune the four-bin step limit to recover this sample. Compare the supported fragment against the full visual trace. Assess guard-region onset/tail support separately with explicit valid coverage and no inference across gaps. Retain the short-event abstention; phase 1a is useful even where a slope is unmeasurable.
3. Replay the same frozen 120-candidate development sample and compare outputs and missingness against this run. Reuse the locally preserved source bundle (verify hashes and code-version changes); no further station acquisition or raw transfer is required for these windows. Review the 12 control windows and new inputs independently if later measurements require them; they are not included here.
4. Seek blind human morphology review and preselect fresh representative holdout sessions plus non-triggered controls before freezing and evaluating any new decision rule. Report abstentions, uncertain cases, source/class disagreement and sample selection. Do not report the same development sample as independent validation. No detector, acquisition configuration, original event record or frozen v0.3 decision change. No shower or meteor count inference from these exploratory measurements.

**Conclusion:** the real-data workflow is reproducible and has yielded strong evidence that phase 1a context measures discriminate persistent carrier-like morphology from other finite-candidate morphologies in this specific sample. Phase 1b trajectory descriptors add useful detail where evaluable, but are frequently incomplete or ambiguous, especially for visually sweep-and-tail cases. The duration gate prevents evaluating the entire rectangular group. Address these limitations and re-evaluate before proposing a new classifier.
