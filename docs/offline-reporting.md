# Offline observation reporting

**Status: development.** Independent review reported successful offline
analysis of two real detector 1.0.0 observation copies: seven candidates and
2,715.157 seconds of valid exposure; SHA-256 verification found all 108
original files unchanged. The maintainer reports that the previous interactive
reporting implementation was tested on Raspberry Pi on 21 December 2026 using
two historical detector 1.0.0 sessions. The new mobile presentation and the
impact of concurrent automated reporting on the campaign Pi remain unvalidated.
The maintainer recorded production deployment of detector 1.1.1 (commit
`5de0b38`, effective queue 512 blocks) at 19:47:50 UTC on 21 December 2026
after 26/26 ARM64 software tests passed. This does not establish sustained
detector validation, and no live acquisition process status was checked by
the reporting tools. The dashboard and its timer have not been deployed.
See the [campaign intervention log](campaigns/ursids-2026.md).
Neither reporting tool controls the acquisition process or writes to observation directories. Run them on a
verified copy of closed sessions for reproducible results. Reading active
sessions can produce inconsistent snapshots, and reading archive timing arrays
can compete with the ongoing acquisition for storage and CPU.

## Current source layout

The report, review, snapshot and server implementations now reside in
`meteor_graves/reporting/`; read-only status and telemetry reside in
`meteor_graves/monitoring/`. Their source bytes and output schemas are
unchanged. The existing root-level CLI commands, imports and systemd examples
remain compatible with the complete checkout. The live monitor HTML asset
is alongside the report server implementation, with the same HTTP route.

## Status

`python status.py --data-dir data [--json] [--stale-seconds 120]` reports the
latest non-synthetic session and fields present in its health and event files.
The elapsed acquisition span is the difference between the first and last
archive frame centres; it is not exposure and may include interruptions.
Health-record age is compared with the current UTC clock; negative clock age
and missing timestamps have unknown freshness. A recent record does not prove
the process is running. Process status is always explicitly "not checked".

Loss counters are cumulative values from archive/stop records, not sums of
per-gap and cumulative records. Historical `lost_samples` is accepted as
controller-reported loss. Fields absent in older records remain unavailable.
Current disk free space and the last archive's recorded free space are distinct.
The command may inspect archive timestamps if health archive records are
unavailable; it does not read spectral power. Archives represented by health
timestamps need no timing scan; missing or unindexed archive timing is read
even for a closed historical session because a stop timestamp alone cannot
prove the sample-clock range. Event files are read only for the selected
latest session.

## Daily output

Use `python daily_report.py --date today`, `--date yesterday`, or a UTC
`--date YYYY-MM-DD`, with `--data-dir` and `--output-dir` as needed. The
default output is `reports/daily/YYYY-MM-DD/`. Outputs are derived artifacts;
the four named output files are overwritten when regenerating that date.
Never set the output directory inside the observation data tree. Synthetic
sessions are excluded. Session IDs and event IDs jointly identify candidates,
whose UTC start time determines their day and hour.
The output root also contains a regenerated `index.html` listing available
daily reports. It records report generation time and the latest available
recorded hour, not a precise last-frame time or confirmed process status.
The index is a snapshot and is not automatically refreshed.

For each archived frame, the reporter represents coverage by the interval
centred on `utc_unix` with width `hop_s`. It clips intervals to the requested
UTC day and hour boundaries, unions them and sums their durations. Valid
exposure is the union of intervals whose `valid` flag is true; broadband-vetoed
valid time is reported separately when known, and is not subtracted. Only
timestamp, validity and optional broadband NPZ members are loaded, not the
large spectral matrices. The method does not bridge frame gaps or infer
unarchived time. A missing validity array or invalid timing makes that archive
unusable. Floating-point timestamp resolution limits sub-microsecond accuracy.

Simultaneously active sessions contribute their time only once to exposure.
Their raw candidate records remain separate because matching physical events
cannot be inferred safely; affected hourly and daily rates are withheld.
Sessions with differing detector version or effective configuration are
reported together for inspection but are not treated as compatible for a
combined rate. Configuration comparison is conservative and includes all
recorded configuration fields. Unknown configuration prevents combining
multiple sessions.

