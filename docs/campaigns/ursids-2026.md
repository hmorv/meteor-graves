# Ursids 2026 — EA6AJT

Status: ongoing as documented on 2026-12-21. This is a campaign plan and
log scaffold, not a completed scientific report.

## Reference station

- Location: Palma de Mallorca, Spain, JM19HN (EA6AJT).
- Passive reception: nominal GRAVES frequency 143.050 MHz.
- Receiver: Airspy HF+ Discovery; antenna: Diamond X-30; feed line:
  approximately 10 m RG-213; computer: Raspberry Pi 4.
- The documented campaign starts with detector 1.0.0. Record the actual
  version and effective settings for each session; do not assume continuity
  across restarts or upgrades.

## Planned observation windows

| UTC dates | Purpose |
|---|---|
| 21 December | Installation, initial calibration and pre-maximum period |
| 22 December | Predicted maximum observation period |
| 23–26 December | Post-maximum evolution |
| 27–29 December | Subsequent reference period |

These are calendar planning windows, not confirmed maximum times or
meteor-free reference periods. Record exact UTC comparison intervals before
inspecting final rates. Use equivalent UTC hours and the same inclusion
criteria across periods.

## Initial documented observation

The 1.0.0 five-minute run on 21 December reported 299.861 s recorded time,
291.861 s valid exposure and one candidate. Its peak spectral SNR was
15.39 dB, apparent Doppler −343.75 Hz and detected duration 42.7 ms.
Its origin is not independently confirmed. This does not demonstrate
sustained acquisition stability.

## Session register (fill from original records)

| Session ID | UTC start/end | Version / commit | Effective settings ID | Valid exposure | Candidates | Completion / issues |
|---|---|---|---|---|---|---|
| Pending verification | — | — | — | — | — | — |

## Intervention log (append only)

| UTC time | Affected sessions | Change / reason | Previous and new settings | Effect / evidence |
|---|---|---|---|---|
| Not yet populated | — | — | — | — |

Record calibration, antenna or receiver changes, interruptions, local
transmissions, potential overload and suspected illumination outages.
An empty log means no entries have been supplied, not proof of no issues.

## Analysis and closeout

- Back up original completed and interrupted sessions; verify checksums.
- Apply the [scientific methodology](../scientific-methodology.md), including
  the 45-minute hourly valid-exposure criterion and review of non-detections.
- Report recorded and valid time, veto exposure, excluded intervals, raw
  and reviewed candidates and uncertainties; do not convert counts to ZHR.
- Preserve analysis scripts, source revisions, settings, classification
  decisions and publication figures.

Keep unpublished observational datasets and sensitive station details out
of the Git repository. The final report will be a separate derived product.
