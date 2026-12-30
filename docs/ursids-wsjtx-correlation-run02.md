# Ursids 2026 — local RF investigation, WSJT-X TX/RX slot correlation

**Date:** 2026-12-29 UTC  
**Station:** Meteor GRAVES — EA6AJT, JM19HN  
**Status:** retrospective exploratory evidence. No change to acquisition,
detector, original observations or classifier. Not a controlled RF-isolation test.

## 1. Input and timing scope

Follow-up to the previous ADIF QSO-window correlation
(`ursids-local-rf-correlation-run01.md`). The station operator exported a
date-filtered WSJT-X ALL.TXT on the PC. Its timestamps correspond to
software activity, not measured PTT or actual RF forward power. There were
54,272 recognized dated FT8 lines: 53,816 RX decode lines and 456 TX
message lines. First logged activity: 24 December 21:35:15 UTC; last:
29 December 15:14:00 UTC. No earlier WSJT-X activity is present in the
supplied extract. This does not exclude other software, voice, manual tune,
unlogged transmissions or clock error.

The campaign candidate snapshot still cuts off at 29 December 11:08:28.765244
UTC (6,346 candidates); 421 TX lines on 24–25 December fall within the
snapshot. The 35 TX lines on 29 December fall after the cutoff, and cannot
be compared here. Multiple messages can occupy one nominal sequence, notably
when changing messages or starting late. A TX line is not one independent
transmission. No decoded message text, counterpart callsigns or private
operator log are copied into results.

The analysis checks these frozen SHA-256 fingerprints:

| Source | SHA-256 |
|---|---|
| WSJT-X extract | `cbf5779f314af8716b326ccf8e822876ebcf2ebb10fb5c2d617d74df2c53b6d5` |
| Campaign snapshot | `1b175c2aec29b24fcb4228b39f46d53a0bc18d79506babd6c314baad67fafad1` |
| Blind holdout archive subset | `78d0890913204a48cb918ca41237b573898803ef9375b4a33fb71cc24a63da6b` |
| Rectangular archive subset | `7160ce97510d3f9179ea64c704e303716d440aa7394c02486efa490e189ff759` |
| Multicomponent control archive subset | `ad9b5dd173f443e480dfae5e1c49b5b8d2b643975a6745c863e730e36c56be56` |

## 2. Logged slots and matching method

Assign each record to its containing 15 s UTC sequence, using the floor of
its timestamp divided by 15. Most TX timestamps fall exactly on a
boundary; late TX entries exist. Classify observed slots as TX-only,
RX-only (at least one decode and no TX message in that sequence) or mixed.
Unknown slots are not assumed RF-quiet. RX-only slots are conditional on
a decoded message; they cannot establish absence of transmission. PC-to-Pi
clock alignment has not been independently measured for the historical
period. All used times lie in qualified snapshot UTC hours and outside the
documented 28 December clock discontinuity.

421 in-snapshot TX lines map to 395 distinct slots, including three mixed
TX/RX slots. Counting candidate **starts** within each half-open slot:

| Logged slot type | Slots | Nominal hours | Candidate starts | Starts/h | Starts >10 s |
|---|---:|---:|---:|---:|---:|
| TX-only | 392 | 1.633 | 62 | 37.96 | 1 |
| RX-only | 1113 | 4.638 | 160 | 34.50 | 2 |
| Mixed | 3 | 0.013 | 0 | 0 | 0 |

All slots are not equally distributed across time, dial frequency or
operating conditions. The all-logged-slot comparison is not an adequate
controlled contrast. The primary local comparison therefore uses TX-only
slots for which all TX log timestamps are exactly on the UTC boundary and
only one dial frequency is recorded. Match each to the immediately
following RX-only sequence at the same frequency and date; use the previous
one if the next is unavailable. Use no RX slot twice. This is a fixed
deterministic post-hoc comparison, not a random experiment. Unknown and
mixed slots remain excluded. Counts refer to candidate starts, not
meteor detections.

## 3. Adjacent TX/RX comparisons

| Quantity | TX | RX |
|---|---:|---:|
| Matched slots | 363 | 363 |
| Nominal time (hours) | 1.5125 | 1.5125 |
| Candidate starts | 55 | 61 |
| Candidate starts/nominal hour | 36.36 | 40.33 |
| Slots with at least one candidate start | 47 | 55 |
| Starts outside prior exploratory band | 7 | 9 |
| Starts >2 s | 1 | 2 |
| Starts >10 s | 1 | 1 |
| Median recorded candidate duration (s) | 0.0853 | 0.0853 |
| Median recorded candidate SNR (dB) | 17.28 | 18.22 |

For the 363 matched comparisons there are 35 with more starts in TX,
43 with more in RX and 285 ties. These are adjacent nominal slots, not
independent meteor exposures. By WSJT-X dial frequency:

