# Scientific methodology

This document supplements README.md. It defines a proposed analysis protocol
for the reference station; it does not claim that every step has already
been performed.

## Research question and observation model

Does the rate of transient signals compatible with meteor trail scattering
change during a shower period relative to comparable background windows?
The passive receiver monitors the nominal GRAVES carrier at 143.050 MHz.
Counts depend on illumination, observing geometry, receiver response, local
interference, exposure and detection criteria. They are not optical ZHR.

## Configuration freeze

Before the analysis, record the UTC windows, station configuration, software
version, hardware chain, frequency reference, calibration uncertainty and
all known changes. Preserve incomplete sessions as well as clean sessions.
If a necessary acquisition change occurs, start a new session and analyze
the configurations separately unless comparability is demonstrated.

The documented defaults at 192 kS/s are a 16384-point Hann FFT, 75% overlap,
11.71875 Hz bin spacing, approximately 85.33 ms window and 21.33 ms hop,
±2500 Hz archive, 13 dB threshold, two consecutive trigger frames,
0.25 s closing interval and 8 s warm-up. These are configuration details,
not measured sensitivity or physical resolution guarantees.

## Candidate review

Use the following suggested labels consistently:

| Label | Evidence to record |
|---|---|
| meteor_probable | Localized transient morphology compatible with meteor scattering; note alternatives |
| aircraft | Morphology or persistence suggesting an aircraft-related reflection |
| carrier | Persistent narrowband emission or its variation |
| broadband_rfi | Simultaneous broad spectral disturbance |
| unknown | Insufficient or conflicting evidence |

A plausible short transient or Doppler trace is not proof of meteoric
origin. Review surrounding continuous spectra, not only event plots.
Inspect long, interrupted and potentially fragmented events carefully.
Leave uncertain events unknown. Do not add a confirmed class unless a
separate, documented independent confirmation procedure supports it.

Review all candidates when feasible; otherwise define a reproducible
stratified sample by UTC hour and spectral SNR. Also sample non-triggered
windows using a documented seed and selection method. Blind reviewers to
the shower period where practicable. Preserve candidate IDs, classifications,
notes, reviewer identity or pseudonym, and review date separately from
original observations.

## Exposure and comparison

- Aggregate by UTC hour using archived valid frames and their represented
  hop time, not elapsed wall time between first and last files.
- Keep recorded time, valid exposure, broadband veto exposure, raw candidate
  count and reviewed count distinct. A gap or a missing hour is not zero
  detections. Avoid overlapping or duplicate sessions in totals.
- The README calls for at least 45 minutes of valid exposure per hourly
  comparison interval. Flag exceptions rather than silently discarding them.
- Use identical inclusion and veto rules across observation windows. Report
  sensitivity to excluding broadband-vetoed time; ensure the numerator uses
  events eligible for the corresponding denominator.
- Aggregate counts and exposure before dividing:
  `rate_per_hour = 3600 * count / valid_seconds`.
  A zero denominator produces an undefined rate, not zero.
- Compare equivalent UTC hours on different days, with windows selected
  before examining the final rate results.

For uncertainty, exact Poisson intervals may be used if the arrival model
is defensible. Report assumptions, clustering and overdispersion; consider
block bootstrap or aggregated analyses when dependence warrants it.
Reviewed samples must not be presented as complete classifications.

## Publication checklist

Report raw and reviewed counts, exposure, timing method and uncertainty,
configuration changes, known losses, calibration status, selection criteria,
representative spectra (including ambiguous/RFI examples), analysis scripts
and software revision. Note that apparent Doppler is measured frequency
offset, that spectral SNR is peak-bin excess, and that detection duration
is not necessarily the physical meteor trail lifetime.

The project does not establish a calibrated observed volume, GRAVES
illumination history or meteor detection efficiency. Do not infer individual
shower membership, mass, height, speed or ZHR from receiver data alone.
See the scientific references in [README.md](../README.md).
