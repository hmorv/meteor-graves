# Verification and validation plan

Status: 2026-12-21. Test categories below are distinct. A proposed gate
is not evidence that it has been passed.

## Current evidence

| Evidence | Scope |
|---|---|
| Detector 1.0.0 field acquisition, 5 minutes | 14,056 frames, 291.861 s valid exposure, one candidate, zero reported losses; short-run only |
| Detector 1.1.0 queue observations | 60/64 peak blocks, NPZ writes approximately 620–624 ms; operational observations |
| Detector 1.1.1 development | Software regression and operational changes described in README/CHANGELOG; hardware validation pending |

The regression baseline is from 1.0.0. The CI target is Python 3.11 on
Ubuntu and Windows x86_64; check actual CI results before claiming a pass.

## Gate A — Software regression

- Run `python -m unittest discover -v` in the pinned environment.
- Check candidate count, hit count, measurement precision, spectral matrices,
  schema and dtypes against the committed reference fixture.
- Preserve the documented 0.1 dB quantized-spectrum tolerance and strict
  within-environment repeatability.
- Exercise warm-up, sample gaps, queue overflow, processing failure,
  storage failure, shutdown and review of incomplete sessions.
- Record command, platform, dependency versions, revision and actual results.

## Gate B — Receiver and operational validation

Use a separate test installation/session, not an unscheduled replacement of
the active campaign detector. Suggested progressive trials are 5 minutes,
1 hour and 24 hours, then longer if satisfactory. These durations are
engineering targets, not existing results.

Record hardware and driver versions, effective sample rate, queue capacity
and occupancy, acquisition segments, controller/application/unknown losses,
archive write latency, processing time, storage consumption, CPU temperature,
throttling and restart or stop reasons. Test the actual storage device and
concurrent services planned for deployment.

Require no unexplained crashes, no application queue overflows or storage
failures in the nominal test, readable expected output files, and explicit
accounting of coverage and interruptions. Investigate reported or unknown
losses rather than interpreting their absence as proof of continuity.
Test injected failures separately; require documented failure and no
silent overwrite of observations.

Record frequency reference and uncertainty; assess gain stability and
overload experimentally. Accepted gain-control commands do not establish
their effect at VHF.

## Gate C — Scientific validation

Use deterministic simulations across multiple published seeds and a grid
of injected amplitude/SNR, duration, slope, frequency offset and interference.
Include noise-only and persistent-carrier cases. Define event matching
rules before evaluating outputs; report recovery fraction and false
candidate rate with exposure and uncertainty for each tested scenario.
Do not treat simulated amplitude as calibrated receiver sensitivity.

Review real candidate and non-candidate windows under documented criteria.
Distinguish expert assessment from independent physical confirmation.
Document missed/merged/fragmented detections and timing/measurement limits.

## Gate D — Deployment

Before upgrading production: record current commit/configuration, back up
closed sessions, confirm rollback procedure, review software and operational
results and document any intended scientific changes. Do not activate a new
detector mid-campaign solely because an update exists.

After an agreed deployment, start a new session, record the UTC boundary
and verify health and archives. Keep previous software/configuration
available. An unreleased development version stays labeled as such until
the maintainer approves a release.

## Evidence template

- Date/time (UTC):
- Version/commit and branch:
- Hardware/platform, receiver and driver:
- Configuration and test input:
- Test command and duration:
- Expected outcome:
- Observed outcome and logs/checksums:
- Pass/fail/not tested:
- Remaining limitations and reviewer:
