# Ursids 2026 — campaign run 01: preliminary offline analysis

Station EA6AJT (JM19HN), 2026-12-23. This is a descriptive interim analysis of seven closed sessions; it excludes the active session starting at 15:15:02 UTC and subsequent observations. It is not a meteor-shower attribution or a final campaign result.

## Provenance and integrity

Input: `campaign-run01-results.zip`, SHA-256 `088549a266ec7386893aebc8330e99e06b89d6f7faf283ca72d4fec817cedfbb`. Run executed 2026-12-23 17:49:56 UTC. ZIP CRC checks passed. All four output SHA-256 values match the manifest. All seven frozen classifier/dependency code hashes and the campaign report script hash match the locally retained implementation. There are 1,458 unique session/event pairs; hourly suggestion counts reconcile with individual candidates, and daily counts and exposure reconcile with hourly rows. The raw NPZ originals and per-session derived manifests were not supplied in this ZIP; their contents have not been independently re-read here.

Detector 1.1.1, Airspy HF+ Discovery, 192 ksample/s, FFT 16384, 4096-sample hop (21.333 ms), Hann window, fixed gain, threshold 13 dB, 512-block queue, station Diamond X-30 with approximately 10 m RG-213. Nominal radar reference 143.050 MHz; tuning centre 143.040 MHz, zero frequency correction. Frequency offsets are apparent offsets relative to the radar reference, not calibrated radial velocities.

## Exposure and candidate inventory

Seven closed sessions, 5,206 continuous archives, from approximately 2026-12-21 19:47:51 UTC to 2026-12-23 15:14:24 UTC. Exact recorded exposure from the run: 156120.127 s (43.36670 h); valid exposure 156064.127 s (43.35115 h); 56.000 s recorded but invalid. This agrees with the previous metadata-only estimate to within 1 ms. Approximate valid coverage of the full first-to-last archived span, using the previously measured metadata span of 156392.869 s, is 99.7898%. All seven closed sessions ended with error and 2048 internally discarded samples each. Stop counts do not measure total missed exposure. 43 of 45 UTC hourly bins meet the 2700 s valid-exposure criterion; first and last partial hours do not. Broadband veto exposure 42.773 s (not subtracted from valid exposure).

| UTC day | Valid hours | Candidates | v0.3 meteor-like | Unknown | Carrier-like | Candidate rate/h | Meteor-like rate/h |
|---|---:|---:|---:|---:|---:|---:|---:|
| 21 Dec (partial) | 4.20027 | 55 | 19 | 35 | 1 | 13.094 | 4.524 |
| 22 Dec | 23.94964 | 707 | 209 | 465 | 33 | 29.520 | 8.727 |
| 23 Dec (partial) | 15.20123 | 696 | 227 | 447 | 22 | 45.786 | 14.933 |
| Total | 43.35115 | 1458 | 455 | 947 | 56 | 33.632 | 10.496 |

14 flagged candidates (12 review_long, 2 long_limit) are all unknown in v0.3. No broadband-like or drifting-track-like suggestions were assigned. This does not demonstrate absence of such signals.

## Matched UTC window

Compare 00:00 <= UTC < 15:00 on both days to limit time-of-day confounding. Rates are computed by dividing counts by summed valid hours, not by averaging hourly rates.

| Metric | 22 Dec | 23 Dec | Relative rate change |
|---|---:|---:|---:|
| Valid hours | 14.963494 | 14.961265 | — |
| All candidates | 522 | 690 | +32.20% |
| All candidates / valid hour | 34.88490 | 46.11910 | +32.20% |
| v0.1 meteor-like | 78 | 123 | +57.72% |
| v0.2 meteor-like | 142 | 210 | +47.91% |
| v0.3 meteor-like | 148 | 224 | +51.37% |
| v0.3 meteor-like / valid hour | 9.89074 | 14.97200 | +51.37% |

The three classifiers are related algorithms applied to the same observations, not independent instruments. No inferential significance claim is made: the rows may include correlated/fragmented detections, and background variation has not been estimated. The all-candidate hourly maximum was 72 at 03:00–04:00 UTC on 23 Dec, with 20 meteor-like suggestions. The meteor-like hourly maximum was 26 at 11:00–12:00 UTC on 23 Dec. Both hours had approximately full coverage; neither establishes a shower maximum.

Over the complete seven-session dataset, v0.1/v0.2/v0.3 meteor-like counts are 237/428/455, unknown 1165/974/947, and carrier-like 56/56/56. v0.3 changed 27 unknown v0.2 suggestions to meteor-like, with all other suggestions retained. More promotions do not prove improved precision.

## Candidate morphologies and frequency concentration

| v0.3 suggestion | Count | Median duration (s) | Median peak bin SNR (dB) | Median apparent offset (Hz) | Count in [-400,-330] Hz |
|---|---:|---:|---:|---:|---:|
| meteor_like | 455 | 0.128 | 22.53 | -367.19 | 432 (94.95%) |
| unknown | 947 | 0.064 | 16.77 | -367.19 | 878 (92.71%) |
| carrier_like | 56 | 0.1707 | 15.145 | -355.47 | 38 (67.86%) |

Meteor-like durations have interquartile range 0.0853–0.256 s and range 0.0427–2.944 s. Peak bin SNR IQR 20.05–26.58 dB, range 14.04–45.22 dB. Apparent offset IQR -378.91 to -355.47 Hz. The three most frequent bins (-367.19, -355.47, -378.91 Hz) contain 355/455 meteor-like rows (78.02%). This frequency concentration is not specific to the meteor-like category and must be investigated. It could reflect a common frequency reference or signal source, receiver frequency error, true propagation/geometry, persistent or intermittent interference, or a mixture. The data do not establish which. No correction should be imposed retrospectively or on the operational detector without separate calibration and documented evidence.

## Next steps

- Preserve detector parameters and acquisition through the planned end of the campaign. Keep raw copies and record all interruptions.
- Continue frozen offline processing on later closed sessions. Do not select or tune thresholds using campaign outcomes.
- Assess frequency clustering and local spectral context with blind review across time windows and suggestion strata, including unknown and carrier-like; inspect neighbouring continuous archives for persistence/fragmentation. AI-only reviews are not independent physical confirmation.
- Compare matched UTC windows with pre/post-shower background and independently dated external activity curves when available, accounting for station-specific observing geometry and sensitivity.
- Report descriptive candidate/suggestion rates, not confirmed or unique meteors, shower membership, or visual ZHR. No independent external activity data have been incorporated into this interim run.
