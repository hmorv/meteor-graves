# Experimental async field deployment — 2026-12-23

Status: initial startup/first archive observed; sustained qualification pending.
Evidence: maintainer-supplied terminal output and a subsequent htop screenshot.
This record documents an authorized operational intervention, not a release.

## Motivation and provenance

Detector 1.1.1, with a 512-block acquisition queue, had eight reported
automatic restarts due to acquisition queue overflow by 19:47:59 UTC.
The earlier seven-session stall audit associated overflows with delayed
synchronous NPZ publication; the precise storage/kernel cause was not
established. The maintainer authorized a reversible asynchronous trial.

Branch: `feature/async-archive-writer`; deployed commit: `5eb4470`
(`docs(validation): record extended real-time archive stress results`).
The five reported Pi SHA-256 digests match the reviewed local code:

| File | SHA-256 |
|---|---|
| detector.py | `2c7e9a4165a7db06e88f8ab1974a4663d49d5702eb0c07ae6daba992013bc08e` |
| archive_writer.py | `e83471681eacd34e46318b422f2e7ce57ea6417059e2c894b90c8f2f4926523a` |
| async_archive.py | `5e679ed61574ff10517a9c926b804cfb0bee56580977d6a4c8be62bd0a97ef55` |
| stress_archive.py | `1127ebd76a78e9ca8ea6ad9633e00deecd739b47b6558d16cd983f04b7020394` |
| stress_archive_realtime.py | `c72f44a57ce397a93b26e27014b72e8b8e373590dbbd596296115a132ded847c` |

## Pre-deployment ARM64 evidence

Raspberry Pi 4, aarch64, Python 3.11.2, NumPy 1.24.2, SciPy 1.10.1.
The maintainer reported 293 tests discovered in 111.986 s: 285 passed,
eight skipped, zero failures. A 30-second async simulation completed with
three candidates, 1403 spectral frames, four jobs accepted/completed/indexed,
no failures, rejection, pending work or reported IQ loss.

Short paced synthetic quiet-profile comparisons:

| Injected wait | Sync result / peak IQ blocks | Async result / peak IQ blocks | Async peak writer jobs |
|---|---|---|---:|
| 1 s | Equivalent / 111 | Equivalent / 1 | 1 |
| 10 s | Expected queue overflow / 512 | Equivalent / 1 | 2 |

All paired controls and comparison gates passed in the supplied report.
The 10-second sync arm discarded 2048 callback samples; async returned
938 callbacks within the 10.000105125 s gate, with no reported IQ discard
and 523972 peak owned payload bytes. Array equivalence is the harness result,
not independent reinspection of raw NPZs. This does not qualify prolonged
real receiver operation or actual storage faults.

## UTC maintenance and deployment

- 20:52:52: prior service stop requested; completed at 20:52:54.
- 20:57:22: synchronous 1.1.1 resumed, session
  `20261223T205722Z_a107bb`.
- 20:58:47: second planned stop; completed at 20:58:49.
- 20:58:49: asynchronous service started, PID 978326; new session
  `20261223T205849Z_e618b0`, created at 20:58:49.997 UTC.
- 20:58:50.006: new session health start.
- 20:59:20.696: first archive health record.

Exact lost exposure must be reconstructed from original session timestamps
and valid frames; service timestamps alone are not exposure measurements.

The additional systemd drop-in overrides only the working directory and
ExecStart. The existing 1.1.1 drop-in remains installed. The original
production configuration and data directory are retained; async mode is
explicit with 8 jobs and 32 MiB of owned payload (not a total RSS limit).
No intentional science settings change was made. Session metadata records
1.2.0-dev, real Airspy HF+ acquisition, firmware R6.0.0-CD, library 1.6.8,
192000 samples/s, FFT 16384, hop 4096 samples, 11.71875 Hz bins,
512 acquisition blocks, threshold 13 dB, warmup 8 s, archive 30 s,
nominal frequency 143050000 Hz and tuned center 143040000 Hz.

## Initial field evidence

| Metric | First published archive |
|---|---:|
| File | S000001.npz |
| Frames / valid frames | 1407 / 1032 |
| Valid exposure | 22.016 s |
| Candidates / broadband frames | 0 / 0 |
| Reported gaps / controller losses / internal discard / unknown loss events | 0 / 0 / 0 / 0 |
| Acquisition peak / capacity | 1 / 512 |
| Queue depth at captured archive snapshot | 0 |
| Worker publication duration | 0.508480 s |
| Consumer processing ratio | 0.152300 |
| Recorded free disk | 87.22 GiB |

At the initial check the service was active with NRestarts=0 (new service
activation), temperature 37.4 C and throttling 0x0. A later htop snapshot
showed 585 MiB used of 3.71 GiB, no swap in use, load averages
0.62/0.57/0.54 and detector main-thread CPU 14.6%, RSS approximately 54 MiB.
Thread rows share memory; do not sum their RSS. This is a point observation,
not the peak resource consumption or a sustained benchmark.
The processing ratio excludes worker write time in asynchronous mode and
must not be treated as directly comparable to the synchronous total.
Archive queue fields describe IQ acquisition, not the writer backlog;
writer conservation and peak occupancy are recorded in the terminal stop
record. The actual field NPZ has not been independently checked here.

## Qualification and rollback

Leave acquisition settings unchanged. Check naturally occurring health,
archive progression, service restarts, disk, temperature and errors at
12, 24 and 72 hours after deployment (engineering checkpoints, not results).
Investigate capacity rejection, writer/metadata failure, gaps, unindexed
NPZs, and incomplete sessions. Do not stop a healthy receiver just to obtain
a terminal record. Do not run stress tests or heavy report generation against
the live installation. Retain the established 1.1.1 fallback.

If rollback is authorized, remove only the additional experimental
`20-async-writer-experimental.conf` drop-in, reload systemd, restart the
service and verify the restored ExecStart/working directory and fresh session
metadata. Preserve all prior observations and record the UTC intervention.
Do not remove the earlier 1.1.1 drop-in.

Treat version 1.1.1 and 1.2.0-dev as separate provenance strata.
At deployment the campaign report rejected 1.2.0-dev. Subsequent offline
compatibility is documented separately in [campaign reporting](campaign-report.md);
real closed-copy validation remains pending. No stable release,
scientific sensitivity claim or demonstrated resolution of overflow follows
from the initial field evidence.

## Subsequent evidence (25 December)

The [interim checkpoint](ursids-campaign-checkpoint-20261225.md) records
the supplied archive heartbeat at 03:11:18.709 UTC, roughly 30 h 12 min
after session creation, with peak IQ queue 2/512 and zero reported loss
counters in that record. This is later observational evidence, not a clean
stop, writer-backlog measurement or completed 72 h qualification. Keep
the original deployment record and rollback conditions unchanged.
