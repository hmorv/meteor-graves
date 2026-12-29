# Observation data and provenance

This is a descriptive reference based on the documented detector 1.1.1
development format, not a normative independent schema or parser
implementation. Earlier versions may omit fields. Inspect session metadata
and the actual files before analysis.

## Session layout

```text
data/YYYYMMDDTHHMMSSZ_UUID/
  session.json
  events.csv
  health.jsonl
  spectra/S000001.npz
  events/E000001.npz
  review/
    hourly.csv
    manual_review.csv
```

Synthetic sessions have a `_SIM` suffix. Never mix them into field totals.
Real-hardware RTL development recordings use `_RTL_TEST` and version
`1.3.0-rtl-dev`, with explicit `experimental_test: true` and
`scientific_admission: false`. These are **not** scientific observations.
Their NPZ/CSV array layout is unchanged, but their nominal frame time
is not qualified exposure. See [RTL recorder test](rtl-recorder-test.md)
for test-only health semantics, native counts and audit. The review
directory also contains optional generated PNGs.

| File | Meaning |
|---|---|
| session.json | Effective acquisition settings, versions, timing and receiver information |
| events.csv | Original candidate records and event spectral archive paths |
| health.jsonl | Health, exposure, sample-loss, archive, error and shutdown records |
| archive_timing.jsonl | Optional development-only timing sidecar (see [archive timing](archive-timing.md)); not a scientific data file |
| spectra/*.npz | Continuous analyzed-band spectra |
| events/*.npz | Candidate spectra with available context |
| review/hourly.csv | Derived exposure and raw candidate statistics |
| review/manual_review.csv | Editable candidate classifications and notes |

Experimental async mode records version `1.2.0-dev`, writer limits in
`session.json` and optional `async_archive` accounting in the terminal
health record. See [async detector](async-detector.md) for the fields,
publication order and partial-session limitations. NPZ and event CSV
science fields are unchanged. Keep experimental sessions separate from
the 1.1.1 observation campaign.

The original acquisition files must not be changed after a session closes.
Review outputs are derived; manual classifications require separate backup.
Atomic file replacement does not make a whole session transactional.
An interrupted session can contain missing archives or incomplete CSV rows.

## Continuous archive arrays

| Key | Interpretation |
|---|---|
| utc_unix | POSIX UTC timestamps, seconds |
| doppler_axis_hz | Apparent Doppler axis, Hz |
| power_db_x10 | int16 quantized spectral power; divide by 10 for dB |
| valid | Detector initialized and data available for evaluation |
| peak_bin_snr_db | Peak-bin spectral excess, dB |
| peak_doppler_hz | Apparent Doppler of peak bin, Hz |
| broadband | Broadband interference veto indication |
| segment | Contiguous acquisition segment identifier |
| noise_dbfs | Contemporaneous estimated spectral noise level |

Time-indexed arrays must align with the number of spectral frames. Verify
the frequency dimension against the stored axis and do not assume array
widths or sample rates are identical between sessions. Consult versioned
regression tests for exact format checks. Treat malformed or missing data
as a documented limitation rather than silently filling gaps.

## Measurement semantics

Spectral power is normalized FFT bin power in logarithmic units, not
calibrated dBm. Peak-bin SNR is not audio-band receiver SNR.
Detection duration follows trigger frames and hop intervals; finite window
length affects short events. Apparent Doppler includes oscillator error
and does not uniquely determine velocity.

UTC is derived from host callback anchoring and sample counts, not GPS/PPS.
Do not interpolate across acquisition segments or undocumented gaps.
Separate controller-reported, application-rejected, shutdown-pending and
unknown losses. Earlier logs may not contain the newer diagnostics.

The archive is quantized spectral power, not IQ. Phase, unarchived
frequencies and arbitrary FFT changes cannot be recovered. The original
per-bin detection state may not be reconstructable from stored arrays.

## Backup and derived results

After clean closure (or documented interruption), copy the whole session
to a durable destination. Record the session ID, original version/commit
and SHA-256 checksums of the acquired files. Verify the copy before relying
on it. Do not treat files being actively written as a final snapshot.
Keep source archives and derived outputs separate.

By default, the development daily reporter reads only the `utc_unix`, `valid`, and
optional `broadband` arrays from each archive; it does not decompress the
spectral power matrix. With `--with-spectrograms`, it additionally reads the
candidate event spectral matrices to produce separate PNGs. Its derived files and interpretation of
overlaps and missing inputs are described in [offline reporting](offline-reporting.md).

Proposed layout for future offline reprocessing (not implemented):

```text
analysis/<analysis-run-id>/
  manifest.json
  candidates.csv
  hourly.csv
  plots/
```

A manifest should include the source session IDs and input file checksums,
source detector revision, analysis code revision and schema version,
parameters, UTC execution time, excluded intervals with rationale and
output checksums. Never replace live events.csv with a redetection result.
