# Meteor GRAVES — EA6AJT

Automatic radio meteor echo detection and monitoring using the French GRAVES radar at **143.050 MHz**.

![Status](https://img.shields.io/badge/status-experimental-orange)
![Language](https://img.shields.io/badge/Python-3-blue)
![Platform](https://img.shields.io/badge/platform-Linux%20ARM-green)

## Overview

Meteor GRAVES is an open-source experimental radio meteor monitoring system developed by **EA6AJT** in Palma de Mallorca, Spain (Maidenhead locator **JM19HN**).

The project aims to provide an affordable, reproducible instrument for amateur radio astronomy and citizen science, using commercially available amateur radio equipment and open-source software.

The receiver monitors the GRAVES radar frequency in order to detect transient radio signals compatible with meteor trail scattering. It is an entirely passive receiving station and does not transmit.

The system preserves continuous spectral data, not just automatically detected events, so observations can be independently reviewed after acquisition.

## Features

- Automatic detection of radio meteor echo candidates.
- Direct Airspy HF+ acquisition through the native `libairspyhf` library.
- Continuous FFT spectrum acquisition with adaptive per-bin noise baseline estimation.
- UTC event timestamps and exposure monitoring.
- Echo detection duration, peak spectral signal-to-noise ratio and apparent Doppler measurements.
- Continuous spectral data preservation and event spectrograms.
- CSV event export, hourly statistics and manual classification templates.
- Read-only observation status and offline UTC daily reports.
- Acquisition health, reported sample loss and available storage monitoring.
- Reproducible tests using synthetic IQ signals.
- Unattended operation on Raspberry Pi using systemd.

## Reference receiving station

| Component | Equipment |
|---|---|
| Callsign | EA6AJT |
| Location | Palma de Mallorca, Spain |
| Maidenhead locator | JM19HN |
| Receiver | Airspy HF+ Discovery |
| Antenna | Diamond X-30 |
| Computer | Raspberry Pi 4 |
| Operating system | Raspberry Pi OS / Debian Bookworm, ARM64 |
| Reference frequency | 143.050 MHz |
| Feed line | Approximately 10 m of RG-213 |

## Scientific objectives

- Monitor meteor activity through radio forward scatter.
- Investigate temporal variations in detected echo candidates.
- Characterize their duration, spectral intensity and apparent Doppler.
- Evaluate the capabilities and limitations of affordable amateur radio equipment.
- Compare observations with other stations when suitable data are available.
- Provide reproducible data and software for amateur radio and scientific studies.

## Observation campaigns

| Campaign | Date | Status |
|---|---|---|
| Ursids | 21–29 December 2026 | In progress; experimental detector 1.2.0-dev deployed on 23 December |
| Quadrantids | January 2027 | Planned |

## Project status

**Current field detector: experimental 1.2.0-dev, deployed on the reference
Raspberry Pi on 23 December 2026 at 20:58:49 UTC. The default CLI remains
synchronous 1.1.1. Long-duration operational and scientific validation is pending.**

The maintainer authorized a reversible intervention after eight reported
1.1.1 queue-overflow restarts. The first asynchronous archive was published
with peak acquisition queue occupancy 1/512 and no reported losses.
See the [deployment record](docs/async-deployment-20261223.md) for the
revision, ARM64 tests, initial field evidence and rollback. A
[25 December interim checkpoint](docs/ursids-campaign-checkpoint-20261225.md)
records favorable longer-duration evidence, preliminary UTC exposure and
event morphology on an open session. This is not a stable release or proof
that the overflow problem has been resolved. Use the existing frozen offline
pipeline on stable closed copies; keep detector versions separate.

### Recorded deployment of detector 1.1.1

On 21 December 2026 the maintainer reported 26/26 software tests passing
on the ARM64 Raspberry Pi for hotfix commit `5de0b38`. The production
service was restarted at 19:47:50 UTC using a systemd override. The new
session metadata confirmed detector 1.1.1, effective
`queue_capacity_blocks=512`, Airspy library 1.6.8 and firmware R6.0.0-CD.
Detector 1.1.0 had been used for the preceding operational measurements.

This is a recorded deployment and successful software test run, not a
long-duration receiver or scientific validation. Preserve the 1.0.0
regression reference and annotate version boundaries when comparing campaign
sessions. The automated reporting dashboard remains offline development
software; neither the reporting service nor its timer has been enabled on
the campaign Pi. See the [campaign log](docs/campaigns/ursids-2026.md) and
[validation plan](docs/validation.md).

### Historical field acquisition with detector 1.0.0

The five-minute acquisition below used detector 1.0.0, before the recorded
1.1.1 deployment. It is historical evidence, not a measurement of 1.1.1.

On 21 December 2026, an initial five-minute acquisition was completed with the reference Raspberry Pi 4 and Airspy HF+ Discovery. Independent review of the spectral archives and health records reported:

| Measure | Result |
|---|---:|
| Spectral frames | 14,056 |
| Valid frames | 13,681 |
| Frequency bins per frame | 427 |
| Recorded time | 299.861 s |
| Valid exposure | 291.861 s |
| Controller-reported sample losses or interruptions | 0 |
| Candidates | 1 |
| Estimated spectral storage rate | 2.09 GiB/day |

The candidate had a maximum spectral-bin SNR of 15.39 dB, apparent Doppler of -343.75 Hz, and a recorded detection duration of 42.7 ms. Two consecutive frames exceeded the 13 dB threshold. The spectral maxima in seven consecutive frames were reported as approximately coherent in frequency, but frequency coherence is not part of the current detector. This candidate is not a scientifically confirmed meteor.

The acquisition and software tests are separate evidence. A five-minute run with no reported losses does not establish long-term acquisition stability, effective VHF gain behavior, detection efficiency, or false-positive rates. Detected events remain **candidates**, not independently confirmed meteors. Radio detection counts cannot be directly converted into optical Zenithal Hourly Rates (ZHR).

### Early queue measurements with detector 1.1.0

The first live queue measurements were reported from a Raspberry Pi 4 running detector 1.1.0 with an Airspy HF+ Discovery at 192,000 complex samples/s and 2,048-sample `complex64` blocks. The system had 3.1 GiB of available RAM, an ext4 microSD filesystem, and no reported throttling.

| Measurement | Reported result |
|---|---:|
| Queue capacity in 1.1.0 | 64 blocks (about 683 ms of IQ) |
| Peak queue occupancy | 60 / 64 blocks |
| NPZ write latencies | 620.27 ms and 623.81 ms |
| Processing time / represented real time | about 0.168 |
| Queue overflows in the earlier 1.0.0 run | 7 |

These are operational observations supplied for this hotfix, not validation of version 1.1.1. The default queue is now 512 blocks (about 5.46 seconds at the reported rate), configurable from 1 to 4,096 blocks. At 2,048 `complex64` samples per block, 512 full blocks contain about 8 MiB of IQ payload, excluding Python and queue overhead. The larger buffer is intended to absorb temporary write-latency peaks; it cannot remedy sustained processing or storage throughput below the incoming data rate. Stop-on-overflow and loss accounting remain in effect.

## Table of contents

- [Installation and quick start](#1-installation-and-quick-start)
- [Acquisition configuration](#2-acquisition-configuration)
- [Calibration and initial validation](#3-calibration-and-initial-validation)
- [Data output and measurement definitions](#4-data-output-and-measurement-definitions)
- [Storage and processing requirements](#5-storage-and-processing-requirements)
- [Review and export](#6-review-and-export)
- [Scientific methodology](#7-scientific-methodology)
- [Software verification](#8-software-verification)
- [Development and reproducibility](#9-development-and-reproducibility)
- [License](#license)
- [References](#references)

## 1. Installation and quick start

### Installation

Clone this repository or download and extract the source archive. If you have downloaded it to a Windows PC, you can copy the extracted directory to a Raspberry Pi from PowerShell:

```powershell
scp -r .\meteor-graves pi@raspberrypi.local:/home/pi/
```

Replace the username, hostname or IP address as appropriate for your installation. On the Raspberry Pi:

```bash
ssh pi@raspberrypi.local
cd ~/meteor-graves
cp config.example.json config.json
bash install.sh
df -h .
timedatectl
airspyhf_info
/usr/bin/python3 detector.py --probe
/usr/bin/python3 -m unittest discover -v
```

Use the system Python interpreter to take advantage of the Debian APT packages for armhf and arm64. The installation script installs the Airspy HF+ library and tools, NumPy, SciPy and Matplotlib.

The Airspy USB device must not be in use by another application. Stop any software using that receiver, but there is no need to stop other radio services, such as dump1090, PiAware or radiosonde_auto_rx, if they use separate receivers and antennas and the Pi has sufficient USB power.

If the USB power budget is insufficient, stop the relevant service and remove the unused receiver before connecting the Airspy. On Raspberry Pi, check the power and throttling status with:

```bash
vcgencmd get_throttled
```

A result of `throttled=0x0` means that no current or historical throttling flags have been recorded since boot. This does not guarantee that the USB power budget is sufficient under every load condition.

If the receiver cannot be opened after installation, reconnect it and check `lsusb` and `airspyhf_info`. If necessary, inspect the installed udev rules and user/group permissions. Do not run the detector as root as a permanent workaround.

Use `airspyhf_info`, not `airspy_info`, which is intended for the Airspy R2 and Mini.

> [!IMPORTANT]
> Connect the receiving antenna directly to the Airspy using a suitable adapter. Never transmit through an antenna connected to the SDR, and avoid transmitting through nearby antennas if the RF power could overload or damage the receiver. Disconnect or adequately protect the receiver before nearby transmissions and log the resulting interruption. Avoid connecting or disconnecting antennas during thunderstorms.

### Initial five-minute acquisition

```bash
/usr/bin/python3 detector.py --out data --seconds 300
```

The program prints the available sample rates, firmware version and return codes for the requested receiver controls. A summary is displayed approximately every 30 seconds, with candidate events reported as they close.

Detecting zero candidates in five minutes does not, by itself, indicate a receiver or software failure.

To review the most recent session:

```bash
S=$(ls -dt data/* | head -1)
/usr/bin/python3 review.py "$S" --plots --archive S000001.npz
ls -lh "$S/review"
```

Copy the review directory to your PC or open the PNG images. If you selected another output directory, replace `data` accordingly. Do not mix simulated sessions, which have a `_SIM` suffix, with real observations.

### Continuous operation

Choose **one** of the following methods. Do not run a manual capture and the systemd service simultaneously.

#### Option A: Persistent terminal session

If GNU Screen is not installed, install it with `sudo apt install screen`.

```bash
screen -S meteor
/usr/bin/python3 detector.py --out data
```

Detach using Ctrl+A followed by D. Reattach with:

```bash
screen -r meteor
```

Press Ctrl+C to stop the detector cleanly.

#### Option B: Automatic systemd service

Check that the service file uses the correct username and installation path. The example assumes user `pi` and directory `/home/pi/meteor-graves`.

```bash
sudo cp meteor-graves.service.example /etc/systemd/system/meteor-graves.service
sudo install -D -m 0644 wait_for_clock_sync.py /usr/local/lib/meteor-graves/wait_for_clock_sync.py
sudo install -D -m 0644 examples/systemd/30-clock-sync.conf /etc/systemd/system/meteor-graves.service.d/30-clock-sync.conf
sudo systemctl daemon-reload
sudo systemctl enable --now meteor-graves.service
sudo systemctl status meteor-graves.service --no-pager
journalctl -u meteor-graves.service -f
```

Stop or resume acquisition with:

```bash
sudo systemctl stop meteor-graves
sudo systemctl start meteor-graves
```

Each launch creates a new session and never overwrites previous observations. If your username or installation directory differs, edit `User`, `WorkingDirectory` and `ExecStart` in the service file before enabling it.

The service restarts the detector after failures. If a persistent USB or disk-space problem occurs, stop the service and resolve the underlying issue. Data are never deleted automatically.

The companion clock-sync drop-in checks `timedatectl` before every service
start, including automatic restarts. It waits up to 120 seconds per attempt
and exits unsuccessfully if the host does not explicitly report
`NTPSynchronized=yes`. The service's restart policy still applies. This
requires an independently configured, working NTP client. Installing the
drop-in on an existing station does not require restarting a currently
healthy acquisition. See [clock synchronization guard](docs/clock-sync-guard.md)
for compatibility, verification, limitations and rollback. For manual
acquisition, check clock synchronization separately before starting.

## 2. Acquisition configuration

Copy `config.example.json` to a local `config.json` and adapt the station callsign, locator and antenna description. Local `config.json` files are ignored by Git. If no file is present, the detector uses generic station metadata and the scientific defaults below. Existing partial `config.json` files remain supported; supplied values override defaults.

| Parameter | Initial value |
|---|---|
| Nominal GRAVES carrier | 143.050 MHz |
| SDR center frequency | 143.040 MHz (carrier at +10 kHz, away from IQ DC) |
| IQ sample rate | Lowest supported rate ≥96 kS/s (normally 192 kS/s); configurable |
| Archived bandwidth | ±2500 Hz around the reference |
| FFT size | 16384 at 192 kS/s; selected for an approximately 85 ms window |
| Window | Hann, 75% overlap |
| FFT bin spacing | 11.71875 Hz at 192 kS/s |
| Equivalent noise bandwidth (ENBW) | 17.58 Hz at 192 kS/s |
| Time hop | 21.33 ms at 192 kS/s |
| Initial detection threshold | 13 dB of spectral excess in one bin |
| Trigger | 2 consecutive frames above threshold |
| Event closing | 0.25 s without a new trigger |
| Continuous archive | Compressed NPZ approximately every 30 s |
| Detector warm-up | 8 s after start or reported sample loss |
| Gain controls | Fixed-mode request via legacy API; attenuation step 0, preamp 0 |

The Airspy applies its internal DSP for IQ processing and tuning. The legacy gain controls have "HF" in their names: acceptance of these commands does not establish their actual effect in VHF.

The software records requested control values and return codes. It does not claim calibrated absolute gain. Verify gain stability and absence of compression experimentally.

If the gain control commands fail, the detector continues with a warning to avoid losing the observation campaign. Document this limitation. The persistent firmware calibration is not modified.

## 3. Calibration and initial validation

Complete the following checks before freezing the acquisition configuration for a campaign, whenever possible.

1. **Synchronize the Raspberry Pi clock.** Run `timedatectl`, check that the system clock is synchronized and that the NTP service is active. Correct the clock before acquisition if necessary. Record the synchronization status and, when using Chrony, save the output of `chronyc tracking`.

   Python callback arrival times are not high-precision absolute timestamps. The detector anchors timestamps to the host clock at the first callback, subtracting the block duration, and interpolates subsequent timestamps by sample count. The `callback_offset_s` field approximates drift and latency between the calculated time and callback arrival. It does not correct USB delays and is not a substitute for GPS/PPS timing.

2. **Allow the receiver to stabilize for 15–30 minutes**, preferably while collecting test data. Record the time, equipment, actual antenna and feed line, installation height, location and observing conditions.

3. **Run the five-minute test** and review the continuous spectrogram. Look for a stable noise floor, persistent signals, spurious emissions, transient signals, computer interference and local transmissions. Check CPU usage with `top`, temperature with `vcgencmd measure_temp` where available, disk space and logs. Do not assume that any observed spectral line belongs to GRAVES.

4. **Calibrate frequency if a reliable reference is available.** Prefer a known, stable RF source close to 143 MHz, such as a suitably attenuated laboratory reference. Record the true and measured frequencies.

   Set `correction_hz` in `config.json` to the measured frequency minus the true frequency.

   Example:

   Nominal reference: 143050000 Hz  
   Measured reference: 143050080 Hz  
   Correction: +80 Hz

   The correction adjusts the frequency axis and center of the analyzed bandwidth, not the physical receiver calibration. Without a reliable reference, leave the correction at zero and report measured offsets as apparent Doppler with unknown oscillator error. Do not use a meteor echo as a frequency reference or assume that the strongest peak corresponds to zero Doppler.

5. **Validate the frequency axis** by checking that a reference tone, when used, appears on the expected side of zero. Ensure that the receiver is not overloaded. Never connect a transmitter directly to the SDR.

6. **Evaluate the detection threshold.** If the initial test produces excessive false positives, inspect the spectra before increasing the threshold (for example, to 15 dB). If plausible echoes are weak, consider testing 11–12 dB in a separate trial session.

   Do not tune the threshold to produce an anticipated shower-related increase. Once the configuration has been selected, freeze it before the predicted maximum. Document changes as separate sessions and do not combine rates without accounting for these differences.

   If full calibration is not possible before the campaign, start with the defaults and label the observations as provisional.

## 4. Data output and measurement definitions

Each execution creates a new directory under `data/YYYYMMDDTHHMMSSZ_UUID/`. Synthetic sessions are explicitly identified by a `_SIM` suffix.

| File | Contents |
|---|---|
| `session.json` | Configuration, software versions, receiver and native library versions, effective queue capacity, sample rate, requested controls, FFT window, resolution and timestamp method |
| `events.csv` | Candidate ID, UTC start/end, detection duration, peak spectral SNR, peak/minimum/maximum apparent Doppler, trigger frame count, quality flags and numerical spectrogram path |
| `events/E000001.npz` | Event spectral matrix, with approximately 2 s of preceding context when available, the event itself and approximately 0.25 s of closing context |
| `spectra/S000001.npz` | Every spectral frame within the analyzed band, including frames without triggers and frames recorded during warm-up |
| `health.jsonl` | Acquisition status, exposure, free space, reported and internally discarded samples, queue occupancy, write/processing timings, clock-step warnings, errors and shutdown reason |

Interrupted events may have no closing context. PNG spectrograms can be generated later using the review script.

### Continuous spectral archive format

Compressed NumPy NPZ files contain the following arrays:

| Array | Meaning |
|---|---|
| `utc_unix` | POSIX UTC timestamps in seconds |
| `doppler_axis_hz` | Apparent Doppler frequency axis, in Hz |
| `power_db_x10` | Quantized int16 spectral power matrix; divide by 10 to obtain dB values |
| `valid` | Detector initialized and data available for evaluation |
| `peak_bin_snr_db` | Peak-bin spectral excess relative to the detector reference, in dB |
| `peak_doppler_hz` | Apparent Doppler of the peak bin |
| `broadband` | Broadband interference veto flag |
| `segment` | Contiguous acquisition segment identifier |
| `noise_dbfs` | Estimated contemporaneous spectral noise level |

### Measurement definitions and limitations

- **Spectral power:** 10 log10 of normalized FFT bin power. Values are not calibrated dBm, 2.5 kHz bandwidth SNR or S-meter readings.
- **Spectral SNR:** excess in the strongest detected FFT bin relative to the detector's noise/reference baseline. It is not a conventional communications receiver SNR measured across a specified audio bandwidth.
- **Detection duration:** time between detected frames, extended nominally by half a hop at each end. Short echoes may appear longer due to the approximately 85 ms Hann window. The bin spacing and time hop are sampling intervals, not independent guarantees of physical measurement accuracy.
- **Apparent Doppler:** frequency displacement of the strongest bin from the chosen reference, subject to frequency calibration uncertainty. It does not uniquely determine radial velocity in this bistatic geometry.
- **Archived data:** continuous quantized spectra, not raw complex IQ samples. They support retrospective review at the stored resolution, but cannot recover signal phase, change the original FFT/window, reconstruct the full RF spectrum or recover events outside the archived band.

Spectral files are written atomically. A power failure may lose the current block (up to approximately 30 s), an open event and/or a CSV entry.

The detector uses a configurable bounded acquisition queue (512 blocks by default) and stops if that queue overflows, a USB error occurs or available storage falls below the configured limit. On queue overflow it records the controller-reported loss separately from the exact callback block rejected by the application queue, and drains already queued blocks before shutdown. If processing fails before queued blocks can be drained, the exact remaining count is recorded separately as pending samples discarded during shutdown; it is not added to the callback-discard total. A stream timeout or an unquantified driver failure is marked as an unknown loss; the software does not invent an estimated sample count. systemd can restart the detector, creating a separate session. Reported sample losses create a new acquisition segment and trigger reinitialization. Unreported sample losses may not be detected.

Health records also include peak queue occupancy, spectral archive write duration, processing elapsed time relative to represented sample time, free space before and after archive writes, and the native Airspy library version when available. The `dropped_samples` value in the libairspyhf callback is reported per delivered transfer, not cumulatively; callback reports are accumulated once. Callback wall-clock versus monotonic-clock offset changes of at least one second are logged as possible clock discontinuities. This diagnostic does not change timestamps or measurement values.

For isolated development, `--async-writes` enables the experimental
1.2.0-dev bounded NPZ writer; see [async detector](docs/async-detector.md).
The synchronous 1.1.1 path remains the default. The documented 23 December
intervention is a specific exception; do not make further unplanned changes
to the active campaign. The [archive stress comparison](docs/archive-stress.md)
uses a virtual arrival clock to reproduce synchronous overflow and
exercise asynchronous recovery and backpressure without a receiver. The
[wall-clock paced stress harness](docs/archive-stress-realtime.md) adds
independent arrivals, pacing controls and CPU/queue measurements.

For separate development runs, the experimental `--profile-writes` flag
adds a monotonic timing sidecar; see [archive timing](docs/archive-timing.md).
Do not enable it on the active campaign receiver.

## 5. Storage and processing requirements

The first five-minute field acquisition corresponds to an estimated spectral storage rate of 2.09 GiB per day. This is an extrapolation, not a full-day measurement. The earlier 30-second synthetic test produced an archive of approximately 760 KiB; actual storage use varies with signal levels and compression efficiency.

The estimated uncompressed data volume is approximately 3.5–4 GB per day, plus event data. Allow 20–30 GiB of free space for a week of monitoring, preferably on an external USB SSD, with additional headroom if the observed consumption is unusually high.

The default free-space reserve is 2 GiB. No files are automatically deleted.

When using an SSD, update the output directory in both the command and service configuration. Confirm that the drive is mounted and that the service user has write access. For a drive mounted at `/mnt/meteor`, add the following under the `[Unit]` section of the service file:

```ini
RequiresMountsFor=/mnt/meteor
```

Verify that concurrent radio services on the Pi do not lose samples. The synthetic benchmark on the development machine is not a Raspberry Pi 4 performance measurement.

## 6. Review and export

```bash
S=$(ls -dt data/* | head -1)

# Inspect completed records while acquisition is still running:
tail -n 10 "$S/events.csv"
tail -n 5 "$S/health.jsonl"

# After the session ends:
python3 review.py "$S" --plots --archive S000001.npz
```

The `review/` directory contains:

- A PNG spectrogram for each candidate, with turquoise markers identifying its detection interval.
- The selected continuous archive spectrogram.
- `hourly.csv`: recorded time, valid exposure, broadband veto time, candidate counts and exposure-normalized raw event rates by UTC hour.
- `manual_review.csv`: template for manual classification.

`manual_review.csv` is updated incrementally. Existing classifications, notes, and additional columns are preserved; only candidate IDs not already present are appended. The update is written atomically. Incomplete trailing rows in `events.csv` are reported and skipped, and incomplete or missing spectral archives are skipped with a warning. Original observation files are not changed.

The atomic replacement prevents a partially written review file, but the read-modify-replace sequence is not protected by an inter-process lock. Concurrent review runs or edits to `manual_review.csv` during a review run can overwrite one another; use one review process per session and avoid editing the file while it is being updated.

Spectrogram colors show spectral bin power above the contemporaneous median noise estimate. The detector additionally uses a per-bin baseline, so the plotted and detection scales may differ.

Raw hourly CSV counts include flagged events. Exclude or classify them explicitly when analyzing results. Do not add hourly rates from different sessions. Instead, sum counts and valid exposure, then calculate:

```
rate_per_hour = 3600 × total_candidates / total_valid_seconds
```

Hours with no archived data are missing observations, not zero detections.

### Manual classification

Suggested labels:

| Label | Interpretation |
|---|---|
| `meteor_probable` | Signal morphology compatible with a meteor echo |
| `aircraft` | Probable aircraft-related reflection |
| `carrier` | Persistent carrier or other narrowband emission |
| `broadband_rfi` | Broadband radio-frequency interference |
| `unknown` | Insufficient evidence for a reliable classification |

Long and interrupted events are flagged for review. Signals lasting more than 120 s can be fragmented into several candidates; do not treat each fragment as a separate meteor. Overlapping echoes can be merged, and echoes with rapidly changing frequency may be less readily detected.

A radio observation alone does not establish a meteoric origin.

### Offline status and daily reports

An experimental [observation checkpoint extractor](docs/observation-checkpoints.md)
can verify a single acknowledged prefix of an open asynchronous session on a
desktop. The prefix is not a closed observation; daily reports withhold
affected normalized rates. The experimental [incremental desktop store](docs/incremental-observation-sync.md)
reuses verified NPZ objects across cuts; export builds an independent copy.
An experimental [SSH desktop pull](docs/remote-observation-sync.md) is
available for lab validation; real SSH, field impact, retention and scheduling remain pending.

These development tools read observation files without changing them or
interacting with the acquisition service:

```bash
python3 status.py --data-dir data
python3 status.py --data-dir data --json
python3 daily_report.py --data-dir data --date today
python3 daily_report.py --data-dir data --date yesterday
python3 daily_report.py --data-dir data --date 2026-12-21 --output-dir reports/daily
# Optional, more expensive: generate report-package candidate images.
python3 daily_report.py --data-dir data --date 2026-12-21 --with-spectrograms
# Verify the actual detector data directory and effective min_free_gib first.
# Substitute their real values; this reads only a verified closed-session copy:
python3 update_reports.py --data-dir closed-copy --output-dir reports/daily \
  --detector-data-dir /path/to/detector-data --detector-reserve-gib VERIFIED_VALUE
```

Dates and hourly intervals are UTC. Status freshness refers to the latest
health record, with a default stale threshold of 120 seconds (adjustable with
`--stale-seconds`); it does **not** check whether a process is running. The
acquisition span is the elapsed time between the first and last reported
archive frame centres, not valid exposure. Missing fields are unavailable,
not zero.

Each daily report writes `report.html`, `summary.json`, `events.csv` and
`hourly.csv` under `reports/daily/YYYY-MM-DD/`, or under the specified output
directory. The standalone HTML includes an offline interactive dashboard,
with light/dark themes, responsive charts, mobile candidate cards, filters and
sortable desktop tables;
without JavaScript its unfiltered tables and scientific warnings remain readable.
Spectrogram generation is disabled unless `--with-spectrograms` is supplied.
Output must be
outside the data directory. `reports/` is Git-ignored. Synthetic sessions are
excluded. Reports contain station configuration and paths; check them before
sharing. Regenerating a date replaces that date's report files.

Candidate filters affect only event counts, event-based charts, highlights and
the candidate table, never report-wide exposure or normalized rates. Exporting
filtered candidates creates a separate CSV in the browser. To view an existing
candidate PNG, explicitly copy it into the report package as
`spectrograms/<session-id>/<event-id>.png`; images are associated using both
identifiers. The opt-in flag generates those images from event NPZ archives
using the existing review plot; missing or unsafe inputs are reported.
The candidate viewer supports separate, exportable review drafts, with imported
and unsaved decisions distinguished. Confirm a download only after verifying it.
Drafts are temporarily recoverable across refreshes in the same browser tab;
export them for durable storage. Drafts never modify original classifications or
the report's validated totals.

An index is generated at `reports/daily/index.html`, usable directly from
disk. For temporary local-network access, see the restricted, read-only
server procedure in [offline reporting](docs/offline-reporting.md). Reports
contain station metadata and paths, so use only a trusted network; the server
has no authentication or encryption and is not an internet service.
The optional updater builds immutable snapshots, atomically selects a completed
snapshot and publishes `status.json`. Its optional spectrogram mode reuses
verified images with matching source provenance. The example timer proposes
15-minute intervals but is not installed, and does not enable spectrograms.
Snapshot retention is bounded, with a grace period for open pages; older daily
packages are stored once in a separate, growing archive. A verified detector
reserve, additional safety margin, total storage budget and separate per-run
work budget govern the storage checks. To analyze late-arriving closed sessions,
`--regenerate-date YYYY-MM-DD` creates a separately identified historical
revision without replacing the archived or current report. These checks are
best-effort, not a reservation against concurrent writers. Status distinguishes
copied sessions, report generation and unchecked live acquisition. See
[offline reporting](docs/offline-reporting.md)
for limits and the proposed consistent-input design. Do not schedule reporting
alongside a campaign until its resource impact and recovery have been separately
validated.

Exposure is the union of archived frame-centred hop intervals, clipped at UTC
hour/day boundaries. It does not interpolate gaps or infer missing archives.
Candidate IDs combine session and event IDs. Overlapping sessions are exposed
in the report and their hourly rates are withheld because candidate records
may describe the same signals. Rates are also withheld for mixed/unknown
settings within an hour, incomplete event records, or events outside
available valid frames. The 45-minute criterion is shown independently of
raw counts. The daily rate aggregates counts and exposure only for compatible,
non-overlapping sessions. Rates do not exclude broadband-vetoed time.

Files may change while a session is active, so a report is not an atomic
snapshot; missing/incomplete inputs and unknown coverage are disclosed rather
than treated as proof of zero detections. Independent review reported successful
offline analysis of two real detector 1.0.0 observation copies: seven candidates
and 2,715.157 seconds of valid exposure, with all 108 original files unchanged
according to SHA-256 verification. The maintainer also reports that the
previous interactive reporting implementation was tested on Raspberry Pi on
21 December 2026 using two historical 1.0.0 sessions. The new mobile dashboard
has not been validated on Raspberry Pi; this reporting evidence does not
establish long-duration detector 1.1.1 field validation.
See [offline reporting](docs/offline-reporting.md) for precise semantics.

## 7. Scientific methodology

### Research question

Does the rate of transient signals compatible with GRAVES meteor echoes observed by an amateur radio receiving station increase during the Ursid meteor shower relative to the background, under comparable instrumental settings?

The initial campaign is intended to support a reproducible experimental report for *Radioaficionados*, the magazine of the Spanish amateur radio association URE.

### Observation plan

| Period | Purpose |
|---|---|
| 21 December 2026 | Installation, initial calibration and pre-maximum observations |
| 22 December 2026 | Predicted maximum observation period |
| 23–26 December 2026 | Post-maximum evolution |
| 27–29 December 2026 | Subsequent reference period |
| January 2027 | Planned comparative Quadrantid campaign |

Dates are campaign planning windows, not confirmed detections of shower maximum activity.

### Observing and analysis protocol

1. **Preserve all sessions** between 21 and 29 December, or longer where possible, including hours without candidate events. Consult IMO and IGN forecasts and their uncertainties. The predicted shower maximum is not a confirmed observation.

2. **Predefine comparison windows in UTC** before reviewing the data, including equivalent UTC hours on preceding and subsequent days. Do not interpret every daily peak as a shower signature. The radiant and bistatic path geometry, sporadic meteors, interference and transmitter availability all influence detections. Record suspected transmitter outages. The subsequent 27–29 December reference period is not necessarily free of meteors from other sources.

3. **Keep the receiving station configuration fixed.** Do not change antenna position, feed line, receiver, gain, detection threshold or location during the campaign. Record local transmissions, configuration changes, interruptions and overload. Compare equivalent UTC hours and valid exposure, and publish the percentages of time covered and vetoed.

   Avoid extrapolating rates from extremely short intervals. As a predefined criterion, require at least 45 minutes of valid exposure per hourly interval and report exceptions. Repeat the analysis by also excluding broadband-vetoed time, or report both exposure denominators, applying the same rule across periods.

4. **Validate candidates and non-detections.** Review all detected candidates, or a random sample stratified by UTC hour and SNR if event numbers are too large. Review a sample of windows without triggers using the archived spectra before comparing periods. Where possible, blind the reviewer to the observation period. Record classifications and reasons, applying the same criteria throughout.

   Compare results with external radio meteor stations when suitable observations are available. Temporal coincidences without GPS/PPS have timing uncertainty, and different stations observe different path geometries and volumes.

5. **Present results transparently.** Plot event counts and exposure by UTC hour, distributions of duration, spectral SNR and apparent Doppler, and representative positive and contaminated spectrograms.

   Exact Poisson confidence intervals may be appropriate for small counts under suitable assumptions. If independent Poisson arrivals are not a reasonable assumption because of overdispersion or autocorrelation, consider hourly aggregation or block bootstrap methods. Avoid claims of statistical significance without sufficient observations and a justified statistical model.

6. **Respect instrumental limitations.** A Diamond X-30 vertical antenna has a different radiation pattern and polarization response from a directional Yagi. The effective observed volume, individual meteor detection efficiency and actual GRAVES availability or illumination duty cycle are not known.

   Do not convert counts into optical ZHR, attribute individual echoes to the Ursid shower, or infer meteor mass, altitude or velocity from these single-receiver observations.

### Detection algorithm

The detector identifies transient narrowband spectral increases relative to the local noise estimate and a per-bin baseline.

- The baseline is initialized using the median of the first 8 seconds of data.
- It is updated slowly using non-triggered, non-vetoed frames with clipped updates.
- The broadband veto is triggered if more than 20% of analyzed frequency bins exceed 6 dB of excess, or if the frame's median noise estimate increases by more than 6 dB relative to the baseline.
- The initial 13 dB threshold with two consecutive trigger frames is heuristic, not a calibrated false-alarm probability.
- This algorithm is not a trained meteor classifier.

Study sensitivity retrospectively by reviewing archived spectra and applying alternative criteria without altering the original observations. An independent offline redetection executable and a definitive automatic classifier are not yet included.

## 8. Software verification

### Running the tests

```bash
python3 -m unittest discover -v
```

The regression suite runs without RF hardware. It checks the fixed-seed synthetic echoes and their numerical measurements, exact repeatability of archived spectral values, CSV/JSON/JSONL/NPZ fields and dtypes, detector warm-up, reported-gap segmentation, configuration validation, queue accounting, shutdown cleanup, clock-step diagnostics, and interrupted-session/manual-review behavior.

To run a separate demonstration:

```bash
python3 detector.py --simulate --out data
S=$(ls -dt data/*_SIM | head -1)
python3 review.py "$S" --plots --archive S000001.npz
```

### Synthetic test results

Three injected echoes were recovered in the baseline synthetic regression run. The same seeded spectra and reported event measurements are checked for repeatability.

| Echo | Injected duration | Detected duration | Detected peak apparent Doppler |
|---|---:|---:|---:|
| 1 | 0.350 s | 0.4053 s | +300.78 Hz |
| 2 | 1.100 s | 1.152 s | −496.09 Hz |
| 3 | 0.120 s | 0.192 s | +933.59 Hz |

No additional candidates were reported in this specific synthetic test, which also contained a persistent narrowband interferer. This does not establish the real-world false-positive rate.

### Example spectrogram

![Simulated meteor echo showing changing Doppler frequency and a persistent interfering carrier](examples/simulacion_eco_doppler.png)

*Example generated from synthetic IQ data. This is not a real meteor observation or an Ursid shower measurement. The plotted example is explicitly marked as a simulation.*

The simulator generates relatively strong echoes. These tests do not establish receiver sensitivity, real-world meteor detection efficiency or the sustained acquisition performance of the Raspberry Pi. The five-minute field acquisition described above is a separate hardware observation, not a software test.

## 9. Development and reproducibility

### Repository structure

```text
meteor-graves/
├── meteor_graves/
│   ├── acquisition/       # Receiver contracts, Airspy, RTL-SDR and conditioning
│   ├── storage/           # Archive writer, async coordination and timing
│   ├── analysis/          # Offline classification, morphology and observation helpers
│   ├── reporting/         # Reports, review, serving and live HTML
│   ├── monitoring/        # Status and bounded station telemetry
│   ├── synchronization/   # Checkpoints, incremental store and SSH transfer
│   └── station_log.py     # Shared UTC log formatting
├── tools/                 # Engineering diagnostics, stress and validation commands
├── tests/                 # Automated tests and scientific regression fixtures
├── docs/                  # Architecture, methodology, evidence and campaign records
├── examples/              # Example outputs and systemd configuration
├── detector.py            # Stable recorder entry point and orchestration
├── wait_for_clock_sync.py # Standalone systemd pre-start helper
├── *.py                   # Legacy compatibility imports / entry points
├── config*.example.json   # Example station configuration
├── install.sh             # Existing Debian/Raspberry Pi installation
├── meteor-graves.service.example
├── pyproject.toml         # Optional Python distribution metadata
└── requirements-dev.txt   # Pinned Python 3.11 test dependencies
```

Most implementation modules live in the packages above. The root Python
compatibility files deliberately remain: deployed commands, external scripts,
and the frozen classifier's absolute imports depend on them. The recorder
orchestration stays in `detector.py`, and the clock guard stays standalone
because the documented systemd installation copies that one file outside the
checkout. Shared UTC logging is in `meteor_graves/station_log.py`; the
legacy import resolves to the same module. Neither recorder nor clock guard
source is changed by this layout.

The receiver contracts, Airspy and RTL-SDR adapters, and RTL IQ conditioning
implementations are in `meteor_graves/acquisition/`. The five former
root-level modules remain compatibility imports of those same module
objects, including the shared receiver types. New internal imports can
use the package paths directly. No package installation is required;
the checkout remains runnable through the existing root entry points.
Deploy complete revisions, not individual adapter or launcher files.

The bounded archive writer, asynchronous acknowledgement coordinator and
archive timing instrumentation are in `meteor_graves/storage/`. Their
three legacy root imports alias the same module objects. Publication,
queue limits, error handling and archive formats are unchanged.

The offline classification, spectral diagnostics, morphology and shared
observation helpers are in `meteor_graves/analysis/`. The moved files
retain their original bytes (including their imports) and are kept together
so the frozen classifier chain can check the same source hashes as before.
Root-level CLI commands and imports remain supported. Run new commands with
`python -m meteor_graves.analysis.classify` (or the corresponding module).
Campaign and daily-report provenance identifies the actual implementations,
not their root compatibility entry points. The report implementation hashes
may change with the layout while the frozen classifier hashes remain intact.

Report generation, manual review, spectrograms, snapshot publication and
the report server are implemented in `meteor_graves/reporting/`. The
read-only status and independent bounded telemetry sampler are implemented
in `meteor_graves/monitoring/`. The implementation source bytes and the
live monitor HTML asset are unchanged. Keep a complete checkout: the HTML
asset is now alongside the server implementation, while root-level CLI
commands and imports (including the example systemd commands) continue to
work. New commands can also use module execution, for example
`python -m meteor_graves.reporting.daily_report --help` or
`python -m meteor_graves.monitoring.status --help`. No reporting service
is enabled or deployed by this layout change.

The verified acknowledgement-prefix checkpoint, incremental store and
read-only SSH stdio transfer implementations are in
`meteor_graves/synchronization/`. Root-level CLI entry points and imports
remain supported, as do module execution and direct execution by absolute
implementation path in a complete checkout. Only the direct-execution
import bootstrap changed in the moved implementations. The helper remains
standard-library-only; store/checkpoint schemas, transport protocol, exit
codes and SSH options are unchanged. This does not deploy the helper or
authorize synchronization against an active campaign receiver.

Engineering diagnostic and validation implementations are in `tools/`.
Run them from the repository root using `python -m tools.<module>`
(for example, `python -m tools.audit_rtl_test --help`).
The six legacy root-level scripts and imports remain compatibility entry
points during the migration. They dispatch to the same module implementations
without changing command-line arguments, return codes, or output schemas.
The stress harness source-digest manifests retain their existing basename
keys; digests identify the actual implementations under `tools/` and
`meteor_graves/storage/`, not the root-level compatibility modules.
Historical recorded digests remain associated with their original commits.

The distributed example configuration is generic. Keep each station's `config.json` local and preserve a copy alongside its observation session for reproducibility.

Do not commit large live observation datasets to the source repository. Use `.gitignore` to exclude the generated `data/` directory, NPZ files, temporary files, Python caches and virtual environments.

### Development environment

Python 3.11 is the supported development and CI version and matches Debian Bookworm's system Python. The pinned development dependencies are NumPy 1.24.4, SciPy 1.10.1 and Matplotlib 3.7.5. The tests use the Python standard-library `unittest` runner.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m unittest discover -v
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1`. Raspberry Pi installations should continue to use Debian APT packages as described in the installation section. GitHub Actions runs the pinned Python 3.11 software tests on Ubuntu and Windows x86_64, without RF hardware; this does not certify ARM64, ARMHF, Raspberry Pi performance, or receiver operation.

The numerical reference fixture in `tests/fixtures/` was generated with detector 1.0.0 from the initial baseline commit. It checks full spectral and event matrices, dimensions, candidate count, hit counts, and file schemas. Quantized spectral values allow at most one stored unit (0.1 dB); rounded event fields allow only their CSV precision. Exact repeatability is checked separately within each test environment. The `segment` array is required to remain signed integer data, while its width may be `int32` or `int64` across platforms.

For reproducible scientific results, preserve the original source archive or exact Git commit, acquisition configuration, original session metadata, raw spectral archives, health logs, manual classifications and analysis parameters. Record any deviation from the original protocol.

### Optional local package installation

The source checkout remains the supported Raspberry Pi deployment workflow.
For desktop development, an optional setuptools distribution includes the
implementation packages, legacy modules, engineering tools and the report
server's HTML asset. It does not include station configuration, observations,
test fixtures or systemd installation. The distribution version
`1.3.0.dev0` is development packaging metadata, not a detector version,
scientific admission decision, or release announcement.

In a dedicated Python 3.11 virtual environment, install the pinned
`requirements-dev.txt` dependencies first, then build/install locally:

```bash
python -m pip install -r requirements-dev.txt
python -m pip wheel --no-deps . --wheel-dir dist
python -m pip install --no-deps dist/meteor_graves-1.3.0.dev0-py3-none-any.whl
python -m meteor_graves.reporting.daily_report --help
python -m detector --help
```

When running the installed detector, always supply an explicit external
`--config` path and an appropriate `--out` path. Native receiver libraries,
USB permissions and services are still external system dependencies. A package
installation is not a field deployment or a substitute for receiver-specific
validation. Keep the complete source checkout for the tests and regression
fixtures.

### Planned improvements

- Longer real-world acquisition and stability testing on Raspberry Pi.
- Sustained hardware validation of detector 1.1.1; the detailed field record above is from 1.0.0 and the queue measurements are from 1.1.0.
- Frequency and gain validation under VHF observing conditions.
- Multi-seed noise-only false-positive tests and weak/short-echo sensitivity tests.
- Independent offline redetection with configurable thresholds.
- Improved interference rejection and candidate classification.
- Further validation and development of observing campaign summaries.
- Validate staged, locked report publication and status snapshots on the target
  hardware before any scheduled use during acquisition.
- Comparison with other radio meteor monitoring stations.
- Multi-SDR acquisition is experimental; see the [architecture](docs/multi-sdr-architecture.md), [standalone RTL-SDR transport diagnostic](docs/rtl-transport-diagnostic.md) and [finite RTL detector and bounded endurance tests](docs/rtl-recorder-test.md). RTL-SDR is admitted only to isolated development test recordings, not scientific observations.

### Future archive-writer architecture (proposal only)

A future implementation could move finalized archive payloads to a dedicated, single writer worker through a separate bounded queue. The DSP thread would enqueue immutable, time-ordered archive jobs; the writer would retain atomic NPZ replacement and report write latency, backlog, and failures. Shutdown would stop acquisition, drain the writer queue, and surface any write error. The writer queue must remain bounded and apply explicit backpressure or stop acquisition if it fills; an unbounded queue would only exchange lost samples for uncontrolled memory growth. This architecture is not implemented and must not change DSP results, timestamps, or file schemas.

The current simulator uses relatively strong synthetic echoes and does not establish real-world detection efficiency or false-positive rates. Archived NPZ files contain quantized spectra rather than raw IQ, so they cannot restore phase or support arbitrary changes to acquisition-time FFT processing. Apparent Doppler remains frequency displacement, not a calibrated radial velocity. The recorded 1.1.1 ARM64 software tests and deployment do not establish sustained Raspberry Pi or SDR performance, or ARMHF compatibility.

### Contributing

Issues, feedback, test results and observations from other receiving stations are welcome. When reporting detections or operational issues, include software version or Git commit, SDR model, antenna, locator, sample rate, configuration, UTC observation interval and relevant logs when possible.

Never include credentials or other sensitive station information in public reports.

## License

See the [LICENSE](LICENSE) file for the project's license terms.

## References

- [Airspy HF+ Discovery — manufacturer specifications](https://airspy.com/airspy-hf-discovery/)
- [Airspy HF+ — libairspyhf API](https://github.com/airspy/airspyhf/blob/master/libairspyhf/src/airspyhf.h)
- [Debian Bookworm — libairspyhf1](https://packages.debian.org/bookworm/libairspyhf1)
- [International Meteor Organization — Radio Observations](https://www.imo.net/observations/methods/radio-observation/)
- [International Meteor Organization — Handbook for Meteor Observers, section 6.3](https://www.imo.net/files/books/Handbook_for_meteors_observers.pdf)
- [Unión de Radioaficionados Españoles (URE)](https://www.ure.es/)

---

Developed by **EA6AJT — Palma de Mallorca, Balearic Islands, Spain (JM19HN)**.

## Experimental offline morphology suggestions

Use `classify.py` on a stable copy of a closed session, not on the active
acquisition installation. It writes independent suggestions and a manifest
without changing original detections or manual review. See
[offline classification](docs/offline-classification.md) for the command,
provisional rules and scientific limitations.

The independent `classify_context.py` tool adds experimental continuous
context hints and nearby candidate links. It writes a separate manifest and CSV;
see the same [offline classification guide](docs/offline-classification.md).

The third experimental tool, `classify_combined.py`, joins the two completed
runs for the same stable session copy, verifies provenance and produces
separate, explainable triage suggestions. No automated label becomes a manual
decision or a confirmed meteor count. See the same guide for the three-step
workflow, including conflict handling and limitations.

Daily HTML reports accept repeatable `--combined-run` options for completed
combined runs on the same closed copies. Suggestions, conflicts and
provenance appear separately from manual decisions. The default scientific
JSON/CSV outputs and statistics do not change; scheduled reports do not run
classification. See the [offline classification guide](docs/offline-classification.md)
for the opt-in dashboard workflow.

The optional `classify_v2.py` refinement compares preserved v0.1 suggestions
against additional duration, decay and very-short-transient criteria, with
frequency recurrence diagnostics and a separate manifest. It requires
verified upstream runs on stable closed copies and does not change the
detector or scientific report schemas. For daily HTML reports, supply
repeatable `--refinement-run` options alongside the matching
`--combined-run` options to display paired v0.1/v0.2 comparisons, change
filters and per-candidate evidence. See the [offline classification guide](docs/offline-classification.md).

The frozen v0.2.0 candidate-only comparison against a blind AI-assisted
visual review of 100 stratified candidates from three reserved sessions is
recorded in [held-out validation](docs/classifier-heldout-validation.md).
This supports further investigation, not a validated physical meteor
classifier. The evaluated sessions must not serve as an independent test
for a later version informed by their results.

Use the optional `diagnose_spectrum.py` diagnostic on stable desktop copies
to investigate individual frozen v0.2 gates and local contiguous spectral
components versus total strong bins. It verifies and replays v0.2 without
producing new suggestions; see the [offline classification guide](docs/offline-classification.md).


The separate experimental `classify_v3.py` refinement replays frozen v0.2
and replaces only the total strong-bin width gate for additional promotions.
It uses the local contiguous component width and retains all other gates
and existing non-unknown suggestions. See the [offline classification guide](docs/offline-classification.md)
and [blinded development review](docs/classifier-v03-development-review-run01.md).
The three development-session diagnostic tables reproduce the 17 projected
promotions; the maintainer's full source replay is recorded in
[replay run 01](docs/classifier-v03-replay-run01.md). Independent evaluation
remains pending. Daily HTML reports optionally accept repeatable
`--v3-run` options alongside the corresponding `--combined-run` and
`--refinement-run` options. Scientific counts, scheduling and detector
behavior remain unchanged.

The daily dashboard also accepts opt-in combined/v0.2/v0.3 runs from cleanly
closed experimental 1.2.0-dev copies. It reuses strict campaign session
admission and checks terminal writer accounting before presenting suggestions.
Ordinary reports and status expose recorded writer limits and terminal
diagnostics (unknown when absent), not live writer backlog. The expensive
closed-copy check is only used for explicitly requested async classifier runs.
See [offline reporting](docs/offline-reporting.md) for limitations.

For additional **measurements only**, `morphology_features.py` investigates
persistent bands and local transient contrast using a longer continuous
context, and provisional time-linked Doppler ridge and intensity-envelope
measurements within the recorded event, including unresolved-link diagnostics
and optional measurements of original `review_long` events under unchanged
data-quality gates. It neither replaces nor changes
the frozen v0.3 classifier. See
[continuous morphology features](docs/continuous-morphology-features.md)
for the experimental desktop workflow and limitations.

The separate experimental `morphology_components.py` tool uses the
unchanged quality gate and full-band time-frequency support graphs to
describe coexisting or ambiguous regions within one original candidate,
without classifying or counting them as sources. See
[offline multicomponent analysis](docs/offline-multicomponent-analysis.md).

## Experimental station monitor

The optional independent [station telemetry](docs/live-telemetry.md) sampler
reads bounded metadata/health tails and systemd/hardware status without
opening spectra. It publishes a small atomic JSON file outside observations
and reports. An explicitly configured web endpoint displays sample freshness,
recorded archive counters and acquisition IQ queue diagnostics separately
from process state. Example timer deployment needs independent Pi validation.

## Multi-session campaign report

An experimental offline report combines explicitly selected closed copies
with the v0.3 classifier rules and archived UTC exposure. Supports 1.1.1
and cleanly closed experimental 1.2.0-dev sessions, with separate version
strata and no pooled rates. The async session terminal accounting must pass
strict publication and index checks. See the
[campaign report guide](docs/campaign-report.md). Run on a separate
computer, never the active campaign receiver.
