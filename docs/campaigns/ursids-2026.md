# Ursids 2026 — EA6AJT

Status: ongoing as documented on 2026-12-25. This is a campaign plan and
log scaffold, not a completed scientific report.

## Reference station

- Location: Palma de Mallorca, Spain, JM19HN (EA6AJT).
- Passive reception: nominal GRAVES frequency 143.050 MHz.
- Receiver: Airspy HF+ Discovery; antenna: Diamond X-30; feed line:
  approximately 10 m RG-213; computer: Raspberry Pi 4.
- The campaign started with detector 1.0.0. Detector 1.1.0 was subsequently
  used for early queue measurements, and detector 1.1.1 was deployed at
  19:47:50 UTC on 21 December 2026 (see intervention log). An authorized
  experimental 1.2.0-dev deployment followed at 20:58:49 UTC on 23 December. Record actual
  versions and effective settings for every session; do not assume continuity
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
| 2026-12-21, approximately 19:29 | Verify from original session records | Transition to detector 1.1.0; operational queue measurements | 1.0.0 → 1.1.0, queue 64 blocks in 1.1.0 | Maintainer-reported deployment; peak occupancy 60/64 and NPZ write latency about 620–624 ms |
| 2026-12-21 19:47:50 | New session; verify ID and adjacent session boundaries from original records | Deploy bounded-queue hotfix via systemd override | 1.1.0 → 1.1.1, commit `5de0b38`, effective queue 512 blocks | Maintainer reports 26/26 ARM64 software tests passed before restart. New session metadata confirmed version, queue capacity, Airspy library 1.6.8 and firmware R6.0.0-CD. Sustained acquisition validation pending. |
| 2026-12-23 20:52:52–20:57:22 | Previous 1.1.1 session; original ID to verify | Planned maintenance for isolated ARM64 tests; service stop completed at 20:52:54 | 1.1.1 retained | Service resumed at 20:57:22; exposure boundaries require original records |
| 2026-12-23 20:58:47–20:58:49 | `20261223T205722Z_a107bb` → `20261223T205849Z_e618b0` | Authorized change after eight reported overflow restarts | 1.1.1 → experimental 1.2.0-dev at `5eb4470`; async limits 8 jobs / 32 MiB; IQ queue unchanged | First archive published 20:59:20.696 UTC, zero reported losses; see [deployment record](../async-deployment-20261223.md) |
| 2026-12-28 12:22:14–12:22:29 | `20261228T115408Z_d1f0df` → `20261228T122229Z_41a7d4` | Controlled restart after NTP synchronized following a power-loss reboot | 1.2.0-dev retained; no intended change in science settings | First new archive reported offset −0.211 ms, 1032 valid frames, zero reported losses; see [incident record](../power-loss-20261228.md) |

Keep the maintenance interruptions and both version strata explicit in
subsequent analysis. Do not substitute systemd downtime for measured
valid exposure.

Record calibration, antenna or receiver changes, interruptions, local
transmissions, potential overload and suspected illumination outages.
The entries above are maintainer-reported deployment evidence, not a complete
intervention register or proof of uninterrupted exposure. Automated reporting
services have not been enabled; retain the original session records to
reconstruct interruptions and version boundaries.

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

## 25 December interim checkpoint

See [checkpoint and evidence limitations](../ursids-campaign-checkpoint-20261225.md).
The current 1.2.0-dev session remains open; reported field stability and
candidate/exposure totals are preliminary. Preserve all earlier sessions
and version boundaries. The proposed extension through 10 January 2027
requires maintainer approval; the existing Ursids observing plan remains
unchanged. No calibration change, new classifier or shutdown is authorized.
