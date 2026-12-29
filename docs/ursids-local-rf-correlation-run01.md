# Ursids 2026 — exploratory local RF activity correlation, run 01

**Date:** 2026-12-29 UTC  
**Station:** Meteor GRAVES / EA6AJT, JM19HN  
**Status:** observational cross-check; RF contamination hypothesis remains open.
No change to the original observations, acquisition or classifier.

## Question and sources

The operator reported using the nearby IC-7300 on the HF dipole in voice and
digital modes while the Airspy HF+ Discovery and Diamond X-30 were receiving
the GRAVES band. Local antenna coupling, receiver overload/blocking,
intermodulation, transmitted spurious emissions, or common-mode conducted
RF deserve investigation. Antenna height and nominally separate bands are
not proof of RF isolation. The receiver could be desensitized rather than
generate additional candidates.

- Operator-supplied QRZ ADIF export: 81 records, 24–29 December 2026 UTC;
  SHA-256 `855b440e3973e3d9accfa2df25ba31a15d2496aeb4b93a9bc6e6f2920955fd14`.
- Frozen campaign snapshot `ursids-20261229T110826Z.zip`, 6,346 logged
  candidate identities, 2026-12-21 to 2026-12-29 11:08:28.765244 UTC;
  SHA-256 `1b175c2aec29b24fcb4228b39f46d53a0bc18d79506babd6c314baad67fafad1`.
- Existing exploratory duration families described in the multicomponent and
  shape-exploration records. Use the observed duration groups descriptively:
  15.21–15.26 s and 16.18–16.30 s. These bounds are not classification rules.

ADIF records 66 FT8 contacts (40, 20 and 15 m, logged 20 W) and 15 LSB
contacts (40 m; logged 20, 40 and 100 W). Of these, 61 FT8 and 15 LSB contacts
fall inside the available campaign snapshot. The five FT8 contacts logged on
29 December from 14:02 to 14:54 UTC are not assessed: the snapshot ends at
11:08 UTC. Logged powers are declarations, not measured power at the Airspy.

## Method and limitations

ADIF TIME_ON and TIME_OFF are UTC. Each entry has minute granularity, including
the voice contacts that have identical start and end minute fields. Represent
each log record by an approximate half-open interval from the beginning of
the start minute to the end of the end minute. Merge overlapping windows and
repeat with padding of 2, 5 and 15 minutes on both sides. Classify no
candidate as locally generated. These are QSO time proxies, **not transmission
or PTT intervals**: FT8 QSOs alternate receive and transmit, station logs
do not record unanswered calls, tuning or other transmissions, and voice
start/end times can be approximate. The log may be incomplete on earlier
dates. No time outside a logged QSO can be called guaranteed RF-quiet.

The original snapshot recorded UTC as-is; the documented clock-discontinuity
hours on 28 December are not corrected or used as rate comparators. No ADIF
contacts were logged on 28 December. For the count-per-clock-hour comparison,
use only the UTC hours that contain the approximate QSO windows. All these
hours meet the prior snapshot's hourly qualification gate and have almost
complete valid frame exposure (13.0 nominal hours at zero padding; 14.0 at
2 and 5 minutes). Sub-hour clean exposure or veto exposure is not established,
and the two groups are not true TX/RX controls. Rates are descriptive nominal
clock-time rates; not estimates of meteor event rate or RF suppression.

## Logged activity

| UTC date | FT8 40 m | FT8 20 m | FT8 15 m | LSB 40 m |
|---|---:|---:|---:|---:|
| Dec 24 | 20 | 0 | 0 | 0 |
| Dec 25 | 19 | 14 | 8 | 0 |
| Dec 26 | 0 | 0 | 0 | 2 |
| Dec 27 | 0 | 0 | 0 | 10 |
| Dec 28 | 0 | 0 | 0 | 0 |
| Dec 29 | 5 (outside snapshot) | 0 | 0 | 3 |

## Candidate coincidence counts

| Approximate interval | Merged duration (h) | Starts inside | Candidate starts/h | Remaining clock time within same hours: starts/h |
|---|---:|---:|---:|---:|
| Logged QSO minutes | 2.117 | 68 | 32.13 | 39.05 |
| QSO minutes ±2 min | 4.233 | 157 | 37.09 | 37.58 |
| QSO minutes ±5 min | 6.167 | 247 | 40.05 | 35.36 |

Without padding, 63 candidates coincide with FT8 QSO minutes and five with LSB
QSO minutes. One of the 68 exceeds 2 s; none exceeds 10 s. Eight lie outside
the earlier exploratory frequency band. The 63 FT8-window starts span all 15
one-second phase bins of the UTC sequence; no physically meaningful
transmission phase alignment can be established from the ADIF times alone.
There is no stable rate increase across the three interval definitions,
but missed events from receiver blocking are also possible. Clock-time
counts cannot rule out coupling, causal interference or missed observations.

## Repeated-duration candidates

Count intersections (or boundary contact) of event intervals against the
minute-resolution QSO windows, and distance to their nearest interval.