Comparison includes receiver source type, firmware, native library version
when recorded, and requested/effective controls and other source details when
available. Supported-rate lists and acquisition queue capacity are not
receiver settings used in the comparison. The `compatibility_status` field is
`compatible`, `incompatible`, `unknown`, or `not_applicable`; compatible means
only that the recorded comparison metadata matches, not that effective gain
or physical performance has been verified. Missing required source fields or
unmatched metadata keys result in unknown compatibility unless another
recorded difference proves incompatibility. Unknown and incompatible
multi-session rates are withheld.

Incomplete sessions are included when their possible time interval intersects
the requested day. Start metadata and health timestamps bound their possible
start; a complete stop record bounds their possible end. When either bound is
unknown, the interval remains open in that direction. Recorded clock
discontinuities, invalid or incomplete health records and non-monotonic
health clocks prevent trusting those bounds. Affected hourly and daily rates
are withheld even if no spectra or event rows survived. Closed damaged
sessions with bounds outside the requested day do not invalidate that day.
These are conservative bounds based on available recorded clocks, not proof
that unreported clock errors did not occur.

To avoid reading unrelated NPZ files, a uniquely named archive health record
with valid frame count and consistent first/last timestamps can index an archive
outside the requested day. The bounds include the hop width and timestamp
rounding. Missing, duplicate, inconsistent or ambiguous index information
falls back to reading the archive timing and validity arrays. The index relies
on the detector's recorded metadata and does not verify input checksums.

Counts are based only on available event rows and may be incomplete.
`flagged_count` is unavailable when an event's quality is missing. Blank or
`pending` manual classifications are pending; other labels are reviewed, and
only `meteor_probable` contributes to the probable count. The latter is a
human assessment, not confirmation. The manual review file is never edited.
Missing or truncated records, duplicate IDs, missing archives and unknown
broadband states produce warnings. A candidate outside available valid frames
or an incomplete event file causes its hourly rate to be withheld.

When meaningful, `candidates_per_valid_hour` is `3600 * raw candidates /
valid seconds`, with counts and exposure aggregated before division. It is
undefined when exposure is zero. `coverage_45min` separately indicates at
least 2700 valid seconds within that UTC hour; it does not change the raw
count or imply calibrated sensitivity. Hourly health interruptions and
session counters must not be interpreted as separately measured daily losses:
health summaries are explicitly whole-session values.

## Interactive HTML presentation

The presentation in `report_html.py` embeds report data, CSS and JavaScript in
one offline HTML file. No web server or network resources are required. The
light/dark toggle, SVG charts, filters, sorting and filtered CSV export operate
in the browser. Desktop navigation uses a sidebar and mobile navigation uses
a bottom bar; the explorer presents a sortable desktop table or mobile cards.
Durations are compact for display while JSON and CSV retain their original
values. An optional table control hides hours without recorded coverage without
changing charts, totals or rates. With JavaScript disabled, the unfiltered report-wide coverage,
candidate and health tables, warnings and provenance remain available.

The overview and hourly coverage/rates are report-wide and do not change with
filters. Filtering is restricted to the event counts, event-based distributions,
session candidate counts, descriptive highlights and candidate explorer; it never
recalculates rates using filtered counts with unfiltered exposure. UTC time
filters use an inclusive start and exclusive end within the report day; leave
the end blank to include the rest of the day. Missing numeric values are excluded
when their numeric filter is active. CSV export contains the filtered candidate
list, not the original `events.csv`; spreadsheet-formula-like text is escaped.

For compatible sessions, the Doppler plot groups recorded rounded peak values
and states the recorded FFT spacing derived from sample rate and FFT size.
Mixed, unknown or missing resolutions use broad display bins, never an assumed
common FFT resolution. Duration and SNR bins are descriptive display categories.
Session health counts and interruptions are whole-session records, not daily
totals. An absent archive or incomplete event file means the displayed counts
and exposure are only the available evidence, not proof of no events.

