# Ursids 2026 — interim checkpoint, 25 December

Station: EA6AJT (JM19HN). Status: ongoing acquisition; exploratory results,
not a final campaign report. No acquisition change or release is authorized.
The evidence below comes from maintainer-supplied terminal excerpts, a
ten-event NPZ package and a desktop audit of a source snapshot. Keep the
original logs and closed-session manifests as the authoritative records.

## Snapshot and operational status

The source ZIP reviewed on 25 December (`meteor-graves(9).zip`, SHA-256
`81e9cd5777ab530fca3800b23501476a66c942ed235f429b4267293886a0c903`)
has no Git metadata. Its seven frozen classifier hashes match
`campaign_report.FROZEN`; the five deployed-file hashes recorded in the
[23 December deployment note](async-deployment-20261223.md) also match the
ZIP. The actual field executable was not rehashed during this checkpoint.
The recorded deployed commit remains `5eb4470`, not a new verification of HEAD.

The maintainer's metadata lists 22 real sessions: eight 1.0.0, three 1.1.0,
ten 1.1.1, one experimental 1.2.0-dev. Recorded config keys are identical
except queue_capacity_blocks (missing in the first 11, 512 in the last 11).
Effective hardware response and equivalence of detector versions are not
established by configuration equality. Keep versions separate.

The stop excerpts contain two 1.1.0 error endings with 64/64 peak IQ blocks
and eight 1.1.1 error endings with 512/512. Each records 2048 internally
discarded samples; these are not the total missed observing time.
The async trial session `20261223T205849Z_e618b0` started on 23 December
at 20:58:49.997 UTC. The archive health record at
2026-12-25T03:11:18.709Z (S003623) reports:

| Field | Reported value |
|---|---:|
| Elapsed time since session creation | approximately 30 h 12 min |
| Candidate counter at archive submission | 1043 |
| Frames / valid frames | 1407 / 1407 |
| Valid exposure in this archive | 30.016 s |
| Gaps / controller loss / internal discard / unknown loss events | 0 / 0 / 0 / 0 |
| Peak IQ queue / capacity | 2 / 512 |
| NPZ worker write duration | 0.576613 s |
| Consumer processing ratio | 0.161299 |
| Free storage after publication | 84.33 GiB |

This is favorable ongoing field evidence, not proof of no loss, no writer
backlog, uninterrupted RF illumination, causal benefit, or clean shutdown.
The async ratio excludes worker write time; it is not directly comparable
with synchronous processing. Subsequent files reported around 08:04 UTC
suggest ongoing progression, but a full subsequent health record and terminal
accounting were not supplied. Do not stop a healthy session to obtain them.

Host NTP point sample: synchronized, UTC, stratum 2, offset +1.137 ms,
jitter 1.461 ms, root distance 11.008 ms, system frequency correction
-14.775 ppm. This is not a measurement of SDR RF frequency accuracy,
sample-clock accuracy or historical timestamp uncertainty.

## Preliminary exposure and candidate rates

The maintainer's metadata-only calculation summed `valid_seconds` and
assigned each complete archive to its first UTC date. The daily snapshot
was non-atomic and includes an active session. All archive records considered
had a valid_seconds field; NPZ availability, precise validity locations,
overlap and same-cut candidate inventory were not independently checked.

| UTC date | Candidate rows | Estimated valid hours | Candidate/h | Day coverage |
|---|---:|---:|---:|---:|
| Dec 21 (partial) | 67 | 6.228 | 10.76 | 25.95% |
| Dec 22 | 707 | 23.949 | 29.52 | 99.79% |
| Dec 23 | 843 | 23.854 | 35.34 | 99.39% |
| Dec 24 | 847 | 23.996 | 35.30 | 99.98% |
| Dec 25 (partial) | 397 | 8.029 | 49.44 | 33.46% |
| This snapshot | 2861 | 86.056 | 33.25 | — |