| MHz | Pairs | TX starts | RX starts |
|---|---:|---:|---:|
| 7.074 | 252 | 33 | 38 |
| 14.074 | 72 | 12 | 13 |
| 21.074 | 39 | 10 | 10 |

No increase in recorded candidate starts during matched TX slots is apparent.
The difference is small in absolute counts and does not establish a
decrease caused by receiver desensitization, nor absence of local
interference. A change to missed-signal probability cannot be evaluated
without independently known inputs. Use nominal slot hours, not known
transmitter on-time or dead-time-/veto-adjusted meteor exposure.

## 4. Spectral check using archives already available

The existing archive subsets were selected for morphology development,
not this TX experiment. Search their NPZ inventories for data overlapping
the 363 pairs. Only 15 unique archives overlap these slots. Verify identical
bytes wherever an archive occurs in several supplied bundles; verify
snapshot inventory size, frame count, timestamp bounds, increasing
timestamps and 21.333 ms hop. Do not recover missing frames. Require at least
95% nominal valid frame coverage independently on both sides, the same
session and segment, and non-overlapping timestamps. Keep broadband frames
in the denominator: their proportion is an outcome of interest.

Only ten of the 363 pairs satisfy this full 15 s spectral gate, all on
25 December (nine 40 m, one 20 m). The archived noise estimate is the
stored `noise_dbfs` (global spectral noise estimate) and broadband status
is the original detector flag. Aggregate by slot, not by treating
overlapping FFT frames as independent trials.

| Metric | TX | RX | Median paired TX minus RX |
|---|---:|---:|---:|
| Median slot noise (dBFS) | -122.215 | -122.252 | +0.0081 dB |
| Median slot 95th percentile noise (dBFS) | -121.453 | -121.474 | -0.0054 dB |
| Valid archived frames | 7008 | 7030 | — |
| Original broadband-veto frames | 0 | 0 | — |

The paired noise-median differences range from -0.263 to +0.065 dB.
Separately compare the first **nominal** 12.6 s of each slot (approximate
FT8 waveform duration, not a measured on-air interval). Twelve pairs
pass the coverage gate for this shorter window. The median paired noise
difference is -0.0192 dB (range -0.271 to +0.113 dB), with zero broadband
flags among 7066 TX and 7086 RX valid frames. These are additional
descriptive checks, not independent samples.

The measured subset shows no broadband noise rise or broadband veto
associated with logged FT8 TX. It cannot exclude narrowband products,
compression without a noise rise, loss of sensitivity, interference at
other times/frequencies, or poorly logged transmissions. In particular,
there is no full spectral coverage of the 15 m tests, later Dec 29
transmissions or LSB at 100 W. No controlled attenuation or power
measurement at the SDR input is available.

## 5. Long rectangular candidates and phase alignment

The previous ADIF correlation identified two of these events within two minutes of logged QSOs; a third was approximately 6.1 minutes away.
The finer WSJT-X log intersects three out of the 59 >10 s candidates with
known TX/RX slots (two belonging to the 15.21–15.26 s family, one to
16.18–16.30 s). The other 56 are outside a logged software activity slot;
they cannot be labelled transmitter-off.

| Candidate | Event start UTC | Duration (s) | Nominal slot at start | Overlap with nominal TX slots (s) |
|---|---|---:|---|---:|
| E000933 | 25 Dec 00:55:33.005 | 16.2133 | RX | 4.218 |
| E000938 (C13) | 25 Dec 01:01:59.501 | 15.2320 | TX (last 0.499 s of slot) | 0.499 |
| E000939 | 25 Dec 01:06:05.197 | 15.2533 | RX | 5.450 |

All three originate in session `20261223T205849Z_e618b0`. E000933 starts
3.005 s into an RX-labelled slot and continues into the next TX slot.
C13 starts just before the RX-labelled slot and persists until 01:02:14.733
UTC (14.733 s after the start of RX). Its known separate short structure
near the usual candidate frequency is visible during the nominal RX slot.
The 15 s slot includes more than the FT8 waveform transmission, approximately
12.6 s under normal conditions; the final 0.499 s alone is not proof of
actual RF transmission. E000939 starts 5.197 s into an RX slot and persists
across the boundary into a TX slot. None is a simple time-locked copy of
the local nominal TX interval.

The included plot `long-events-tx-rx.png` overlays the nominal software
slots on the archived spectrum of C13 and E000939, showing that the strong
horizontal feature continues across the TX/RX boundary. The plot displays
power above the archived global noise estimate, with clipping at 0–35 dB;
white dashed lines delimit the original candidate interval. Only available
archives are shown; no reconstructed spectral data. E000933's continuous
archive is not in the supplied subsets, so it remains a time-only comparison.

## 6. Interpretation and next steps

