# Experimental classifier v0.3 — independent session review, run 01

Date: 2026-12-23. Station: EA6AJT (JM19HN). Detector: 1.1.1. Session: `20261223T061620Z_2814e0`. The closed acquisition was approximately 06:16–13:43 UTC; it ended after queue overflow. This is a candidate-level classifier evaluation, not an exposure-normalized meteor count or shower attribution.

## Protocol

The candidate population (366) was not used to develop the frozen v0.3 rules. All three suggestions were generated offline before sampling. The target allocation was 40 v0.3 meteor-like, 40 unknown, 20 other; the other stratum contained only 11 candidates, all carrier-like, so the remaining nine were allocated to unknown as pre-specified. Within each stratum, sampling was without replacement, followed by shuffling of blind IDs. No candidate was excluded for low confidence.

| v0.3 stratum | Population | Sample | Inclusion probability | Weight |
|---|---:|---:|---:|---:|
| meteor_like | 125 | 40 | 40/125 | 125/40 |
| unknown | 230 | 49 | 49/230 | 230/49 |
| other (carrier_like) | 11 | 11 | 1 | 1 |
| Total | 366 | 100 | — | — |

The public package contained only anonymized event-archive spectrograms and a viewer; no candidate identities, absolute UTC times or classifier suggestions were shown. A single ChatGPT-assisted visual reviewer assigned each of the 100 images a morphology category and note before the key was released. The reviewer used contact sheets containing all candidate images, with onset, narrowband localization, evolution/decay, persistence and ambiguity as qualitative cues. Indeterminate evidence was retained as unknown, not as confirmed non-meteor. The review was not an independent human expert assessment; the AI also assisted development of the classifier. There was no physical confirmation, external coincidence check or assessment of continuous context in the blind images.

## Integrity checks performed after the key was released

- SHA-256 of key, v0.3 manifest, comparison table and sampling script match the sampling manifest.
- The frozen review CSV and public ZIP match their pre-unblinding SHA-256 values.
- Replaying the original seeded sampling algorithm reproduces all 100 candidate identities, their order, allocations and stratum sizes.
- All blind IDs and candidate IDs are unique; review coverage is 100/100.
- All 100 image SHA-256 values match the images in the public ZIP.
- All key suggestions and event-archive hash strings match the frozen comparison table.
- These checks verify the available artifacts and their links, not the physical origin of each signal. Raw NPZ archives were not available during this review; archive-hash strings were compared, not independently rehashed here.

## Results

Rows are automatic suggestions, columns are visual-review categories. All cells are unweighted counts and every version uses the same sample.

| Version | Automatic suggestion | meteor_probable | unknown | carrier |
|---|---|---:|---:|---:|
| v0.1 | meteor_like | 19 | 1 | 0 |
| | unknown | 47 | 18 | 4 |
| | carrier_like | 0 | 4 | 7 |
| v0.2 | meteor_like | 37 | 1 | 0 |
| | unknown | 29 | 18 | 4 |
| | carrier_like | 0 | 4 | 7 |
| v0.3 | meteor_like | 39 | 1 | 0 |
| | unknown | 27 | 18 | 4 |
| | carrier_like | 0 | 4 | 7 |

Review totals: 66 compatible, 23 unknown, 11 persistent narrowband/carrier; no aircraft, broadband or unreadable labels.

Each binary metric treats `meteor_like` as a positive suggestion and `meteor_probable` as a positive *visual reference*. Unknown and carrier are not positive reference labels; this is a conservative compatibility endpoint, not binary physical truth. Precision = matched positives / automatic positives; sensitivity = matched positives / visual positives; F1 = harmonic mean. Agreement and Cohen's kappa use all three categories after mapping analogous names (including unknown). No indeterminate cases are discarded.

| Sample metric | v0.1 | v0.2 | v0.3 |
|---|---:|---:|---:|
| Precision | 95.00% | 97.37% | 97.50% |
| Sensitivity | 28.79% | 56.06% | 59.09% |
| F1 | 0.442 | 0.712 | 0.736 |
| Three-class agreement | 44.00% | 62.00% | 64.00% |
| Cohen's kappa | 0.197 | 0.387 | 0.411 |

