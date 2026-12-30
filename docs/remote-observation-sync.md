# Remote observation synchronization (experimental, phase 3)

## Design

A desktop computer pulls acknowledged observations into the existing
[incremental store](incremental-observation-sync.md) using OpenSSH and a
read-only Python helper. The helper is started per invocation through the
existing SSH daemon, not installed as a service. We use a versioned binary
stdio protocol instead of SFTP: the existing prefix contract requires
precise source stat identities, a fixed inventory and a final source
recheck, which ordinary file transfer alone does not establish.

The helper needs the same development versions of
`remote_observation_sync.py`, `observation_sync.py`,
`observation_checkpoint.py` and `observation.py`, together with the
`meteor_graves/` package containing the observation implementation, in an
isolated directory on the source host. Use a complete checkout of the matching
revision rather than copying only the root compatibility modules. This helper
path uses the standard library only. There is
no acquisition, receiver control, report generation, temporary NPZ creation
or data mutation on the source host. Python is invoked with `-B` to avoid
bytecode writes. On Linux the SSH command requests nice 15 and idle I/O
priority. These are scheduling preferences, not resource guarantees.

The desktop invokes OpenSSH in batch mode, without a PTY or compression,
with strict existing host-key verification, connection timeout, keepalives
and an overall helper-process timeout. Credentials are managed by OpenSSH
(SSH configuration/agent or keys already configured); the tool never
accepts a password, disables host-key checks or creates credentials.
Unknown or changed host keys must be verified out of band before a regular
SSH connection is trusted. The remote helper uses a fixed shell-quoted
absolute path; the requested source path is sent as framed data, not a
shell command. Source paths and station/account access remain the operator's
responsibility. Use a least-privilege read-only account where practical.

## Protocol and integrity

1. Request an explicit original session and protocol version, transfer
   budget and pacing rate. The helper captures complete log prefixes and
   the stat inventory through the phase-2 capture implementation.
2. Send bounded length-prefixed JSON inventory and exact metadata/CSV/health
   bytes. The desktop validates version, session, acknowledgement
   inventories and cut metadata. Source paths are remote POSIX paths;
   the store also binds the SSH host alias/user. Switching hosts, paths or
   underlying source identities requires a new store.
3. Reuse earlier matching inventory entries without source NPZ reads.
   Request new archive names only; the helper refuses unknown or repeated
   requests and checks the archive's original stat identity before and
   after streaming. Both sides compute SHA-256; the desktop checks its
   written file, expected NPZ member names and ZIP CRC before installing
   the content-addressed object. A failed transfer never advances the
   current checkpoint.
4. The helper rechecks directory identities, source metadata, log prefixes
   and all selected NPZ stat identities. It must acknowledge this check and
   exit successfully before the desktop publishes the new manifest/pointer.
   Old checkpoints remain available through the existing verify/export
   commands. A failed operation may leave a valid but unreferenced object;
   a subsequent pull retries the uncommitted archive, not a byte-range
   resume of a partial NPZ.

The remote process sends response payloads in paced chunks of at most
64 KiB, default 1024 KiB/s. This is application-level average pacing, not a
guaranteed link/SD-card cap: source metadata/log reads, scans and stat calls
are not paced; SSH framing, OS buffering, TCP and scheduling add overhead.
The work budget counts selected new source NPZ bytes and full metadata
prefixes, not protocol overhead. The first pull includes all acknowledged
NPZs; it cannot yet select an initial bounded subset. Default payload budget
1024 MiB and timeout 3600 s may deliberately reject lengthy sessions.
The deadline terminates the client SSH process; it cannot guarantee instant
termination of a source process blocked in kernel I/O. There is no remote
scheduler, retry loop, SFTP fallback or automatic service configuration.

All the phase-1/2 limitations apply: append-only logs, immutable acknowledged
NPZs, no strong authenticity against malicious source/manifest edits,
no closed sessions or completed campaign admission, no automatic retention
and no normalization of affected partial rates. Remote objects still need
explicit verification/export for reporting, on the desktop only.

## Development validation

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_remote_observation_sync -v
.\.venv\Scripts\python.exe -m unittest discover -v
```

Tests exercise the actual framed server and client via a local subprocess
with a test-only source-path mapping, working on Linux and Windows fixture
paths. They cover incremental requests and export, interrupted streams,
wrong digest, final recheck failure, unclean helper exit, host identity,
frame bounds, illegal archive requests, rate pacing and process timeout.
They do not require SSH credentials or hardware and do not establish
a successful real SSH transfer, measured network pacing or Pi performance.

## Future authorized lab trial (not a deployment instruction)

After explicit authorization, place the reviewed helper files in a separate
source-host development directory and verify the host key/SSH access
normally. Do not update or restart the detector. Choose an eligible
small open synthetic or controlled local source; a completed simulation
contains a terminal stop and is not eligible. The illustrated example uses
a synthetic open session and an already configured SSH alias:

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python remote_observation_sync.py pull `
    --host pi@lab-pi `
    --helper /home/pi/checkpoint-lab/remote_observation_sync.py `
    --session /home/pi/checkpoint-lab/data/20261226T170000Z_abcdef_SIM `
    --allow-simulation `
    --store "C:\checkpoint-lab\remote-store" `
    --rate-kib 512 --max-mib 64 --timeout-s 120

& $python observation_sync.py verify --store "C:\checkpoint-lab\remote-store"
```

This does not authorize running the helper during the campaign; resource
qualification and retention policy must precede routine pulls, full
exports or automatic web generation. Keep the receiver observing, and
measure queue peaks, callback/loss counters, CPU, memory, SD-card I/O and
acquisition and writer latency before, during and after a separately
authorized controlled test. Stop the pull rather than change the receiver
or scientific parameters if degradation appears.