By default the report does not create images. To include a pre-existing PNG, copy it
explicitly into the report directory under
`spectrograms/<session-id>/<event-id>.png`, preserving both identifiers.
Only ASCII letters, digits, underscores, hyphens and dots are supported in
these package path components, which must begin with a letter, digit,
underscore or hyphen, must not end in a dot, and must not use a Windows
reserved device name. The viewer reports absent or unsupported images. The
report never writes images or other files into the original observation
directory. Lightweight direct report regeneration leaves packaged images in
place without verifying them; users must verify their provenance.

With `--with-spectrograms`, the reporter instead attempts to generate each
selected candidate's PNG using the existing `review.py` plot, without running
review operations or writing to the session. It reads event spectral data,
which can consume substantial CPU and I/O; run on a verified offline copy,
not the active campaign installation. Expected input paths are exactly
`events/<event-id>.npz` within the corresponding session. Missing, invalid,
unsafe or corrupted event archives are reported, and a failed image is marked
unavailable in that generated HTML even if an older PNG remains in the package.
The default lightweight mode neither reads event spectra nor verifies any
previously packaged images. Session and event IDs must meet the path rules
above; symbolic links in input and report paths are refused.

The opt-in image cache records source archive and output SHA-256 digests,
plotting code and relevant software versions in `spectrograms/manifest.json`.
It also fingerprints the event record, session metadata and Matplotlib settings.
An image is reused only when its source fingerprint matches and the PNG
decodes successfully with a matching image digest. Missing or corrupted
archives are reported and marked unavailable; a previously cached image is
not represented as a successful regeneration. Environmental details such as
installed font files are not comprehensively fingerprinted. Regenerate on a
controlled environment when presentation reproducibility is important.

The candidate dialog follows the current filtered, sorted list. Previous and
next buttons or the left and right arrow keys navigate; Escape closes it and
returns focus to the initiating candidate. Images may be absent. The plot is
spectral-bin power relative to the contemporaneous noise estimate, not the
detector's per-bin baseline; archived spectra are quantized and are not IQ.

### Review drafts

The viewer can hold a classification and notes in browser memory. Changes do
not modify `manual_review.csv`, `events.csv`, the source observations or the
report-wide classification totals. Filters use the original report
classifications. `meteor_probable` remains a human assessment, not confirmation.
Drafts are saved in browser `sessionStorage` to survive refresh and navigation
between snapshots in the same tab and origin. Browser privacy settings,
`file:` origin behavior, cleared storage or closing the tab can remove or
prevent recovery; the page warns if storage is unavailable or invalid.
Export drafts for durable storage and backups. Drafts for candidates absent
from a later snapshot are retained for export, not added to report totals.
After export, verify the downloaded file and explicitly confirm it was saved.
The export is disabled without drafts. The status distinguishes imported drafts
from unsaved edits; confirmation applies only to the exact entries present in
the last export, not subsequent edits. Candidate-data CSVs cannot be imported
as manual review drafts.
The browser clock supplies `reviewed_utc`; it is not independently verified.

The separate draft CSV has columns `session_id,event_id,candidate_id,
classification,notes,reviewed_utc`. Only the six displayed labels are
accepted. Import validates the complete CSV, candidate identities and UTC
timestamps before applying any rows; duplicate or invalid entries reject the
whole import. Conflicts with existing drafts or non-pending original
classifications require explicit confirmation; rejecting a conflict leaves all
drafts unchanged. The importer is for this draft format, not a direct update
of a session review file. CSV text starting with formula-like characters is
prefixed with an apostrophe to reduce spreadsheet injection risk; the draft
importer reverses this encoding. Keep and back up exported files separately,
and reconcile them with any authoritative review manually.

### Temporary local access

Opening `reports/daily/index.html` directly from disk requires no server.
For temporary HTTP on a trusted LAN, after generating reports on a separate
copy and reviewing their contents, run:

```bash
# Loopback only by default:
python3 serve_reports.py --report-dir reports/daily --port 8000
# Or explicitly bind to this computer's private LAN interface:
python3 serve_reports.py --report-dir reports/daily --bind 192.168.1.50 --port 8000
```

Replace the example private address with the actual local interface and open
`http://192.168.1.50:8000/` from a trusted device. Stop the foreground
server with Ctrl+C. The server allows only the index, named daily report files
and packaged PNG paths; it has no directory listing or write API and rejects
symbolic links and linked files. Protect the publication directory from
concurrent modification by untrusted local users. It has no authentication,
TLS or protection against users on the same network: reports contain station
configuration and input paths. Do not expose it to the internet, set up port
forwarding, or serve credentials or raw observations. No permanent service,
scheduled regeneration or automatic updates are configured.

### Staged snapshot updater

The existing `daily_report.py` command still writes files in place and is not
an atomic publication mechanism. For a separate publication root, run:

```bash
# Verify the actual detector data directory and effective min_free_gib first.
# Replace both placeholders; use a verified copy of closed observations.
python3 update_reports.py --data-dir closed-copy --output-dir reports/daily \
  --detector-data-dir /path/to/detector-data --detector-reserve-gib VERIFIED_VALUE
# Optional and potentially expensive; use verified offline copies:
python3 update_reports.py --data-dir closed-copy --output-dir reports/daily \
  --detector-data-dir /path/to/detector-data --detector-reserve-gib VERIFIED_VALUE \
  --with-spectrograms
python3 serve_reports.py --report-dir reports/daily --bind 127.0.0.1 --port 8765
```

The updater rebuilds yesterday and today in UTC and copies an older daily
package once into `archive/YYYY-MM-DD/`, without overwriting an existing
archive. Archived packages are frozen derived outputs, not regenerated history.
An OS-held nonblocking lock prevents
overlapping updates; a crashed process releases the lock. A complete staged
tree is renamed into `snapshots/` before `current.json` is atomically replaced.
The server redirects the index and `/status.json` to immutable snapshot URLs,
so report assets remain tied to the selected snapshot. For direct offline
access open the selected snapshot's `index.html`; `current.json` identifies it.
On HTTP, refreshing an older snapshot checks `/latest.json` and offers a link
to the latest version for that date. Navigation is explicit so drafts are not
silently discarded. Direct `file:` access cannot discover a new pointer in the
same way; reopen the selected index. Export drafts as a durable backup.

The updater keeps the current snapshot and `--retain-previous` previous
snapshots (default 3); additional snapshots younger than `--grace-hours`
(default 1) are protected for open pages. Before creating another snapshot,
older unprotected snapshots are deleted. The default `--max-snapshots` is 128;
if grace or retention prevents cleanup, publication fails rather than deleting
protected snapshots. Grace is based on directory modification time and is not
a browser lease; pages kept open longer can lose image access. The current
pointer is never deleted. Unrelated names are not pruned.
Published history in the pointer distinguishes previous publications from
unselected snapshots. When upgrading an older pointer without history, the
first run uses snapshot modification times as a best-effort fallback; inspect
any pre-existing orphan snapshots before enabling retention.

Only the two recent daily packages are copied into each snapshot; the archive
grows approximately with one package per historical day, including optional
images. If a two-day package occupies S bytes, N retained snapshots cost roughly
N*S, plus one archived package per older day, staging and filesystem overhead;
actual sizes vary. At a 15-minute cadence a one-hour grace period can protect
about four snapshots in addition to the configured retained history. Monitor
archive, revisions and snapshot space and back up or
remove specific derived archive packages only after operator review. No
automatic archive expiry is configured. An archival copy may survive a failed
run, but existing archives are never overwritten. An interrupted process can
leave unselected `.staging-*` directories under `snapshots/` or `archive/`,
or a renamed unselected snapshot. All count against the total budget. Before
removing a specific orphan, stop further update scheduling, acquire the same
generation lock or otherwise ensure no updater can start, inspect the current
pointer and history, verify the resolved path is a derived staging directory
inside the publication root, and preserve anything whose identity is uncertain.
Never remove the selected snapshot, observations, or an active stage. Atomic
selection does not guarantee durability through every power or filesystem failure.

