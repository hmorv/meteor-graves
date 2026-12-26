# Remote observation synchronization: initial field validation

Date: 2026-12-26 (UTC). Station: EA6AJT, JM19HN.

Status: **initial functional validation passed; sustained-load and operational
qualification pending**. The acquisition service was not restarted or
reconfigured. No production observation was transferred or modified in these
tests.

## Environment and scope

- Desktop: Windows PowerShell 5.1, Python 3.11 virtual environment; the phase-3
  implementation was merged into `develop` after the maintainer reported green
  GitHub Actions. Linux development run: 369 tests, 9 skipped, no failures.
  The exact field client Git hash was not recorded in the supplied console log.
- Source: Raspberry Pi, Linux aarch64, Python 3.11.2; the four reviewed Python
  helper modules were copied into an isolated laboratory directory, not into
  either deployed repository.
- Transport: OpenSSH, non-interactive public-key authentication with strict
  host-key checking, using the existing SSH daemon. No new daemon or scheduler.
- Laboratory: `ssh-lab-run01`, source session
  `20261226T170000Z_abcdef_SIM`, explicitly marked as simulation. The initial
  fixture contained one synthetic candidate and one spectral archive; both NPZ
  payloads were identical. Subsequent synthetic archives were appended without
  replacing the original NPZs or previously acknowledged log prefixes.
- All source, store and export paths were isolated from the real acquisition
  directory. These fixtures are for transport validation, not scientific
  analysis, detection sensitivity or meteor classification.

## Functional transfer results

The table records application-level byte counters printed by the remote pull.
Metadata payload bytes exclude protocol framing and SSH/network overhead.
Successful pulls used a 512 KiB/s requested application payload rate, 64 MiB
payload budget and 120 s process timeout.

| Pull | New NPZ | Reused NPZ | Source NPZ bytes | New object bytes | Metadata bytes | Published checkpoint |
|---|---:|---:|---:|---:|---:|---|
| Initial | 2 | 0 | 3610 | 1805 | 753 | `checkpoint-be554952019f4390a71bb3e37ce65953` |
| Unchanged | 0 | 2 | 0 | 0 | 753 | `checkpoint-5826d47e14b249f5b1bad09df0461ae5` |
| Two new archives | 2 | 2 | 3612 | 3612 | 1128 | `checkpoint-43c076d51f214fd8ae60cd2a52dfb1b6` |
| Recovery after first timeout | 0 | 4 | 0 | 0 | 1128 | `checkpoint-a4a5ef7bc257485ea3fc1005113405da` |
| Recovery after large-archive timeout | 1 | 4 | 901552 | 901552 | 1362 | `checkpoint-f421cf610eb748a9bf058691fd27c129` |

Explicit verification succeeded for the initial and later checkpoints. The
first retained one spectrum and one synthetic candidate even after the later
prefixes contained two, then three spectra and two candidates. The initial
1805-byte object savings were caused by deliberately identical fixture payloads
and are not an estimate of production deduplication.

### Timeout recovery

1. An unchanged-source pull requested 1 KiB/s pacing and a 1 s timeout.
   The command failed with exit code 1 and
   `Remote stream ended before expected bytes`. The current checkpoint ID was
   unchanged, explicit store verification succeeded (2 spectra, 2 candidates),
   and the lock was absent. The subsequent ordinary pull reused all four NPZs.
2. A new synthetic spectral NPZ of 901552 bytes (1407 frames × 427 bins) was
   appended and acknowledged. At 32 KiB/s and a 12 s timeout, the command again
   failed with exit code 1 and the same error. The prior checkpoint remained
   selected and verified; the lock was absent. The requested pacing and payload
   size imply that a complete transfer could not finish within 12 s, but the
   precise stage at termination was not instrumented. A normal retry transferred
   the complete new NPZ, reused the four previously acknowledged NPZs and
   published a verified checkpoint with 3 spectra and 2 candidates.

No partial checkpoint was published in either case. The tests establish retry
and pointer preservation for these controlled timeout cases, not recovery
from every possible power loss, disk failure or network fault. No byte-range
resume is claimed.

### Independent export

Both an older and a later checkpoint were exported using the existing
`observation_sync.py export` command and independently verified using
`observation_checkpoint.py verify`.

| Export | Spectra | Candidates | Verified payload bytes | Simulation | Closed |
|---|---:|---:|---:|---|---|
| `checkpoint-7f0a00e0ab544e99bf2d9854fc3af418` | 1 | 1 | 4363 | true | false |
| `checkpoint-cab778a85e944cdebf2e00ebaf417d55` | 2 | 2 | 8350 | true | false |

The shared E000001 and S000001 object had SHA-256
`0773fac30399386ea20fc4cea419c2ac6357a5c1c24d9d3af78fbee6ac50d017`
in both exported manifests. Historical source prefixes and file hashes were
retained. Exports remained explicitly open acknowledged prefixes, not closed
campaign inputs. No manual reviews were included.

## Initial timing observation

The successful retry of the 901552-byte NPZ took 2.5084744 s of desktop
wall-clock time, corresponding to approximately 351 KiB/s of new NPZ payload.
At the configured 512 KiB/s rate the NPZ payload alone would require about
1.72 s. The measured elapsed time also includes SSH setup, metadata,
verification and publication. This is one small-transfer observation, not a
sustained throughput benchmark or a measurement of SD-card read latency.

The large fixture matches the approximate dimensions of a production spectral
chunk but uses artificial power values and the fixture's one-second hop. It
does not represent a calibrated thirty-second GRAVES observation.

## Detector health checkpoint (independent production observations)

Service start: 2026-12-23 20:58:49 UTC. At 2026-12-26 18:13:55 UTC
the service was active with result success and zero systemd restarts, an elapsed
69 h 15 min 06 s. Production session: `20261223T205849Z_e618b0`.
The last recorded archive was `S008305.npz` at 18:13:33.621 UTC.

| Indicator | Recorded value |
|---|---:|
| Cumulative raw candidates | 2397 |
| Reported gaps / lost samples | 0 / 0 |
| Controller-reported lost samples | 0 |
| Internal discarded samples / unknown loss events | 0 / 0 |
| IQ queue depth / capacity / cumulative peak | 0 / 512 / 2 |
| Peak pending IQ samples | 4096 |
| Processing real-time ratio | 0.1604611498 |
| Last two archive write durations | 0.578192 s / 0.572018 s |
| Last archive valid frames / frames | 1407 / 1407 |
| Last archive valid seconds | 30.016 |
| Recorded callback offset | -0.002742529 s |
| Free storage reported in health | 80.63 GiB |
| Total data directory size (du, rounded) | 11 GiB |
| CPU temperature / throttling | 39.4 C / 0x0 |

The unchanged process start time, cumulative counters and sampled health
show no reported acquisition degradation in the supplied observations after
the small laboratory tests. These are independent observational snapshots,
not a high-resolution controlled before/during/after load experiment.
Zero reported loss does not prove that unobservable losses cannot occur.
Raw candidates are not confirmed meteors. The real source session remains
open, and terminal asynchronous writer accounting is not yet available.

## Release and operational gates

- Observe the 72 h stability checkpoint no earlier than 2026-12-26 20:58:49 UTC
  without forcing a detector stop. Final field qualification remains distinct
  from this milestone and requires eventual clean terminal accounting and
  reconciliation.
- After the milestone, conduct an isolated sustained transfer of approximately
  50–60 MiB, then review results before considering a larger test. Record
  upload/setup separately from pull; measure wall time and payload, CPU,
  queue peaks, acquisition losses, archival latency and disk headroom before,
  during and after. Stop the transfer on deterioration rather than adjust
  scientific acquisition parameters.
- Do not use the long real campaign session as the first load test. Its first
  pull includes the entire acknowledged prefix; the default payload budget may
  reject it. Qualify an appropriate transport and storage budget first.
- Add an explicitly instrumented mid-NPZ fault test if precise fault-stage
  attribution is required. Validate source immutability and recovery under
  additional failure modes before routine use.
- Define scheduling, source/session discovery, retention, storage budgets and
  report assembly before unattended production pulls. Keep detector, analysis
  and web release decisions separate.

No detector release promotion, production sync schedule, scientific rate
interpretation or classifier change is authorized by this report.
