# Repository instructions

Meteor GRAVES is an experimental passive radio meteor monitoring system
maintained by Hugo Moragues Valencia (EA6AJT).

## Before making changes

- Read README.md, CHANGELOG.md, ROADMAP.md and the relevant files in docs/.
- Check the current branch, working tree and detector version. Do not overwrite
  unrelated work, local station configuration or observations.
- Keep repository documentation, source code and commit messages in English.
- Distinguish implemented features, experimental evidence and proposals.

## Scientific integrity

- Treat automated detections as candidates, not confirmed meteors.
- Preserve original observation files and original live detections. Manual
  review and offline processing must produce separate, traceable outputs.
- Do not silently change the FFT, window, overlap, frequency axis, threshold,
  baseline, veto, event segmentation, timestamp policy or measurement units.
- Do not change the active observing installation during a campaign merely
  to deploy a development improvement. An essential intervention must have
  a documented reason, UTC time, version and affected sessions.
- Record effective settings, not just requested values. Keep unknown sample
  loss distinct from known controller and application losses.
- Do not infer optical ZHR, meteor velocity or shower membership from these
  records alone.

## Development and verification

- Work on a separate development branch for behavioral changes.
- Prefer small, reviewable commits. Add tests for changed behavior and
  preserve the detector 1.0.0 regression reference.
- Run `python -m unittest discover -v` in the pinned Python 3.11 development
  environment. Report the actual result and platform; do not claim hardware
  validation from desktop CI.
- Preserve existing file schemas or explicitly version and document changes.
- Update CHANGELOG.md and relevant documentation when behavior changes.
- Do not commit credentials, station-local config.json, live datasets or
  generated temporary outputs. Track the intentional regression fixtures.

## Deployment

- The campaign started with detector 1.0.0; the maintainer recorded deployment
  of detector 1.1.1 (commit `5de0b38`) at 19:47:50 UTC on 21 December 2026.
  Confirm the actual running version and effective settings before any
  intervention; do not assume that repository merges deploy software.
- Detector 1.1.1 passed reported ARM64 software tests (26/26) and was deployed,
  but has not been formally released or established as field-validated for
  sustained acquisition or scientific performance.
- The maintainer recorded an authorized experimental 1.2.0-dev deployment
  at 20:58:49 UTC on 23 December 2026 (commit `5eb4470`, async mode).
  Follow the [deployment record](docs/async-deployment-20261223.md).
  Do not treat this as a stable release or modify it without a new decision.
- Keep automated reporting disabled on the campaign Pi until its resource
  impact has been independently validated.
- Never start a second acquisition against the receiver used by a live
  session. Validate separately and plan a reversible deployment.

See [validation](docs/validation.md), [data format](docs/data-format.md),
[scientific methodology](docs/scientific-methodology.md) and
[multi-SDR proposal](docs/multi-sdr-architecture.md).
