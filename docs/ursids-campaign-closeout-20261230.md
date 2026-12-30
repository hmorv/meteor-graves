# Ursids 2026 — campaign closeout

**Station:** Meteor GRAVES — EA6AJT, JM19HN, Palma de Mallorca  
**Campaign window:** 2026-12-21 00:00:00 to 2026-12-30 00:00:00 UTC (exclusive)  
**Issued:** 2026-12-30 UTC  
**Status:** field acquisition closed; final candidate/exposure snapshot assessed.
Physical-source attribution remains unresolved. No meteor count, ZHR or
classifier promotion is claimed.

## 1. Acquisition closure and evidence

The station operator reported NTP synchronized at 00:09:02 UTC on December 30.
The detector stopped on request at 00:09:09 UTC. systemd returned
`Result=success`, `ActiveState=inactive`, `SubState=dead`, and the journal
reported publication of the final spectral archives S004291 and S004292.
Session `20261228T122229Z_41a7d4` ended with 6,037,453 frames, 1,225
candidates and zero reported gaps in the terminal progress lines.
Two candidates from that session started after the fixed campaign cutoff
and are outside the campaign total. The full terminal health accounting
and raw NPZ payloads are not part of this derived export: a successful
service stop is not a proof of complete asynchronous writer accounting.

The same read-only campaign analysis script (v1.0.0) used on December 29
was run after stopping acquisition. The 16 ZIP members pass CRC checks.
There are 6,732 unique (session ID, candidate ID) rows and 24 session
metadata records. Counts agree across candidate, hourly, daily and
session-hour tables; hourly session exposure sums agree within CSV rounding.
All 6,346 rows from the earlier snapshot are unchanged, with 386 additional
candidates after its cutoff of 2026-12-29 11:08:28.765244 UTC.
All 22,220 earlier archive inventory rows are also unchanged. This is
inventory consistency (size, mtime and recorded metadata), not a
byte-for-byte raw archive checksum comparison.

| Evidence | SHA-256 |
| --- | --- |
| `ursids-final-20261230.zip` | `172df04b286495a5704c0328f5558cdd103ccc59d4df2076637aecc41116a330` |
| `ursids-20261229T110826Z.zip` | `1b175c2aec29b24fcb4228b39f46d53a0bc18d79506babd6c314baad67fafad1` |
| Operator-supplied closure and export console transcript | `510785c2aca61a2c026ce8e64cf2408a694c275a8c1b5ad37eecd3fa254b1e28` |

The export scanned 23,782 continuous spectral archive files (33,446,448
total archived frames and 18,677,337,812 bytes across the inventory,
including files and frames after the cutoff), with no reported archive
read errors. The last candidate in the campaign started at
2026-12-29 23:58:51.018 UTC. The earliest archived frame is
2026-12-21 17:13:48.084084 UTC. The derived ZIP is not a raw-data backup.

## 2. Exposure and candidate rates

Use recorded UTC, with no retrospective correction or interpolation.
The two UTC hours starting 2026-12-28 11:00 and 12:00 remain excluded
from all rate comparisons because of the documented power/clock incident.
The first has a reported 13.872 s archive overlap with a prior session;
the second is explicitly excluded. Their 84 candidate starts are retained
in raw totals. Eighteen hours on December 21 are unqualified: seventeen
have no valid exposure and one has only 1,109.263 s valid exposure and
two candidates. Valid exposure is nominal frame count times inferred hop;
the unqualified summed exposure is not deduplicated.

| Quantity | Value |
| --- | ---: |
| Calendar hours | 216 |
| Recorded exposure, all in-window archive contributions (h) | 198.048 |
| Valid exposure, all contributions including withheld clock hours (h) | 197.994 |
| Qualified UTC hours (at least 2,700 s valid; other gates applied) | 196 |
| Valid exposure in qualified hours (h) | 195.715 |
| Candidate starts, all | 6,732 |
| Candidate starts in qualified hours | 6,646 |
| Withheld starts (retained) | 86 |
| Qualified candidate rate (per valid h) | 33.958 |
| Broadband-flagged valid time in qualified hours (s) | 131.093 |
| Fraction of qualified valid time broadband-flagged | 0.0186% |

All qualified valid time has broadband status available. No veto-adjusted
rate is derived because event eligibility is not independently mapped
to a veto-adjusted exposure denominator. The observed fraction of vetoed
time does not measure total interference or loss of sensitivity.

### Daily counts and rates

Rates use only candidates and exposure in qualified hours.
Column "Outside" is the descriptive rate per qualified valid hour
outside the pre-existing exploratory frequency interval
[-402.19, -332.19] Hz. It is not a meteor selection; the same denominator
is used for the raw and out-of-band candidate rates.

