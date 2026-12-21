# Changelog

## 1.1.1 (development hotfix; not released)

- Preserve the detector's FFT, window, overlap, frequency correction, noise
  baseline, broadband veto, event segmentation, and default threshold.
- Replace platform-dependent numeric hashes with a reference fixture generated
  from detector 1.0.0, portable quantized-spectrum tolerances, strict detection
  and schema checks, and exact within-environment repeatability tests.
- Replace station-specific code defaults with generic station metadata and
  validate loaded configuration values.
- Record queue occupancy, controller-reported losses, internally discarded
  samples and pending samples abandoned during a processing failure, archive
  write duration, processing time, free space, clock-step warnings, shutdown
  reason, and native Airspy library version.
- Drain queued samples after a requested stop or queue overflow, while keeping
  the stop-on-overflow policy.
- Preserve a processing or storage exception when a pending queue-overflow
  error is also present, record each error once, and keep the overflow block,
  controller losses, and shutdown backlog as separate counts.
- Preserve initialization exceptions when native receiver cleanup also fails;
  log the secondary cleanup error.
- Make session metadata and manual-review updates atomic, preserve existing
  human classifications, tolerate incomplete sessions, and document the
  read-modify-replace race between concurrent review processes.
- Run the pinned Python 3.11 test suite on Ubuntu and Windows x86_64.
- Distinguish the historical detector 1.0.0 field acquisition from the
  detector 1.1.0 queue measurements and the unvalidated detector 1.1.1
  development version.
- Increase the default bounded acquisition queue from 64 to 512 blocks, allow
  a validated `queue_capacity_blocks` override from 1 to 4,096, and record the
  effective queue capacity in session metadata. Stop-on-overflow and existing
  loss accounting are unchanged.
- Document the Raspberry Pi 4 queue and NPZ write-latency observations from
  detector 1.1.0. The larger queue is intended to absorb temporary latency
  peaks, not sustained throughput deficits. A decoupled bounded archive writer
  is documented as a future proposal only.
- Document remaining scientific limits, operational validation needs, and the
  CITATION.cff metadata.
- Document a future multi-SDR acquisition architecture; no additional SDR
  backend or offline redetection is included.

## Known limitations

- CI on x86_64 is not ARM64/ARMHF, Raspberry Pi, or SDR validation.
- Weak/short echo sensitivity, multi-seed false-positive rates, long-duration
  acquisition stability, and detector 1.1.1 field behavior remain unvalidated.
- Archived spectra are quantized and do not contain raw IQ; offline redetection
  and algorithm changes require separately versioned outputs and validation.
- Concurrent `manual_review.csv` read-modify-replace operations are not locked.