Dec 22–24: 2397 rows in 71.799 estimated valid hours, 99.721% of 72 h.
The Dec 23 and Dec 24 rates remain approximately 19.7% and 19.6% above
Dec 22 after this provisional exposure correction. Dec 23 crosses the
detector version boundary; Dec 21 mixes early versions, and both start
and end days are partial. These are exploratory aggregate counts from
metadata, not a pooled version-stratified campaign report. Broadband
veto exposure was not subtracted. Use actual archived frame-centred hop
intervals and a verified input cut for final reporting.

A subsequent hourly estimate prorated archive valid_seconds across overlaps
with UTC hours, assuming uniform distribution inside each archive. The
following matched time-of-day window was chosen after inspection (not
preregistered):

| Date | Candidate rows [00:00,08:00) UTC | Approx. hours | Candidate/h |
|---|---:|---:|---:|
| Dec 22 | 256 | 7.9635 | 32.15 |
| Dec 23 | 364 | 7.9737 | 45.65 |
| Dec 24 | 348 | 8.0000 | 43.50 |
| Dec 25 | 394 | 8.0000 | 49.25 |

The last comparison gives a descriptive 53.2% rate increase relative to
Dec 22. All 72 complete-day hourly bins (Dec 22–24) exceed 45 minutes of
estimated valid exposure. The recurrent early morning and late morning
enhancements relative to the afternoon persist in this preliminary
normalization. Do not infer the physical cause or statistical significance
from this observation. Correlated/fragmented detections, geometry, receiver
response, interference, background and illumination history are unresolved.

The earlier [run 01](ursids-campaign-run01-analysis-20261223.md) already
observed, on detector 1.1.1 alone, a matched [00:00,15:00) increase of
32.20% in candidate rate and 51.37% in v0.3 meteor-like rate between
Dec 22 and 23. Its 1458 candidate rows include 455 meteor_like, 947 unknown
and 56 carrier_like suggestions. That report has a different closed-session
population and was not re-executed here. The increase before the evening
async deployment does not by itself establish an astronomical explanation.

## Candidate summaries and frequency concentration

The chronological readouts were different cuts of an evolving data set:
2591 (earlier count), 2861 (daily exposure), 2862 (descriptive event
statistics) and 2868 (later daily frequency summary, including 404 rows on
Dec 25). Do not combine counts and exposure from different cuts, or add
cumulative snapshots. All snapshots include flagged candidate rows.

For the 2862-row cut:
- quality: 2838 candidate, 22 review_long, 2 long_limit;
- duration min/median/mean/max 0.0427/0.0853/0.4930/120.0213 s;
- 2326 (81.27%) below 250 ms; 2688 (93.92%) below one second;
- peak-bin SNR median 18.38 dB, maximum 49.32 dB;
- 2117 (73.97%) occupy three adjacent peak-frequency bins:
  -378.91 (439), -367.19 (939), -355.47 Hz (739);
- 2565 (89.62%) occupy five adjacent peak-frequency bins from
  -390.62 to -343.75 Hz;
- 1317 (46.02%) have apparent peak-offset span below 1 Hz and 2529
  (88.36%) below 25 Hz.

In the later per-day frequency cut, the median and modal offset are both
-367.19 Hz on each date Dec 21–25 (mode proportions 31.34%, 35.93%,
33.10%, 28.69%, 36.14%). Stable modal bin at 11.71875 Hz spacing does
not exclude sub-bin drift. The apparent modal frequency is approximately
143049632.81 Hz. Treat it as an empirical observation, not a calibration
reference. Run 01 had previously found concentration in both meteor-like
and other suggestions; no frequency exclusion rule is justified.

The minimum reported duration follows the two-hit rule and 21.333 ms hop;
the overlapping 85.33 ms FFT windows are not independent measurements.
Duration and apparent frequency span depend on detector segmentation and
threshold, not just physical trail behavior.

## Exploratory event-only replay of ten clips