The new results weaken the hypothesis that the recurrent ~15.23 s and
~16.2 s rectangular signals are directly caused by ordinary logged FT8
transmissions from the local IC-7300. That is not identification of their
true source and not an RF coexistence qualification of the installation.
A simple local TX gate would not account for the observed timing and must
not be introduced from this evidence. Our prior ADIF observation that
many examples predate the first supplied contact still holds. The software
log is absent before 24 December 21:35 UTC, not proof of RF silence then.

For the next refinement:

1. Obtain a fresh read-only candidate/exposure snapshot covering the
   29 December afternoon FT8 operation; preserve the historical one.
2. Consider a separate, bounded export of complete continuous archived
   blocks for preselected TX/RX neighbours, **chosen without using
   candidate appearance**. This would reduce the selected-archive bias,
   extend coverage across all logged HF bands and allow the same raw/veto
   comparison. Do not copy entire archives unnecessarily or interrupt
   live acquisition.
3. For prospective comparisons record actual UTC PTT/RF state and verify
   clocks. SSB remains an open case. Do not intentionally transmit near an
   unprotected or uncharacterized SDR; verify RF isolation/protection
   first as described in the ADIF correlation report. The receiver's
   specified maximum input is not a suitable test target.
4. Continue investigating duration/frequency recurrence and concurrent
   spectral structures, preserving uncertainty. Do not subtract these
   observations from the campaign or assign a physical class. Keep
   acquisition and scientific parameters unchanged.

## 7. Reproduction

The Python wrapper requires Python >=3.11 and NumPy (Matplotlib only for
optional plot). It verifies all source SHA-256 values, unique identities,
archive-copy equality, and original inventory. Two fresh executions under
Python 3.12.16/NumPy 2.3.5 on Linux yielded identical six numerical CSV/JSON
files and the manifest; the optional plot was inspected visually. No
project software or deployment regression is claimed.

```powershell
python -B correlate_ursids_wsjt_tx.py `
  --log C:\repos\ursids-wsjtx-all.txt `
  --snapshot C:\repos\ursids-20261229T110826Z.zip `
  --holdout C:\repos\ursids-blind-holdout.zip `
  --rectangular C:\repos\ursids-rectangular-delta.zip `
  --controls C:\repos\ursids-multicomponent-controls-delta.zip `
  --output wsjtx-replay `
  --plot
