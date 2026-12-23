# Ursids 2026 campaign — preliminary metadata analysis

Station EA6AJT, JM19HN. Analysis of seven closed sessions from 2026-12-21 19:47:51 UTC to 2026-12-23 15:14:23.886 UTC (last archive interval end). The active session starting at 15:15:02 UTC is excluded.

## Inputs and method

Input: `ursids-campaign-metadata-20261223.tar`, SHA-256 `127579a97dc5f3984e951058b28f041a64350f8c56c2958ba67b5c2b8976f070`. The archive contains only session.json, events.csv and health.jsonl for each session. Seven identical acquisition signatures were observed (detector 1.1.1, non-simulation, 192 ksample/s, FFT 16384, hop 4096 samples, fixed gain and 512-block acquisition queue). All seven stop records report errors; event CSV row counts agree with the corresponding stop and final archive records. Archive filenames are contiguous in the health logs (5,206 recorded archives); this does not verify physical NPZ file contents or availability.

Use the recorded frame count times hop duration for recorded exposure and summed valid_seconds (checked against valid_frames times hop duration) for valid exposure. Assign candidates to UTC hours by utc_start. For an archive crossing an hourly boundary, allocate its recorded and valid exposure proportionally to the overlap between the hour and its frame-centred time span. The supplementary CSV includes lower and upper estimates from the possible distribution of invalid frames within each archive; they are not statistical confidence intervals. In these data, all invalid-frame archives are wholly within a UTC hour, so there is no ambiguity from prorating the invalid frames. Timestamp precision is milliseconds. Within-session archive boundaries differ by at most 0.000667 s, consistent with timestamp rounding. Suppress hourly rates when estimated valid exposure is under 45 min. These are metadata-based estimates; final exposure should be independently verified from the NPZ timestamp and validity arrays with the existing daily-report method. Broadband veto time is not subtracted. All event rows are included, including flagged candidates.

## Session summary

| Session | Candidate rows | Recorded archives | Valid exposure (h) |
|---|---:|---:|---:|
| 20261221T194750Z_98132c | 64 | 576 | 4.7990 |
| 20261222T003716Z_744271 | 54 | 227 | 1.8831 |
| 20261222T023057Z_9276eb | 580 | 2043 | 17.0250 |
| 20261222T193317Z_2b81f0 | 109 | 723 | 6.0192 |
| 20261223T013512Z_7328ea | 247 | 561 | 4.6719 |
| 20261223T061620Z_2814e0 | 366 | 894 | 7.4449 |
| 20261223T134346Z_685d25 | 38 | 182 | 1.5081 |
| Total | 1458 | 5206 | 43.3511 |

Recorded exposure: 156120.128 s (43.3667 h). Valid exposure: 156064.128 s (43.3511 h). Covered span from first to last frame intervals: 156392.869 s. Valid fraction of that span: 99.7898%. Inter-session unrecorded intervals inside that span: 81.525, 33.897, 41.874, 37.481, 41.226, 36.741 s (total 272.742 s); invalid recorded exposure: 56 s (seven 8 s warm-ups). The final interruption between the seventh closed session and the active session is outside the analyzed span. Every closed session has a queue-overflow error, 512/512 peak queue depth, 2048 internally discarded samples and zero controller-reported lost samples. These counters do not capture all unobserved time. The user-provided journal independently confirms the seventh queue overflow at 15:14:31.926 UTC and systemd restart at 15:15:02 UTC.

## Daily and matched-window results

| UTC day | Valid hours (estimated) | All candidate rows | Candidates/valid h |
|---|---:|---:|---:|
| Dec 21 (partial) | 4.20 | 55 | 13.09 |
| Dec 22 | 23.95 | 707 | 29.52 |
| Dec 23 (partial) | 15.20 | 696 | 45.79 |
| Total | 43.35 | 1458 | 33.63 |

Same 00:00–15:00 UTC window: Dec 22, 522 candidates in 14.9635 valid h (34.8849/h); Dec 23, 690 candidates in 14.9613 valid h (46.1191/h). Relative increase: 32.20%. Highest eligible hourly rate: Dec 23 03:00–04:00 UTC, 72 candidates/h (approximately full coverage). Candidate duration median 0.0853 s; peak spectral-bin SNR median 18.47 dB; apparent frequency offset median -367.19 Hz. Quality labels: 1444 candidate, 12 review_long, 2 long_limit.

## Interpretation and limitations

These are detector candidate counts, not confirmed or unique meteor counts. Candidate fragmentation, persistent signals, interference, antenna/radar geometry, diurnal variation, observation conditions and classifier uncertainty may affect the comparison. The increase is descriptive and has not been attributed to the Ursid shower. Independent meteor/shower attribution and statistical inference require more data and validation. The active session and the rest of the planned campaign are excluded.

Next: process all closed sessions with the frozen v0.3 offline classifier; keep unknown as a separate category, and verify exposure using original archives. Develop a multi-day campaign report without modifying the production acquisition service.