| UTC date (Dec) | All candidates | Qualified hours | Qualified candidates | Qualified valid h | Rate/h | Outside/h |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 21 | 67 | 6 | 65 | 5.912 | 10.99 | 1.01 |
| 22 | 707 | 24 | 707 | 23.950 | 29.52 | 2.76 |
| 23 | 843 | 24 | 843 | 23.854 | 35.34 | 3.73 |
| 24 | 847 | 24 | 847 | 24.000 | 35.29 | 3.96 |
| 25 | 807 | 24 | 807 | 24.000 | 33.63 | 2.75 |
| 26 | 796 | 24 | 796 | 24.000 | 33.17 | 4.42 |
| 27 | 892 | 24 | 892 | 24.000 | 37.17 | 4.46 |
| 28 | 857 | 22 | 773 | 22.000 | 35.14 | 6.91 |
| 29 | 916 | 24 | 916 | 24.000 | 38.17 | 7.42 |

The highest daily raw and qualified rates occur on December 29, not on
the planned December 22 maximum observation day. The highest qualified
hour is December 28 05:00 UTC, with 82 candidates. A calendar date or
rate maximum is not evidence of shower membership.

### Equivalent UTC hours and version sensitivity

Exclude the incomplete installation date (December 21). Use the intersection
of qualified clock hours across December 22–29: 00–10 and 13–23 UTC
(22 hours per date). This final descriptive comparison retains the planned
date periods but was calculated after acquisition; it is not a new preregistered
hypothesis test. Aggregate numerators and valid exposure before division.

| Period | Qualified hours used | Valid h | Starts | Total/h | Outside/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dec 22 (planned maximum day) | 22 | 21.950 | 617 | 28.11 | 2.60 |
| Dec 23–26 | 88 | 87.853 | 2,906 | 33.08 | 3.62 |
| Dec 27–29 (reference period) | 66 | 66.000 | 2,371 | 35.92 | 6.47 |

The final export's original 18-hour reference-window comparison is
also retained in `reference_windows.csv`; the common 17 offsets are
13:00 to 05:59 UTC the next day. For the planned maximum window
(Dec 22–23), the rate is 31.46/h; for Dec 28–29 it is 35.00/h.
The original `hourly_profiles.csv` contains a Dec 27–28 profile only;
it should not be relabelled as Dec 27–29.

All 24 session metadata records report the same principal configured
settings: Airspy HF+ receiver, 192,000 samples/s, 16,384-point FFT,
4,096-sample hop (21.333 ms), Hann window, 11.71875 Hz/bin, 13 dB
threshold, two consecutive trigger frames, 0.25 s closing interval,
8 s warm-up, 60 s baseline, 143.040 MHz tuning, nominal 143.050 MHz
reference, +/-2,500 Hz analysis half-bandwidth, fixed gain and reported
zero attenuation/preamp flags. Recorded detector versions nevertheless
differ:

| Version | Sessions | All campaign candidates | Nominal valid h (all contributions) |
| --- | ---: | ---: | ---: |
| 1.0.0 | 8 | 11 | 1.733 |
| 1.1.0 | 3 | 1 | 0.287 |
| 1.1.1 | 10 | 1,547 | 48.986 |
| 1.2.0-dev | 3 | 5,173 | 146.988 |

Identical configuration fields do not demonstrate identical detection
efficiency across releases. December 22 uses 1.1.1; 1.2.0-dev begins
December 23 at approximately 20:59 UTC. Therefore comparisons spanning
the upgrade are descriptive and the same-version check below is important.

| 1.2.0-dev full-day periods, same 22 UTC hours/day | Valid h | Starts | Total/h | Inside/h | Outside/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dec 24–26 | 66.000 | 2,192 | 33.21 | 29.50 | 3.71 |
| Dec 27–29 | 66.000 | 2,371 | 35.92 | 29.45 | 6.47 |

The later increase in this comparison is almost entirely in out-of-band
candidates, while the inside-band rate changes little. The two components
have the same exposure denominator. Whether this frequency-dependent
change reflects propagation, interference, illumination or meteor activity
is not established. The 24–29 matched-hour candidate rate is 46.71/h
at 00–07 UTC and 19.54/h at 16–23 UTC, for equal nominal exposure
(48 h each). This is a strong descriptive daily modulation, not a
measurement of radiant activity or a confirmed meteor-rate profile.

## 3. Candidate morphology and source ambiguity

All 6,732 candidates have a recorded peak offset; 5,857 (87.00%) fall
inside the exploratory band, 875 outside. The most common individual
offset is -367.19 Hz (2,146 candidates); the next is -355.47 Hz (1,940).
Median recorded duration is 0.0853 s and median peak-bin SNR is 18.20 dB.
There are 5,540 durations <=0.25 s, 1,016 >0.25–2 s and 176 >2 s
(including 64 >10 s). These are trigger measurements, not physical trail
lifetimes or independent source counts.

The separate frozen and exploratory experiments on the earlier snapshot
are not extrapolated to all 6,732 candidates:

- [Blind review](ursids-blind-review-holdout-run01.md): 60 candidate
  and 60 matched control windows. Visual finite transients: 37/60 vs
  6/60. Meteor-compatible labels: 18/60 vs 1/60; these are subjective
  compatibility labels, not confirmed detections. In 59 graph-complete
  pairs, near-peak regions appeared in 56 candidate windows and
  eight controls. One reviewer, assisted example, context-label ambiguity,
  selection by duration/band and trigger conditioning limit interpretation.
