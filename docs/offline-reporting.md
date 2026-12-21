# Offline observation reporting

**Status: development.** Independent review reported successful offline
analysis of two real detector 1.0.0 observation copies: seven candidates and
2,715.157 seconds of valid exposure; SHA-256 verification found all 108
original files unchanged. This reported result is not a test of these tools on
Raspberry Pi or field validation of detector 1.1.1; both remain pending.
Neither reporting tool controls the acquisition process or writes to observation directories. Run them on a
verified copy of closed sessions for reproducible results. Reading active
sessions can produce inconsistent snapshots, and reading archive timing arrays
can compete with the ongoing acquisition for storage and CPU.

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
in the browser. With JavaScript disabled, the unfiltered report-wide coverage,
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
directory. Report regeneration leaves packaged images in place; users are
responsible for verifying provenance and associating the correct image.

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
Drafts disappear on reload or browser closure; export them before leaving.
After export, verify the downloaded file and explicitly confirm it was saved.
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

`summary.json` schema version 2 includes session versions, configuration,
source metadata, possible incomplete intervals, input paths, code
SHA-256 digests, generation time and limitations. Input content checksums are
not calculated. Concurrent writes can still invalidate a report; paths and
timestamps do not constitute a verified immutable snapshot. Scientific,
clock, quantization and calibration limitations remain
as described in [scientific methodology](scientific-methodology.md).
The HTML separately records the SHA-256 of `report_html.py` as presentation
provenance; the existing scientific JSON provenance remains unchanged.
