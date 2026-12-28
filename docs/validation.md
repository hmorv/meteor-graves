# Verification and validation plan

Status: 2026-12-23. Test categories below are distinct. A proposed gate
is not evidence that it has been passed.

## Current evidence

| Evidence | Scope |
|---|---|
| Detector 1.0.0 field acquisition, 5 minutes | 14,056 frames, 291.861 s valid exposure, one candidate, zero reported losses; short-run only |
| Detector 1.1.0 queue observations | 60/64 peak blocks, NPZ writes approximately 620–624 ms; operational observations |
| Detector 1.1.1 ARM64 software tests | Maintainer-reported 26/26 tests passed on Raspberry Pi, commit `5de0b38`, 21 December 2026; software tests only |
| Detector 1.1.1 production deployment | 21 December 2026, 19:47:50 UTC; systemd override and session metadata confirm version 1.1.1, effective queue 512 blocks, Airspy library 1.6.8, firmware R6.0.0-CD; sustained operational validation pending |
| Observation dashboard | Maintainer-reported Windows x64/Python 3.11.9: 89/89 tests including browser tests; Linux x86_64/Python 3.12.16 independent review: 84 passed, five browser tests skipped. Target-Pi resource validation pending. |
| Experimental async 1.2.0-dev ARM64 software tests | Maintainer-reported 293 discovered, 285 passed, eight skipped; Python 3.11.2; commit `5eb4470` |
| Experimental async 1.2.0-dev ARM64 paced simulation | Quiet 1/10 s injected waits and controls; reported reference equivalence for completed arms, expected synchronous overflow at 10 s |
| Experimental async 1.2.0-dev field startup | 23 December 20:58:49 UTC; first 1407-frame archive published; no reported loss, peak IQ queue 1/512; sustained qualification pending |

See the [deployment record](async-deployment-20261223.md) for the evidence
and limitations. Software tests, synthetic stress, initial acquisition
and sustained qualification remain separate gates.

The independent v0.2.0 comparative refinement was exercised on Linux x86_64
with Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0 and Matplotlib 3.10.8:
177 discovered tests, 171 passed, six optional browser tests skipped because
a usable Chromium executable was unavailable; zero failures. Seventeen new
tests exercise the refinement rules, recurrence, provenance and output
isolation. The maintainer subsequently reported on 23 December 2026 that
the Windows test run discovered 177 tests: 171 passed, zero failed, six
optional browser tests skipped because Playwright was not installed.
The subsequent real-data manifest records Windows AMD64, Python 3.11.9
and NumPy 1.24.4. The maintainer subsequently reported a green GitHub Actions run.
A smoke run on two historical detector 1.0.0 closed copies processed seven
original candidates; one ambiguous v0.1 suggestion changed to meteor-like.
This verifies execution only, not improvement or classification accuracy.
The maintainer reprocessed the two detector 1.1.1 development sessions
(118 candidates), with 19 additional meteor-like suggestions. The exported
run manifests, tables and v0.1 baseline checksums were independently
cross-checked. See [offline classification](offline-classification.md) for
the descriptive 53-candidate comparison and limitations; no held-out
scientific or hardware validation has yet been established.

The optional dashboard comparison was exercised on Linux x86_64,
Python 3.12.16: 194 discovered tests, 187 passed, seven optional browser
tests skipped because Chromium was unavailable, zero failures. Seventeen
new tests cover paired views, input isolation, rejection of stale or
inconsistent artifacts, unchanged scientific outputs and optional browser
interaction. JavaScript syntax was checked, not live browser behavior.
A metadata-only smoke report with the actual exported run01/run02 artifacts
verified 55 paired candidates (eight changes) for 21 December UTC and
63 paired candidates (11 changes) for 22 December UTC, respectively.
The latter report also contained 644 candidates without a refinement.
Spectra were not included in that smoke test; it validates report linkage
and UTC-day selection only, not detection performance or Pi deployment.

The regression baseline is from 1.0.0. The CI target is Python 3.11 on
Ubuntu and Windows x86_64. The maintainer reported both CI checks passing
after the Windows temporary-path test correction (`fa196b7`). Browser
tests were optional in that workflow; desktop CI does not certify receiver
performance. The 1.1.1 deployment record is distinct from the dashboard tests.

## Version-stratified campaign report compatibility

The 1.2.0-dev closed-copy admission update was exercised on Linux x86_64,
Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0, Matplotlib 3.10.8.
The full suite discovered 301 tests: 293 passed, eight optional Chromium
tests skipped, zero failures (28.568 s). The campaign module contributed
15 passing tests, eight new. Fixtures verify identical suggestion and
exposure results for equivalent sync/async inputs, independent strata within
the same UTC hour, empty candidate inventories, rejection of inconsistent
writer counters, terminal failure, unexpected archive artifacts, missing
or duplicate event acknowledgement, unsupported metadata and overlap or
configuration mismatch. These are synthetic software tests, not scientific
or field validation. Windows/Python 3.11 CI and real closed 1.2.0-dev replay
remain pending. No changes to acquisition code or the production service.

## 28 December clock-sync guard software check

On Linux x86_64 with Python 3.11.18, NumPy 1.24.4, SciPy 1.10.1 and
Matplotlib 3.7.5, the uploaded source snapshot plus the clock-sync guard
was exercised using `MPLBACKEND=Agg python -m unittest discover -v`.
379 tests were discovered: 370 passed, nine optional browser tests were
skipped because Playwright was not installed, and there were zero failures
(43.449 s). All ten new clock-sync tests passed. The example unit and
drop-in also passed a static `systemd-analyze verify` check with systemd
257 on the development host. No live systemd startup, delayed-NTP boot,
ARM64 receiver operation or UTC accuracy was validated by these checks.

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

## 25 December desktop checkpoint

See [checkpoint](ursids-campaign-checkpoint-20261225.md). A desktop review
of the supplied ZIP discovered 320 tests; 311 passed and nine optional
Chromium tests were skipped (executable unavailable), zero failures/errors,
38.237 s. Linux x86_64, Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0,
Matplotlib 3.10.8. This does not substitute for the pinned Python 3.11
Ubuntu/Windows CI or ARM64 hardware qualification. Seven frozen classifier
hashes and five previously recorded deployed-file hashes match the ZIP;
running Pi files were not rehashed. The active field trial shows ~30 h 12 min
of elapsed acquisition at the supplied health record; 72 h and terminal
writer conservation are pending. No new detector release or scientific
validation is claimed.
