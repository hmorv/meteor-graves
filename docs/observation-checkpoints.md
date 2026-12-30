# Observation checkpoints (experimental, phase 1)

## Purpose and limits

The implementation is in `meteor_graves/synchronization/observation_checkpoint.py`.
Existing root commands and imports remain supported in a complete checkout;
the formats, validation and scientific limitations below are unchanged.

Create a separate, verified copy of one **open** experimental detector
`1.2.0-dev` session (asynchronous writer schema 1) on a development
computer. This is a logical acknowledgement prefix, not an atomic
filesystem snapshot, a cleanly closed session, a receiver health check or
proof of scientific validity. It assumes the detector's published NPZs and
session metadata are immutable and CSV/health streams are append-only.
Unexpected ordinary file mutations and mismatched inventory fail closed.

The implementation does not control the receiver, edit original records,
merge sessions, copy reviews, schedule reports, transfer remote data,
reuse previous copies or prune checkpoints (see the separate phase-2
[incremental desktop store](incremental-observation-sync.md)). **Do not run on the active
campaign Pi**: the first phase reads every acknowledged NPZ, calculates and
checks SHA-256, decompresses ZIP members for CRC checking, writes a new
independent copy, and consumes CPU, I/O and disk. The separate phase-2 store implements local incremental reuse; remote
transfer and independent resource qualification remain pending.
Do not use a checkpoint as a `--closed-copy` classifier input or as a
completed campaign session. Existing closed-copy classifier entry points
may rely on the operator's declaration; this feature does not modify
the frozen classifier chain. The campaign report requires a real terminal
stop record and cannot admit this prefix.

## Capture protocol

1. Read the immutable session metadata and capture the current length of
   health.jsonl. Read only that many bytes and keep its last newline-ended
   prefix. A partial trailing line is ignored; a malformed complete line,
   duplicate or out-of-order acknowledgement, recorded fatal error,
   missing start or terminal stop is rejected. At least one acknowledged
   spectral block is required.
2. Keep the CSV header and precisely the first rows identified by
   event_archive acknowledgements (including the original line endings).
   Validate sequential identities, column shape and relative archive paths.
   Continuous archive acknowledgements must be sequential and their
   candidate counters must match the preceding event acknowledgements
   under the documented FIFO protocol. Unacknowledged files and CSV
   rows, even if complete, are deliberately ignored.
3. Build a selected inventory of event and spectral NPZs; reject missing
   or linked inputs. Stage independent ordinary files (no hard links).
   Copy bytes, verify destination size/SHA-256 and expected NPZ member
   inventory/CRC. This is transfer integrity, not a full scientific replay
   of array dimensions, exposure, timing or physical classifications.
4. Recheck source metadata, directory identities, log prefixes and selected
   archive stat identities before publication. Log growth and new
   acknowledgements after the cut are allowed; earlier changes fail.
   The operation does not guarantee a hostile concurrent writer cannot
   evade stat checks, nor authenticate source data. File and manifest
   digests are not signatures.
5. Write a versioned checkpoint.json marker in the copied session.
   Publish the unique bundle by same-filesystem directory rename only
   after checks succeed. An ordinary handled failure removes staging;
   interruption or power loss can leave an unpublished hidden stage.
   No directory fsync or crash-durable transaction guarantee is provided.
   Prior published bundles are never edited or removed.

A record's UTC is detector wall-clock acquisition/acknowledgement metadata,
not the actual filesystem capture time. The marker records capture start,
health read time, last complete health record UTC, last acknowledged
spectral frame centre UTC, prefix byte counts, selected file sizes and
SHA-256 hashes, candidate/archive counts and the open state. No synthetic
stop or altered session metadata is written. Later candidates can refer
to recorded time before the cutoff, and candidates can be acknowledged
before their continuous spectra are published.

## Bundle layout

```text
checkpoint-<random-id>/
  data/
    <original-session-id>/
      checkpoint.json
      session.json
      health.jsonl
      events.csv
      events/*.npz
      spectra/*.npz
```

The marker is derived provenance, not an original acquisition record.
Keep it alongside the copies. Each bundle contains one session; never
combine different prefixes of the same session in a single report input.

## Desktop workflow

Use the repository's pinned development environment. The automated test
suite includes a real, hardware-free asynchronous Recorder with an open
stream as well as controlled append, failure and corruption cases. Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_observation_checkpoint -v
.\.venv\Scripts\python.exe -m unittest discover -v
```

For a controlled **local** open-session source whose acknowledged files are
available, not the live campaign Pi, the commands are:

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python observation_checkpoint.py create `
    --session "C:\checkpoint-lab\raw\20261226T170000Z_abcdef" `
    --output-root "C:\checkpoint-lab\checkpoints"
# Use the actual bundle name printed by create.
$bundle = "C:\checkpoint-lab\checkpoints\checkpoint-REPLACE_WITH_ID"
& $python observation_checkpoint.py verify --bundle $bundle
& $python daily_report.py --date 2026-12-26 `
    --data-dir "$bundle\data" --output-dir "C:\checkpoint-lab\reports"
```

Those paths are examples; no field acquisition or transfer is authorized.
The parent of output-root must exist. Output must be outside the source
data tree. The default payload budget is 1024 MiB and the destination
free-space floor is 2048 MiB; `--max-mib` and `--reserve-mib` are explicit
desktop overrides. Metadata logs are limited to 64 MiB each, session
metadata to 1 MiB. Space checks are best effort, not reservations. Simulation
requires explicit `--allow-simulation` and remains excluded from daily
field totals. A normal completed simulation has a stop record and is not
eligible for this open-prefix command; use the unit test fixture instead.

The standalone verifier checks the marker, selected acknowledgement and
CSV inventories, counts and file sizes/hashes. It detects ordinary damage,
not fraudulent recomputation of the manifest. Verify immediately before
use and keep copies immutable. The daily reporter marks the copied session
as incomplete and conservatively withholds normalized rates for its
possibly affected intervals, including earlier UTC days. Available raw
counts and measured coverage remain descriptive. This policy may be
refined after an explicit scientific completeness/watermark design.
Manual reviews are excluded, so display classifications are pending.
No automatic report updater integration or field resource qualification
is provided in phase 1.