### Historical revisions

When a verified copy of a closed session arrives late, explicitly generate an
independent revision for a date earlier than yesterday UTC:

```bash
python3 update_reports.py --data-dir closed-copy --output-dir reports/daily \
  --detector-data-dir /path/to/detector-data --detector-reserve-gib VERIFIED_VALUE \
  --regenerate-date 2026-12-19
```

Each invocation creates a distinct `revisions/r-<id>/` package and prints its
path. Open its `index.html` directly, or use the matching
`/revisions/r-<id>/index.html` URL on the restricted local server. Revisions
are not automatically selected, added to the main index, or substituted for
the frozen archive; compare and distribute them explicitly. They count against
the total budget and have no automatic expiry. The revision's `revision.json`
records its date, source path, creation time, current snapshot and, when
available, the SHA-256 of the existing archived summary. The regular report
records scientific provenance; the additional input fingerprint covers file
metadata only, not input contents. It cannot certify session closure or detect
all races. The operator must verify that the input is a stable closed-session
copy; a detected input change aborts publication.

### Storage safety

The actual detector directory and its **effective**, independently verified
`min_free_gib` are mandatory, even when reporting a closed copy. The detector's
documented default is not evidence of its deployed value. The updater compares
filesystem device IDs, checks both volumes, and on a shared filesystem uses
the detector reserve plus `--safety-margin-mib` (default 3072) as a floor.
It requires headroom for `--work-budget-mib` (default 1024) before starting,
checks copied package sizes and staged work between phases, and also observes
`--min-free-mib` (default 1024) on the output filesystem. Set these values
from measured workloads and expected concurrent writes, not as proof of safety.
Temporary Python and Matplotlib files are directed into staging for the normal
standalone invocation; already initialized libraries or other processes may
use different locations.

`--total-budget-mib` (default 1024) is a separate limit for the logical sizes
of **all files** under the publication root, including archived reports,
retained snapshots, revisions, spectrograms and abandoned or active stages.
The updater measures existing usage under the generation lock, checks known
copies before writing, and checks generation between phases. A budget violation
aborts publication without selecting the staged snapshot; no archived report
or protected snapshot is deleted to make room. Plan for both retained content
and transient duplicates: the 1024 MiB total is not an additional allowance
on top of the 1024 MiB per-run budget. Repeated revisions and historical
archives will eventually require operator review or a larger configured budget.

These are **best-effort checks, not a reservation or quota**. A single write
or concurrent process can cross the floor between checks; filesystem metadata,
allocation overhead and external temporary files may exceed estimates. The
same limitation applies to the total budget: a single generation step or an
external writer can temporarily exceed it between checks; external temporary
files and filesystem overhead are not measured by the logical-size total.
Use separately provisioned storage or a validated filesystem quota with
sufficient independent headroom for stronger isolation. The separate-volume
case still checks detector free space, but cannot reserve it. On failure,
insufficient space, detected input changes or UTC rollover during generation,
the previous snapshot remains selected.

### Consistent input and status

The pre/post whole-directory fingerprint detects ordinary metadata changes but
does not hash content or make an atomic input view. Active acquisition can
continually change the directory and prevent publication; undetected races
are also possible. Do not treat this as consistent live-input support.

A future design, **not implemented or validated**, should obtain an externally
created read-only point-in-time filesystem snapshot covering the complete
observation tree, or use a verified immutable copy of closed sessions.
Record snapshot identity, UTC cutoff, source and verification details; process
only that stable view and abort if its integrity or completeness cannot be
established. A copy made while files change is not a point-in-time snapshot.
Plain ext4 does not itself provide native snapshots; an appropriate snapshot
stack or separate controlled-copy workflow must be selected and independently
validated for acquisition load, retention and storage before use.