### Design-weighted estimates

Because sample inclusion probabilities differ, unweighted results describe only this sample. For each confusion-matrix cell, sum the inverse inclusion probabilities of its members (Horvitz–Thompson totals), then derive ratios and kappa from these estimated cells. Ratios are point estimates, not exact population metrics or necessarily unbiased ratios.

| Weighted metric | v0.1 | v0.2 | v0.3 |
|---|---:|---:|---:|
| Precision | 95.00% | 97.37% | 97.50% |
| Sensitivity | 23.88% | 46.51% | 49.02% |
| F1 | 0.382 | 0.629 | 0.652 |
| Three-class agreement | 41.22% | 56.59% | 58.30% |
| Cohen's kappa | 0.138 | 0.295 | 0.315 |

Weighted visual category totals: 248.61 compatible (67.93%), 91.61 unknown (25.03%), 25.78 carrier (7.04%). These are estimates of candidate morphology under this single reviewer, not meteor counts, and fractions are expected from weighting. Do not equate distinct candidates with distinct meteors.

Among the 125 v0.3 meteor-like candidates, 39/40 sampled were visually compatible. Exact equal-tailed finite-population 95% confidence set obtained by inverting hypergeometric tails (each at 2.5%): 111–124 compatible candidates out of 125 (88.8–99.2%). For the 230 unknown candidates, 27/49 were compatible, with corresponding interval 97–156 out of 230 (42.2–67.8%). These intervals reflect sampling variation only, assuming fixed visual labels; they do not capture reviewer error.

### Changes and disagreements

- v0.1 → v0.2: 18 sampled unknown-to-meteor-like changes; all 18 visually compatible.
- v0.2 → v0.3: two sampled unknown-to-meteor-like changes (E000154 and E000059); both visually compatible. Seven such changes occurred in the full population. The other five were not visually assessed in this sample.
- The single v0.3 meteor-like / visual-unknown disagreement, E000069, had earlier extended same-band emission and possible fragmentation.
- 27 of 49 sampled unknown candidates were visually compatible. The conservative automatic policy therefore still defers many plausible signals; this is a review-queue opportunity, not proof of missed physical meteors.
- Of 11 carrier-like suggestions, seven were visually persistent narrowband, four indeterminate, none visually compatible.

## Interpretation and next steps

The independent observation sample supports v0.3 as a conservative offline triage tool, with substantially higher compatibility recovery relative to v0.1 and a modest observed improvement relative to v0.2. Only two new v0.3 promotions were sampled; there is insufficient evidence to establish statistical superiority over v0.2 or to claim absence of false positives. Unknown is a legitimate abstention. Do not tune against this sample and then report the same sample as independent validation.

Keep v0.3 frozen for the campaign. Preserve the acquisition and review artifacts. Seek a separate blinded human review and additional independent sessions, including continuous context for ambiguous/potentially fragmented events. Do not change the acquisition service or detector on the strength of these results. Any later classifier variant must be evaluated on fresh held-out data.

## Artifact provenance (SHA-256)

- Public blind ZIP: `25bb2546d09b84f7539ad53602311d2927f388e5dc459966dc0e5ba9bfe5f816`
- Frozen visual review CSV: `8e19c803d4427868108ee1718847eb225743decebe0e26398dc2c777f99560e3`
- Sampling manifest: `4f1c9831392d8442847ac8516139d6c3dfa980632668cc67735f40d6b1f93ee4`
- Key CSV: `8234168357841e16583b06ca1070f671138cf779d367fe13f82cb6d64e6d344a`
- Sampling script: `e6f3c6fb0b8320f559a21b830db742a036555e5b4ed625277a62308066aa80e1`
- v0.3 manifest: `6f6e233861c1b7042111d96c47ec64b5c3cac90e09daa394e2991cda761e0baa`
- v0.3 comparison table: `894d91f2bbdeed8c3c756aa0131549a5f36344b4f1c8e49c02b9ef24222896e9`
- Joined evaluation CSV: `3b297d0a8519197a1ee3d10d6ae2412c35060ea4359db725f5c83d06f32e4ea5`

The joined evaluation table contains the blind-to-original mapping; do not provide it to any further blinded reviewer.