```

Analysis script SHA-256:
`8d3771187fb4cf442a4731b6f21155f50eb46ea51df9672c202b77f7ca54d52f`.

The ZIP contains the script, all logged-slot summaries, matched slot table,
long-event overlap table, archive coverage/metric table, archive fingerprints,
JSON summary, numerical-output manifest, plot and this report. Retain the
private original WSJT-X log separately. Neither counterpart callsigns nor
message contents are included. Results are descriptive, not a new independent
classifier validation.

## 8. Expanded candidate-agnostic TX/RX spectral sample (run 03)

The bounded follow-up proposed in section 6 is complete. This is a
retrospective diagnostic of the same campaign, not an independent campaign
or physical validation. From the 363 previously matched nominal adjacent
TX/RX pairs, the frozen plan selected 18 pairs per HF dial frequency using
slot timing, archive coverage and a fixed seed (20261230), without candidate
appearance as a selection criterion. The 108 continuous NPZ archives are
disjoint between pairs within this export. Six archives were present in
earlier exports (byte-for-byte identical), affecting five pairs; the other
49 pairs are also assessed separately. All observations belong to session
`20261223T205849Z_e618b0`, on 24–25 December UTC.

Input checks passed: frozen plan and exporter fingerprints, session metadata,
ZIP CRC, archive inventory, sizes and payload hashes, ordered UTC timestamps,
unchanged 427-bin frequency grid (11.71875 Hz/bin), and original 13 dB
threshold. All 54 pairs pass the single-segment and >=95% valid-frame coverage
gate, both over the full 15 s nominal slot and its first 12.6 s. The minimum
full-slot coverage estimated from frame count times hop is 99.982%; frame-grid
rounding can slightly exceed 100%.

| Source | SHA-256 |
| --- | --- |
| Expanded spectral ZIP | `6bca8ebdca287d92bbece56d0aab2c4a643030ca12b82d2341778e460e895615` |
| Selection plan | `a3b4779e1e0ee076bd7a40c126c5b8309e4bf9e756204e22963bca670ce0be4a` |
| Exporter | `7c4881718f8521508b448fa25dfa030e217214b5e7c467c824a1486c01229987` |
| Session metadata | `f618312fe8246d2d72e930f3bf9464a70178c661f511c33b44d6bf2672eb4d15` |
| Candidate snapshot (same as run 02) | `1b175c2aec29b24fcb4228b39f46d53a0bc18d79506babd6c314baad67fafad1` |

### Full-slot comparison

Noise differences are medians of the within-pair differences in each
slot's median archived noise estimate, TX minus RX. Candidate counts use
event start times, not event/frame overlap.

| HF band | Pairs | Median paired noise difference (dB) | Candidate starts TX / RX | Broadband-veto frames TX / RX |
| --- | ---: | ---: | ---: | ---: |
| 40 m (7.074 MHz) | 18 | +0.0061 | 1 / 4 | 0 / 0 |
| 20 m (14.074 MHz) | 18 | +0.0001 | 4 / 4 | 0 / 0 |
| 15 m (21.074 MHz) | 18 | -0.0320 | 3 / 7 | 0 / 0 |
| All | 54 | -0.0140 | 8 / 15 | 0 / 0 |
| Fresh pairs only | 49 | -0.0136 | 7 / 14 | 0 / 0 |

All slots combined contain 37,971 TX and 37,963 RX valid frames (13.5 min
nominal exposure per state). The median paired noise difference ranges from
-0.266 to +0.175 dB; the median paired difference in the 95th-percentile
noise estimate is -0.0116 dB. The first-12.6-s sensitivity check yields
-0.0098 dB (range -0.272 to +0.210 dB), with zero broadband flags among
31,899 TX and 31,894 RX valid frames. These are descriptive, paired
comparisons, not equivalence tests; frames are temporally dependent.

Threshold-support frames (valid, peak-bin SNR >=13 dB, not broadband)
number 83 TX and 65 RX over the full slots. Two TX slots contain 62 of
the 83: W321 (20 m, 23 frames; candidate E001515, duration 0.4907 s,
25 December 12:31:15.064 UTC) and W267 (15 m, 39 frames; E001493,
1.216 s, 11:57:21.571 UTC). Both candidates have a peak offset of
-367.19 Hz, in the common campaign band. Their physical origins are
unknown. Across pairs, 6 have more support frames in TX, 12 have more in
RX and 36 tie. The higher aggregate number of TX support frames is thus
concentrated in few slots, not a consistent increase. The sparse candidate
start counts are not adequate for a precise rate or causal estimate.

### Spectral-bin comparison

To look for repeated frequency-selective excess, compute archived
per-bin power minus global noise on valid frames, then each slot's
per-bin median and 95th percentile. Subtract the RX profile from its
paired TX profile, take the median across pairs per bin and inspect all
427 bins. Maximum positive median differences (dB) over bins:

| HF band | Median-power profile | P95-power profile |
| --- | ---: | ---: |
| 40 m | 0.271 | 0.405 |
| 20 m | 0.287 | 0.392 |
| 15 m | 0.300 | 0.332 |
| All pairs | 0.189 | 0.190 |

This summary does not show a large, repeatedly occurring spectral excess
tied to TX in the observed passband; it is not an upper bound on
individual interference products or on receiver compression. The archive
preserves the monitored passband rather than the SDR's entire RF input.

### Interpretation and disposition

The expanded sample includes the previously missing 15 m spectral
comparison. It does not show a systematic increase of the archived noise
floor, broadband veto activity or persistent large bin-wise excess during
these nominal logged FT8 slots. This weakens, but does not disprove, the
hypothesis that the observed FT8 activity is responsible for a substantial
fraction of campaign candidates. The operator's HF transmissions may still
cause sporadic interference, front-end compression or reduced sensitivity
without a broadband noise rise. Software slot flags do not measure actual
PTT or forward power; the sample is balanced by band, restricted to qualified
coverage and one campaign, not a representative sample of all operation.
Later transmissions and higher-power SSB are not assessed. In particular,
this comparison cannot establish safe transmit levels or antenna isolation.
The long rectangular candidate family remains of unknown physical origin.

For campaign closure, retain all original candidates and the existing
classification and admission rules. No detector, configuration, deployment
or classifier changes and no automatic exclusion of TX-coincident events.
Future prospective RF work requires actual UTC PTT/RF state, verified clocks
and independently established RF protection/isolation, before any deliberate
transmit/receive test. Do not treat this retrospective result as an RF safety
qualification.

### Reproduction of run 03

The accompanying results ZIP contains the independent analysis script,
paired slot metrics, candidate starts, bin-wise differences, summary and
output hash manifest. It requires Python >=3.11 and NumPy. Two fresh
executions on Linux using NumPy 2.3.5 produced byte-identical numerical
outputs and manifest.

```powershell
python -B analyze_ursids_wsjt_txrx_sample.py `
  --input C:\repos\ursids-wsjtx-independent-spectra.zip `
  --snapshot C:\repos\ursids-20261229T110826Z.zip `
  --output expanded-replay
```

Analysis script SHA-256:
`02285d88ee419b195616488ff49cab44695a3eca6ab1eb153edd48f81a7bb3eb`.