Input ZIP `meteor-analysis.zip`, SHA-256
`eaeea626e33a3da1bf929d650c8f891f413abddbc21a270f7762d5f6199382e9`:
ten consecutive event NPZs E000001–E000010 and session.json for the active
async session. No events.csv, health.jsonl or continuous spectra. The
review used original NPZ bytes and event metadata transcribed from the
maintainer's terminal, invoking the existing `classify.analyze` and
`classify.load_arrays` directly with the recorded hop and bin spacing.
This is not an official closed-copy run, no v0.3 results are asserted and
no original labels were altered.

| Event | Frames | Pre occupancy | Post occupancy | Event-only v0.1 suggestion |
|---|---:|---:|---:|---|
| E000001 | 4 | 4.3% | 16.7% | meteor_like |
| E000002 | 2 | 4.3% | 41.7% | unknown |
| E000003 | 4 | 8.7% | 8.3% | meteor_like |
| E000004 | 45 | 0% | 41.7% | unknown |
| E000005 | 3 | 4.3% | 25.0% | unknown |
| E000006 | 4 | 8.7% | 33.3% | unknown |
| E000007 | 4 | 0% | 25.0% | unknown |
| E000008 | 7 | 39.1% | 33.3% | unknown |
| E000009 | 8 | 4.3% | 16.7% | meteor_like |
| E000010 | 760 | 0% | 8.3% | unknown (flagged_live_event) |

Occupancy is the proportion of context frames with a strong cell (at
least 8 dB above archived global noise) in the near-peak band, not the
live detector's adaptive per-bin SNR. E000004 is visually compatible with
a decaying transient but fails the conservative v0.1 post-quiet gate
(20%); a trail tail, recurrent signal or other source remains possible.
E000008 also has pre-event occupancy. E000010 is review_long. Unknown
is abstention, not negative truth. These ten sequential candidates are
an exploratory sample, not a representative population or held-out test.
Do not tune gates against them and then reuse them for independent evaluation.
Review continuous context and non-triggered windows on closed copies.

The prior [independent v0.3 review](classifier-v03-independent-validation-run01.md)
already reports weighted visual-reference precision 97.50% and sensitivity
49.02% on a 100/366 stratified sample. The reference was single AI-assisted
visual review, not independent human or physical truth. No new classifier
is proposed here.

## Software audit

Desktop snapshot, Linux x86_64, Python 3.12.16, NumPy 2.3.5,
SciPy 1.17.0, Matplotlib 3.10.8. `python -m unittest discover -v`:
320 discovered, 311 passed, nine skipped (optional Chromium executable
unavailable), zero failures/errors, 38.237 seconds. This is not the pinned
Python 3.11 dependency environment, Windows/CI or ARM64 hardware validation.
The actual campaign and historical holdout artifact inventories were not
provided for replay. No production service or detector source was changed.

## Next gates

- Preserve original closed/interrupted observations and SHA-256 inventories;
  record provenance, coverage and every exclusion. Keep running async
  acquisition unchanged; record 72 h and clean closure only when observed.
- Use the existing campaign reporter on stable 1.1.1 and cleanly closed
  1.2.0-dev copies, separately normalized. Do not bypass terminal admission;
  1.0.0/1.1.0 require a separately documented eligibility policy. Compare
  metadata estimates with actual NPZ exposure and verify a single cutoff.
- Keep v0.3 frozen; independently sample stratified candidates and
  non-triggered windows; use human reviewers and continuous context,
  explicit uncertainty and sampling weights. Investigate frequency
  recurrence, alternative sources and fragmentation without changing
  scientific acquisition or automatically excluding bins.
- Complete dependency provenance in the reporting manifest (including its
  exposure helpers), benchmark long sessions on a separate desktop,
  and repeat pinned software/optional browser tests. Document the version
  and test gates; do not activate report scheduling or new firmware.
- After the campaign, characterize the RF/sample clock, VHF controls,
  sensitivity, false candidate rate and storage failure behavior using an
  isolated installation. Do not infer meteor velocity, unique counts,
  shower membership or optical ZHR from these observations alone.
- Propose extension through the Quadrantids and 10 January 2027 for
  comparable background windows, subject to maintainer approval and
  resource availability. No new observing calendar is committed here.
