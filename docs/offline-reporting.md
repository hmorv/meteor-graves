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

`summary.json` schema version 2 includes session versions, configuration,
source metadata, possible incomplete intervals, input paths, code
SHA-256 digests, generation time and limitations. Input content checksums are
not calculated. Concurrent writes can still invalidate a report; paths and
timestamps do not constitute a verified immutable snapshot. The standalone
HTML contains tabulated distributions, not generated plots or external
resources. Scientific, clock, quantization and calibration limitations remain
as described in [scientific methodology](scientific-methodology.md).
