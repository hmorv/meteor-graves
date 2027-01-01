# Meteor GRAVES — Project charter

**Planning baseline:** 2027-01-01 UTC\
**Owner / maintainer:** Hugo Moragues Valencia (EA6AJT), Palma de Mallorca, JM19HN\
**Repository:** [hmorv/meteor-graves](https://github.com/hmorv/meteor-graves) (MIT)\
**Document status:** Proposed for maintainer approval; not a release or an authorization to deploy.

## 1. Mission

Build and characterize an affordable, autonomous passive radio meteor observation station using the nominal 143.050 MHz GRAVES signal. Preserve its observations and develop reproducible methods to understand transient radio signals, quantify detection performance and investigate changes in activity during meteor showers. Share the instrument, methods and honest results with radio amateurs and the scientific citizen-science community.

The software is a means to investigate a physical phenomenon, not the end of the project. A scientifically defensible inconclusive result is a successful experiment.

## 2. Research questions

1. Can the station record transients reliably, with known limitations, auditable timing and exposure?
2. Which recorded structures are compatible with meteor trail scattering, persistent signals, aircraft-related reflections or other interference? Which remain unknown?
3. How does candidate recovery depend on signal duration, amplitude, frequency offset, time-frequency shape and interference?
4. Is there a reproducible change in candidate or reviewed-compatible rates during a shower compared with equivalent background windows, conditional on receiver, configuration, geometry and exposure?
5. How do receiver response, local RF, polarization, antenna and the bistatic geometry affect observations?

The project does not presently measure optical ZHR, calibrated meteor flux, meteor mass, altitude, speed, individual shower membership or direction of arrival. These require additional independently justified measurements and models.

## 3. Workstreams and deliverables

| Stream | Outcome | Primary record |
|---|---|---|
| OPS — Operations & data stewardship | Auditable receiver sessions, verified backups, clock and resource health, campaign manifests | Campaign/validation records |
| ENG — Engineering | Tested, versioned acquisition and analysis software; reversible field deployments | Code, CHANGELOG, CI, deployment tags |
| SCI — Scientific investigation | Defined measurement model, calibration, labeled samples, performance estimates and uncertainty | Scientific methodology and reproducible research records |
| PUB — Publications | Five coherent Spanish-language URE articles; reproducible figures and references | [Publication plan](docs/publications.md) |
| COL — Collaboration | External review and station comparisons with explicit geometry and comparability limits | Protocols, contributor documentation |

## 4. Scientific and engineering policy

- Automated triggers are **candidates**. Morphology-compatible or probable echoes are not physically confirmed meteors. Unknown is an acceptable outcome.
- Original continuous quantized spectra, event archives, CSVs, metadata, health and station logs are immutable evidence. Continuous original IQ and phase are not retained by the normal archive: do not promise arbitrary reprocessing.
- Separate physical frequency offset from apparent Doppler; recorded peak-bin excess from calibrated SNR; detected duration from trail lifetime; nominal grid time from independently verified exposure.
- Keep software, detector version, package version, deployment and scientific-admission status distinct. A green CI run or a hardware test integrity pass is not scientific validation.
- Do not silently alter acquisition, timestamps, thresholds, segmentation, selection or data schema. Freeze settings before a campaign. If an essential intervention is authorized, record UTC, rationale, fingerprints, affected sessions and comparisons.
- Preserve frozen classifiers and holdouts. Development-informed samples cannot subsequently certify the same model independently. Use blind review, non-triggered controls, abstentions, prevalence/selection-aware metrics and uncertainty.
- Separate receiver/version strata until comparability is demonstrated. Never equate unknown loss to zero or missing coverage to zero candidates.
- Commit code, protocols, concise reports and intentional fixtures only. Keep station-local config, secrets, unpublished observations, private review keys and radio logs out of public Git. Maintain evidence manifests and verified independent backups.

The existing [repository instructions](AGENTS.md), [scientific methodology](docs/scientific-methodology.md), [validation gates](docs/validation.md) and [data format](docs/data-format.md) remain authoritative for implementation.

## 5. Proposed release and campaign gates

| Gate | Decision evidence |
|---|---|
| A — Software | Pinned Python 3.11 regression/CI, preserved reference fixtures, changed-behavior tests, compatible or versioned schemas |
| B — Instrument | Intended-host operation, actual config/driver fingerprints, writer/queue conservation, failure handling, storage/clock health and reliability with relevant concurrent services |
| C — Measurement | Frequency reference and uncertainty, RF/gain/overload controls, documented sample-continuity and exposure limitations, injected-signal recovery and false candidate rate, blind real-data evaluation as appropriate |
| D — Deployment | Maintainer-approved version and rollback, backup, distinct deployment boundary and post-start verification; separate scientific admission decision |

Gate B may pass for a bounded test without Gate C passing. A release must clearly state which capabilities are experimental, field-qualified or scientifically admissible; neither version numbering nor deployment alone confers those claims. Never remove the RTL test guard simply because endurance was successful.

## 6. 2027 outcomes (proposed, not guaranteed)

By summer: close and safeguard the Ursids evidence; finalize the Quadrantids engineering record; characterize the detector and RF path; agree a stable, reversible observing configuration before a major campaign such as the Perseids. By year end: pursue longer-duration operations, reproducible comparative analyses, independent review, and all four remaining URE manuscripts ready/submitted when their evidence gates pass. Seek other stations' participation only with a documented protocol. A scientific or technical paper beyond URE is optional and evidence-driven.

## 7. Governance

- [STATUS.md](STATUS.md): dated audit and evidence ledger; update after field or repository milestones.
- [ROADMAP.md](ROADMAP.md): phases and exit gates, not fixed promises.
- [BACKLOG.md](BACKLOG.md): stable work IDs, dependencies, deliverables and acceptance checks.
- [docs/publications.md](docs/publications.md): editorial continuity, figures, dependencies and claims.
- Review priorities at the end of each campaign and monthly while actively developing. One maintainer should explicitly approve scope, release, scientific admission and publication decisions.
- Proposed integration branch is the existing default `develop`; decide the role and protection of `master` before any release. Do not rewrite history or delete branches/tags without separate review.
- No repository, deployment, or campaign changes are authorized by this draft.