| Observed duration | n | Intersect QSO | Within 2 minutes | Within 5 minutes |
|---|---:|---:|---:|---:|
| >10 s | 59 | 0 | 2 | 2 |
| 15.21–15.26 s | 28 | 0 | 1 | 1 |
| 16.18–16.30 s | 5 | 0 | 1 | 1 |

The fifth event of the ~16.2 s family (not one of the four blinded review
examples) is at 2026-12-25 00:55:33.005 UTC, 16.2133 s,
peak offset -1304.69 Hz. It ends approximately 71.8 seconds before the next
logged FT8 minute at 00:57 UTC, on 40 m. Previously examined C13 is at
2026-12-25 01:01:59.501 UTC, 15.232 s, peak offset -1140.62 Hz; it starts
approximately 119.5 seconds after the end of the approximate 00:58–01:00 UTC
QSO window. Both are plausible cases for a fine-grained TX log cross-check;
neither establishes a physical correlation.

Twelve of the 28 ~15.23 s events and two of the five ~16.2 s events occur
before the first QSO in the supplied export (24 December 22:21 UTC).
The original four ~16.2 s blinded examples occur on Dec 22, 23 and 27;
none is close (within 5 min) to a logged QSO. They cannot be attributed
to the recorded contacts, although unlogged activity remains possible.

## RF interpretation

The FT8 transmit/receive period is 15 s, with approximately 12.6 s actual
waveform transmission. Detector durations of 15.23 or 16.2 s do not uniquely
match this timing; an affected receiver response, PTT and threshold
segmentation might have different duration. The common FT8 dial frequencies
in the ADIF do not yield an exact integer harmonic at 143.050 MHz:
7.074 x 20 = 141.480 MHz, 14.074 x 10 = 140.740 MHz and
21.074 x 7 = 147.518 MHz. This simple arithmetic does not address actual
audio offset, other spurs, nonlinear mixing or out-of-band overload. On
40 m near 7.1525 MHz a 20th harmonic would lie near 143.05 MHz; a logged
LSB dial frequency such as 7.153 MHz does not prove a measurable harmonic
or specify the instantaneous emitted spectrum. No source identity is
claimed for the repeated families.

Manufacturer specification: Airspy HF+ Discovery maximum RF input is
+10 dBm (10 mW), an absolute input limit, not a recommended operating
level or an overload threshold. 100 W is +50 dBm; even 40 dB of isolation
leaves +10 dBm, without margin. Do not intentionally transmit near an
unprotected or uncharacterized SDR to reproduce suspected interference.
Keep RF operation and passive scientific acquisition separate until
safe input isolation/filtering has been verified. A suitably specified
143 MHz preselector can help with powerful HF out-of-band coupling;
it cannot reject an unwanted signal already in the passband. Measure the
isolation and power handling with appropriate instrumentation/protection
before a controlled test; document any changes outside the ongoing campaign.

Sources:
- ADIF 3.0.4 specification (UTC time fields): https://www.adif.org/304/ADIF_304.htm
- WSJT-X User Guide (15-second FT8 sequences, waveform table, ALL.TXT):
  https://wsjt.sourceforge.io/wsjtx-main_en.html
- Airspy HF+ Discovery manufacturer specifications:
  https://airspy.com/airspy-hf-discovery/

## Recommended next evidence

1. Preserve the ADIF privately. Obtain WSJT-X `ALL.TXT` (or its monthly/yearly
   segments), via File > Open log directory. The UTC TX records can include
   CQ transmissions and unsuccessful attempts not present in the ADIF.
   They indicate software transmissions, not independent RF-power/PTT truth.
   Check actual configuration, timestamps and any missed transmissions.
2. Obtain an updated read-only candidate and exposure snapshot after the
   29 December afternoon QSOs. Join actual TX slots with original spectral
   archives, broadband veto and noise-floor/valid-frame diagnostics.
   Compare TX and RX slots in the same operating session, including phase
   locking and local effects on recorded events and absent events.
3. For prospective experiments log actual PTT or RF-forward-power intervals
   on a synchronized UTC clock. Conduct a controlled, separately documented
   RF coexistence test only after safe receiver input isolation is verified.
   Keep the observer configuration unchanged during the observational
   campaign unless a safety or documented data-integrity intervention is
   needed.
4. Do not turn time proximity into a hard candidate veto or label all
   rectangular shapes as local interference. Retain the original logs and
   any future RF context as separate evidence.

## Reproduction

The Python standard-library script checks both frozen input SHA-256 hashes,
parses the ADIF field lengths, merges approximate QSO time windows and
outputs a de-identified candidate linkage table (no correspondent details)
and summary. It writes no source changes. Two fresh executions returned
identical outputs and manifest.

Script SHA-256:
`1539fd71f23427428ef2c92daa2638e850f4ce0c0dc32ed5e706213f119f6152`.

```powershell
python -B correlate_ursids_adif.py `
  --adif C:\repos\ea6ajt.454271.20261229191149.adi `
  --snapshot C:\repos\ursids-20261229T110826Z.zip `
  --output local-rf-correlation-replay
```

The result ZIP contains the script, summary, de-identified 6,346-row link
table and manifest. Retain it outside Git with the original inputs. No
software regression requirement is triggered because neither project code nor
field behavior was modified. This is post hoc development evidence, not
independent validation of a source-classification rule.