The published status schema version 2 separates `report_generation`,
`copied_session` and `live_acquisition`. The latter is always `not checked`,
with unknown freshness; a closed-copy health record cannot establish live
detector health. Report completion and copied health timestamps have separate
freshness checks in the HTTP dashboard, based on the browser clock. Snapshot
values can age after publication; absent timestamps and clock disagreements
remain unknown. `status.py` is a separate read-only inspection tool and also
does not establish process status.

Examples under `examples/systemd/` propose a non-root web service, a report
oneshot and a 15-minute timer. They are not installed or enabled. The report
service deliberately omits spectrogram generation pending CPU and I/O testing.
Its required environment file must be created from the example with the
verified detector directory and reserve; the placeholder fails closed. Adjust user,
group, interpreter, paths and output permissions before any use. Loopback and
port 8765 are defaults; binding to a private LAN address exposes report data to
that network without authentication or TLS. CPU and I/O priorities are only
best-effort: `nice` and `ionice` do not guarantee acquisition safety. Validate
the report workload, storage headroom, failure recovery and detector loss
counters separately before considering concurrent use on a campaign Pi.

Only after explicit approval and independent validation, an operator can copy
the edited examples into `/etc/systemd/system`, run `systemctl daemon-reload`,
start the web service and enable the timer. Verify with `systemctl status
meteor-graves-web.service meteor-graves-report.timer` and `journalctl -u
meteor-graves-report.service`. Disable with `systemctl disable --now
meteor-graves-report.timer meteor-graves-web.service`; remove only the
installed example units and reload systemd to roll back. None of these actions
requires restarting the acquisition service.

`summary.json` schema version 2 includes session versions, configuration,
source metadata, possible incomplete intervals, input paths, code
SHA-256 digests, generation time and limitations. Input content checksums are
not calculated. Concurrent writes can still invalidate a report; paths and
timestamps do not constitute a verified immutable snapshot. Scientific,
clock, quantization and calibration limitations remain
as described in [scientific methodology](scientific-methodology.md).
The HTML separately records the SHA-256 of `report_html.py` as presentation
provenance; the existing scientific JSON provenance remains unchanged.

### Optional experimental classifier presentation

For stable closed copies only, the standalone daily_report.py CLI accepts
repeatable `--combined-run PATH` arguments. See
[offline classification](offline-classification.md#dashboard-integration-fourth-milestone)
for the verification, separate HTML presentation and review workflow.
The default scientific artifacts, manual exports and automated updater
remain unchanged. Do not schedule classification or deploy it during the
campaign without independent validation.


## Experimental asynchronous session support

Ordinary daily reports and status remain read-only and do not require a
closed session. For experimental 1.2.0-dev metadata they add the optional
`recorded_archive_writer` object (under each session's `health` in daily
JSON, and under `latest_session` in status JSON). It includes declared
configuration, terminal UTC/reason and terminal accounting if present in
the last complete health record. Missing or incomplete terminal data is
represented by null, not zero. Historical session shapes remain unchanged.
The HTML session details show selected counters and the full recorded
health JSON. These are whole-session observations, not live queue depth,
a clean-closure certification, or proof of zero RF losses. The IQ queue
and the archive writer queue are separate.

Explicitly selected combined, v0.2 and v0.3 runs on 1.2.0-dev require the
same strict closed-copy admission as the campaign tool. The dashboard
checks archive inventory, continuous frame timing/validity, terminal
publication and index accounting, exact candidate acknowledgements and
source stability during suggestion verification. The supplied report
must match terminal accounting; rebuild it from the closed copy if stale.
The HTML records the health SHA-256, archive count and terminal provenance.
This verifies closed-copy accounting, not the physical origin of echoes
or a complete spectral replay of classification evidence. No automatic
suggestion becomes a manual decision. Mixed detector versions still
withhold incompatible pooled rates; paired suggestion counts are
descriptive only.

Use fresh matching classifier artifacts on stable offline copies. The
additional inspection reads continuous archive timing/validity when async
suggestions are explicitly requested; do not run it on the live receiver.
The change does not enable scheduled reporting, alter acquisition, or
establish Raspberry Pi performance. Stage and validate the web upgrade
separately before production deployment.
