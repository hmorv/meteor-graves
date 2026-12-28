# Power interruption and clock discontinuity — 2026-12-28

Status: maintainer-supplied operational evidence; full archive and UTC
reconstruction pending. This is not a hardware qualification report.

## Observations

The observing Raspberry Pi unexpectedly rebooted after a household
power interruption. The detector resumed automatically using its existing
experimental 1.2.0-dev configuration. The pre-interruption session
`20261223T205849Z_e618b0` contained 13,304 final spectral NPZ files and
3,926 final event NPZ files, matching the reported CSV row count (excluding
header) and last archive health record. The final acknowledged spectral
archive `S013304.npz` reported first and last UTC 11:53:52.963 and
11:54:22.957, 1,407 valid frames, and zero reported gaps/sample losses
for that record. One unfinished publication name remained:
`spectra/.S013305.npz.kqsfzt0i.tmp`. Retain the original directory and
temporary file; the presence and matching counts of final files do not
establish complete archive integrity or justify silently indexing the
temporary file as a confirmed archive.

The journal reports that systemd-timesyncd restored a stored clock value
of 11:53:56 UTC before network synchronization. The detector started a
new session `20261228T115408Z_d1f0df` before NTP synchronized.
The initial NTP synchronization was reported at 11:56:57.710 UTC.
The new session's later archive records reported a stable callback offset
near +84.257 s, compared with about +0.00765 s in the preceding session.
The recorded sample times are therefore suspect as absolute UTC. A
sample-clock offset includes latency and drift; do not treat it as an
exact UTC calibration. Preserve both the original times and health records.
Any offline UTC reconstruction or exposure calculation must be independent,
traceable and validated before use in scientific rates.

## Controlled restart

At 12:22:13 UTC the maintainer confirmed `NTPSynchronized=yes`. The
maintainer then requested a controlled service restart:

| UTC (journal) | Evidence |
|---|---|
| 12:22:14 | Service stop requested |
| 12:22:28 | Last archive S000054 of affected session, 75,038 cumulative frames, 24 candidates, zero reported gaps |
| 12:22:29 | Clean service deactivation; detector started again, PID 2200 |
| 12:22:29.586 | New session `20261228T122229Z_41a7d4`, 1.2.0-dev |
| 12:23:00.330 | First new archive S000001 persisted, 1,407 frames, 1,032 valid frames (22.016 s), zero reported loss/gaps, callback offset −0.000211239 s |

No intended detector or scientific parameter change accompanied the
restart. The observation shows that a correctly synchronized restart
restored a small callback offset; it is not an independent UTC
accuracy reference. Determine valid exposure and interruption boundaries
from the actual frames, including invalid warm-up frames, not only
journal timestamps. A count of candidates is not a meteor count.

## Follow-up

Implement a reversible bounded pre-start synchronization gate to prevent
this particular failure mode (see [clock sync guard](clock-sync-guard.md)).
No guard deployment is claimed in this incident record. Separately audit
the interrupted publication and all archive checksums on a stable copy,
and design a reproducible offline UTC correction with documented
uncertainty. Do not modify the source observations.
