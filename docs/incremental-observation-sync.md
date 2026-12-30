# Incremental observation synchronization (experimental, phase 2)

## Scope and scientific status

The implementation is in `meteor_graves/synchronization/observation_sync.py`.
Existing root commands and imports remain supported in a complete checkout;
the formats, validation and scientific limitations below are unchanged.

This desktop-only prototype extends the
[open acknowledgement-prefix checkpoint](observation-checkpoints.md) protocol.
A dedicated local store follows exactly one original open detector
`1.2.0-dev` asynchronous-writer schema 1 session. The source must already be
accessible through a stable local filesystem path. This local command has no network transport. See the separate phase-3
[SSH desktop pull](remote-observation-sync.md). No service, timer, live
receiver deployment or closed-session finalization is provided. A mounted filesystem is not yet qualified;
its file identity/stat and publication semantics must be tested separately.

Each sync reads the full bounded metadata/log prefixes and stats every
acknowledged archive. On the first sync it copies and verifies all selected
NPZs. Subsequent syncs read and transfer **only newly acknowledged NPZ
payloads** from the source; unchanged old archives are recognized by their
recorded device/inode/size/mtime/ctime identities. This is an optimization
under the detector's immutable-after-publication and append-only contract,
not proof that an adversarial or unreliable filesystem cannot change content
while preserving these attributes. An ordinary change, missing file,
replacement, changed directory identity, changed earlier log prefix or
rollback is rejected; start a new independently verified store for a
different session or relocated/replaced source. No data are edited there.

SHA-256 identifies independently copied NPZ objects. New objects receive
the same byte/destination SHA-256 and NPZ member/CRC checks as phase 1.
Already stored objects with matching source and local stat identities are
not decompressed or rehashed during normal sync. Explicit `verify` rehashes
each unique object in the selected checkpoint, and `export` independently
copies/hashes/CRC-checks and verifies the exported bundle. Digests detect
ordinary corruption but are not authenticated signatures. This does not
establish physical origin of candidates or validate all array contents.

## Storage and commit protocol

```text
sync-store/
  current.json
  objects/
    <sha256>.npz
  checkpoints/
    checkpoint-<random-id>/
      session.json
      health.jsonl
      events.csv
      sync.json
```

A sync manifest (schema 1) embeds the existing phase-1 observation marker,
the source and object stat identities, the previous checkpoint ID, and
transfer counters. Each checkpoint stores an exact copy of the metadata
and bounded logs at its cut, but references NPZ objects by hash, so equal
NPZ payloads occupy only one cached file. It is not a daily report input.
The source is not accessed during verification or export. Old manifests
and objects are never rewritten as part of synchronization.

A directory lock excludes cooperating concurrent sync, verify and export
operations. A staged object is checked before moving into objects, without
intentionally replacing any existing object. Existing equal objects
(including an object left by an interrupted sync) are verified before
reuse. A new manifest is committed by rename and the current pointer
by atomic file replacement; the existing pointer stays unchanged until
that last step. On an ordinary copy failure the previous checkpoint
remains usable and the next sync can retry. A reported pointer-publication
failure removes the newly unreferenced manifest if the pointer is
unambiguously unchanged. Previously published checkpoints remain readable
by explicit ID. Unreferenced objects may remain following a failed run;
they are not silently deleted. There is no garbage collector or cumulative
retention policy yet.

A process kill or power loss can leave a hidden staging directory, an orphan
manifest/object or a stale .sync-lock. Directory renames are not a
power-loss-durable database transaction; no directory fsync is added.
Do not remove the lock unless independently certain that no operation is
running. If the current pointer is missing in a populated store, sync
refuses to choose a checkpoint automatically; independently verify a
known checkpoint by ID and preserve the store for recovery, or start a
new separate store. Never repair original acquisition logs. Concurrent
external modifications of a store are unsupported. Keep it private,
immutable apart from the tool's additions and pointer update.

## Desktop workflow

Use the repository's pinned development environment. The automated tests
exercise an actual open synthetic Recorder as well as deterministic
append, mutation, interruption and export cases without hardware.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_observation_sync -v
.\.venv\Scripts\python.exe -m unittest discover -v
```

The paths below are illustrative and require an eligible **local open**
source, not the live campaign Pi. Normal completed simulations have a
terminal record and are deliberately inadmissible. Explicit synthetic
open fixtures require `--allow-simulation`.

```powershell
$python = ".\.venv\Scripts\python.exe"
$session = "C:\checkpoint-lab\raw\20261226T170000Z_abcdef"
$store = "C:\checkpoint-lab\incremental-store"

# First invocation and subsequent invocations use exactly the same paths.
& $python observation_sync.py sync --session $session --store $store

# Rehash the selected checkpoint without accessing the original session.
& $python observation_sync.py verify --store $store

# Make a conventional independent phase-1 bundle for existing reports.
& $python observation_sync.py export --store $store `
    --output-root "C:\checkpoint-lab\exports"

# Optional: verify or export a previous checkpoint by its exact ID.
& $python observation_sync.py verify --store $store `
    --checkpoint "checkpoint-REPLACE_WITH_ID"
```

Use the export's printed bundle path with the existing
`observation_checkpoint.py verify --bundle` and
`daily_report.py --data-dir <bundle>/data`. Export deliberately creates a
full independent copy (no hard links to the object store) and costs I/O,
time and storage proportional to the complete checkpoint. Direct report
generation from objects, multi-session assembly, real remote transport
validation, scheduler integration and retention are separate future tasks. Do not
export every fifteen minutes on the Pi. Reports still explicitly withhold
affected normalized rates because the prefix is non-terminal.
Manual reviews are not included. Do not pass an export to closed-copy
classification or final campaign analysis.

The sync output distinguishes:
- `new_archives`: newly acknowledged source archive names processed;
- `reused_archives`: prior names reused without NPZ payload reads;
- `source_archive_bytes`: total byte length of new source NPZs read for
  copying (not total filesystem/network I/O);
- `new_object_bytes`: bytes of unique new cached NPZ objects;
- `metadata_payload_bytes`: size of full per-checkpoint metadata/log copies.

No-op syncs can create new manifests, but do not read NPZ payloads or add
objects. Full log copies and manifest/stat work still grow with session
length and must be included in resource qualification. The default
`--max-mib` (1024) limits the new NPZ payload plus metadata for sync, or the
whole payload for export. The default `--reserve-mib` (2048) checks the
destination free-space floor; these are best-effort checks, not total
store quotas or reservations. The same 1 MiB session metadata/64 MiB log
limits apply, plus a 64 MiB sync manifest limit. The store and export
roots must be outside one another and the source observation tree, with
existing parents. Initial sync of a large session requires an explicitly
reviewed larger payload budget and enough desktop storage.

**No deployment is authorized by this document.** The active detector,
frozen classifier code, data formats and Pi acquisition settings are
unchanged.