- [Shape exploration](ursids-shape-exploration-run01.md): variation in
  contrast and region plateau fraction distinguish some visual morphologies
  descriptively; stable rectangular duration families recur. Contextual
  persistence alone does not distinguish all rectangular events.
  The identity of their sources remains unknown.
- [Local RF/WSJT-X investigation](ursids-wsjtx-correlation-run02.md),
  including the expanded section 8: 363 matched nominal TX/RX slots had
  55 vs 61 candidate starts. In 54 spectrally complete pairs across
  40, 20 and 15 m, median paired noise difference was -0.014 dB with zero
  broadband-veto frames in either state. These observations weaken a
  straightforward widespread FT8-interference explanation for the tested
  periods, but do not prove isolation, no sporadic interference, no
  desensitization or no influence of higher-power voice transmissions.
  Later Dec 29 TX was not assessed by that spectral experiment.

No candidate is removed by a Doppler band, duration, rectangular shape
or local TX rule. No new classifier is trained or promoted. The number
of physically confirmed meteors and shower members is not determined.

## 4. Scientific conclusion and disposition

This campaign demonstrates an operational passive receiver and a substantial
candidate dataset, with explicit exposure and timing controls, plus
evidence that many triggers correspond to visible time-frequency structure.
The measured candidate rates do not show a distinct increase centred on
the planned Ursids maximum day relative to the subsequent observing periods.
This **does not demonstrate absence of Ursid meteors**. Background
variation, changing software release, observing geometry, illumination,
interference, lack of calibrated detection efficiency and uncertain source
identification prevent a robust estimate of the shower contribution.
No Poisson confidence interval or significance claim is made: the arrival
process and independence assumptions have not been established.

Field acquisition is closed. Retain the original sessions unchanged,
including interrupted sessions, post-cutoff tails, original health
records and candidate archives. Create a durable copy on a separate disk
and verify a source SHA-256 manifest; the small derived ZIP alone is not
sufficient. Before any claim of full terminal writer conservation, inspect
the actual terminal health records against the archive inventory.
Preserve private observations, radio logs, review keys, classifier results,
scripts and provenance outside Git; commit this concise report and the
existing evidence documents only.

For the next campaign, retain a stable reviewed acquisition configuration,
fix UTC analysis windows and reference periods in advance, record actual
local PTT/RF state if available, obtain an independently reviewed sample
with explicit central/context labels and seek corroboration from an
independent station. Do not select or tune a physical classifier on the
same holdout and present it as independent validation.

## 5. Reproduction

The derived snapshot was generated after the detector stopped:

```bash
/usr/bin/python3 -B ~/analyze_ursids_campaign.py \
  --data ~/meteor-graves/data \
  --out ~/meteor-graves-validation/ursids-final-20261230 \
  --start 2026-12-21T00:00:00Z \
  --end 2026-12-30T00:00:00Z \
  --exclude-hour 2026-12-28T11:00:00Z \
  --exclude-hour 2026-12-28T12:00:00Z \
  --pause-ms 0
```

Retain the actual script used on the station, its hash and the frozen input
ZIP (do not overwrite the output directory). For direct numerical replay
of the headline rates and matched-hour comparison from the delivered ZIP,
the following uses Python's standard library. Run from a directory
containing the ZIP.

```python
import csv
import hashlib
import io
import zipfile
from pathlib import Path

p = Path("ursids-final-20261230.zip")
assert hashlib.sha256(p.read_bytes()).hexdigest() == (
    "172df04b286495a5704c0328f5558cdd103ccc59d4df2076637aecc41116a330"
)
with zipfile.ZipFile(p) as z:
    assert z.testzip() is None
    h = list(csv.DictReader(io.StringIO(z.read("hourly.csv").decode())))
    e = list(csv.DictReader(io.StringIO(z.read("events_snapshot.csv").decode())))
assert len(e) == len({(r["session"], r["event_id"]) for r in e}) == 6732
q = [r for r in h if r["qualified"] == "True"]

def summarize(rows):
    v = sum(float(r["valid_seconds"]) for r in rows) / 3600
    n = sum(int(r["candidates"]) for r in rows)
    o = sum(int(r["outside_band"]) for r in rows)
    return len(rows), v, n, n / v, (n - o) / v, o / v

common = set.intersection(*[
    {r["hour_utc"][11:13] for r in q
     if int(r["hour_utc"][8:10]) == day}
    for day in range(22, 30)
])
print("All qualified:", summarize(q))
for start, stop in [(22, 22), (23, 26), (24, 26), (27, 29)]:
    rows = [r for r in q if start <= int(r["hour_utc"][8:10]) <= stop
            and r["hour_utc"][11:13] in common]
    print(start, stop, summarize(rows))
```

Columns printed by the helper: count of qualified hours, valid hours,
candidate starts, total/h, inside/h, outside/h. The ZIP additionally
contains the original hourly counts, phase-contingent reference windows,
archive inventory, issues, session metadata and five derived plots.
