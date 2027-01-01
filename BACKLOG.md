# Meteor GRAVES — 2027 actionable backlog

**Draft:** 2027-01-01. No GitHub issues or commits created. Stable IDs are proposed for future tracking. They are not existing issue numbers.

Priority: P0 = immediate preservation/safety/observing boundary; P1 = critical path; P2 = important after dependencies; P3 = optional. Status: Active (operator-reported), Ready, Blocked, Planned, Done (documented, with stated limits). Each row is a proposed work package, except explicitly completed evidence. Assign one owner per item when adopted (initially maintainer); review acceptance before closing. Existing documents contain design details and test commands.

## Operations & data stewardship

| ID | Priority / state | Task and output | Acceptance / dependency |
|---|---|---|---|
| OPS-01 | P0 / Active | Complete Quadrantids segmented TEST acquisition without changing RF/DSP. | Record actual UTC spans, command/hash, source revision/config/library fingerprints, exact serial, archive locations, segment audit and exit results; retain failures. Keep TEST guard and separate root. Preflight clock, storage, throttling, exclusive receiver; stop on failed audit or safety concern per existing procedure. |
| OPS-02 | P0 / Planned | Quadrantids engineering closeout, including pre/post peak windows. | OPS-01; reconcile native conditioned/queued/rejected, writer jobs, archive IDs, CSV, nominal initialized time, host transitions and unknown loss; freeze evidence ZIP/hash and raw inventory; all segments accounted; report no scientific rate unless separately admitted. |
| OPS-03 | P0 / Ready | Preserve Ursids raw observation archive and private artifacts. | Independent physical medium, source SHA-256 manifest, verify destination and trial restore; include interrupted and post-cutoff files, health, config/commit references, private review keys and local TX logs. No deletions/overwrites. Derived ZIP alone insufficient. |
| OPS-04 | P1 / Ready | Reproduce final Ursids closeout and terminal writer checks. | OPS-03; verify final ZIP hash, rerun closeout recipe, reconcile final counts (6732/6646), 195.715 h, exclusions, terminal writer/index acknowledgements against actual raw archives; record any gaps and superseding corrections without rewriting evidence. |
| OPS-05 | P1 / Planned | Recovery, storage and field operating runbook. | Validate restart/clock guard under controlled conditions outside campaign, bounded queues/writer, disk budget, rollback, restored session, telemetry freshness and report workload isolated from acquisition; record actual target-Pi tests. |
| OPS-06 | P1 / Blocked | Preregister next scientifically intended campaign. | SCI-01/03/04 and explicit admission decision as required; document forecast, UTC windows, comparable background, version/config freeze, geometry, exposure policy, local TX log and planned analysis. No post-result tuning. |
| OPS-07 | P2 / Planned | Operate approved observing baseline and annual archive. | OPS-05/06 and ENG-04; monitor storage and gaps, schedule verified backups, produce versioned closeouts; prioritize Perseids if ready, later campaigns only on readiness. |

## Engineering & repository

| ID | Priority / state | Task and output | Acceptance / dependency |
|---|---|---|---|
| ENG-01 | P1 / Ready | Review open PR #29 and adopt plan docs on separate branch. | Verify patch against evidence ZIP and six-hour baseline, green CI, maintainer review; explicit merge approval. Refresh branch HEAD immediately before proposed docs change; no remote action without consent. |
| ENG-02 | P1 / Ready | Consolidate stale doc status and release/branch policy. | Update README, Ursids scaffold, multi-SDR summary and relevant dated AGENTS/validation status; keep historical records. Decide whether master is stable release branch and protect explicitly if so; correct misleading ruleset name/target by approval. Preserve divergent branches, deployment tags and local work; verify ancestors before any cleanup. |
| ENG-03 | P1 / Planned | Qualification of packaged layout and intended-host deployment. | Pinned Python 3.11 Ubuntu/Windows CI and local recorded results, regression fixture, CLI/wheel/assets, no private config/data, full checkout on Pi 4, controlled Airspy baseline and rollback. ARM and CI evidence distinguished. |
| ENG-04 | P1 / Blocked | Prepare explicitly scoped versioned software release and field decision. | ENG-02/03, OPS-05; release notes enumerate experimental/test-only features and known limitations, reproducible artifact/version/tag, tests, installation and rollback. Maintainer approval; scientific RTL admission separate (SCI-03). Do not assign new detector version for docs-only edits. |
| ENG-05 | P2 / Planned | Strengthen checkpoint/remote sync and reports with real restore and load trials. | OPS-03/05; verify immutable hashes, corruption/restart handling, stale state, overlap/retention, resource impact on separate copy. Enable scheduled Pi reports only after target resource gate and approval. |
| ENG-06 | P2 / Blocked | Implement approved scientific admission/reporting path for RTL if justified. | SCI-03 sign-off first, explicit metadata/version and reader tests, historical TEST sessions remain quarantined, no silent pooling, separate rollback and deployment approval. |
| ENG-07 | P3 / Parked | Optional adapters, UI improvements, automatic scheduling, ML classifier, raw-IQ capture. | No implementation without specific scientific or operational question, storage budget and validation plan. Preserve current architecture; raw IQ capture only as separate future experiment. |

## Scientific investigation

| ID | Priority / state | Task and output | Acceptance / dependency |
|---|---|---|---|
| SCI-01 | P1 / Ready after campaign | Frequency stability / calibration near 143 MHz. | Repeat with documented reference traceability/uncertainty, fixed warm-up, timestamps and repeat runs; assess drift, offset, reference stability, possible proportionality; preserve uncorrected axes. No PPM adjustment without approval and new campaign boundary. |
| SCI-02 | P1 / Ready after campaign | RF chain and interference study. | Defined termination/antenna controls, power/gain sweeps with safe RF levels, overload/noise floor and local TX/PTT logs including voice; randomized/repeated or controlled timing, record configuration and uncertainty; no source claim from frequency alone. |
| SCI-03 | P1 / Blocked | RTL continuity/exposure and scientific-admission protocol. | SCI-01/02 + OPS-02; characterize native counter/unknown loss vs application accounting, independent reference if feasible, timing and nominal exposure limitations; specify allowed metrics, thresholds, failure/exclusion policy and signed decision before ENG-06. If insufficient, remain test-only. |
| SCI-04 | P1 / Ready (offline) | Detector operating-characteristic simulation. | Freeze detector revision, seeds and signal/noise scenarios (amplitude/SNR, duration, slopes, offsets, clipping/overlap/interference and noise-only), define match tolerance and count fragmentation/merging; recovery and false candidate rate per valid hour with uncertainties, reproducible scripts/configs. Synthetic results not absolute RF sensitivity. |
| SCI-05 | P1 / Ready (offline) | Independent human blind review with matched non-triggers. | Retire development-informed holdouts; preregister sample/frame-selection, stratify time/band/duration/SNR and include contextual controls; separate central vs context evidence, unknown allowed; two independent reviewers if available, disagreement statistics and design weights, private key. No physical truth from visual agreement. |
| SCI-06 | P2 / Planned | Replay morphology/component development experiments. | OPS-04; reproduce schema 2/3 features and multicomponent graph outputs on closed copies; account quality exclusions, long events, recurring rectangular families, fragmentation, and control windows; publish descriptive measurements without classifier decisions. |
| SCI-07 | P2 / Blocked | Evaluate frozen v0.3 and decide if a new classifier is worthwhile. | SCI-05/06 fresh held-out evaluation; document performance relative to visual compatibility and abstention, uncertainty and reviewer limitations, no tuning/promotion on same holdout; need physical confirmations for any truth claims. |
| SCI-08 | P2 / Blocked | Comparative Airspy vs RTL experiment. | SCI-01/02/03; preferably simultaneous common antenna with characterized splitter/isolation/levels or controlled sequential design with acknowledged limits, separate receiver config/exposure, paired detections, relative noise/offsets and missing events; do not claim absolute sensitivity from own-band contrast. |
| SCI-09 | P2 / Planned | Geometry and illumination study for JM19HN. | Verify source locations/geometry assumptions, distinguish GRAVES intended design from actual illumination history, map bistatic geometry, modeled observable region and radiant projection with explicit assumptions; no inferred trajectory/observed volume without constraints. Feeds PUB-02. |
| SCI-10 | P2 / Blocked | Candidate rate analysis for scientifically admitted campaigns. | OPS-04/06, SCI-04/05 as appropriate; fixed windows and same-version/receiver strata, valid exposure denominators, distinguish flagged exposure, controls and reviewed sample weighting; dependence/overdispersion-aware uncertainty or descriptive-only result. No ZHR, shower membership or significance unless justified. |
| SCI-11 | P3 / Planned | Antenna/polarization experiment and external coincidence. | Separate campaign boundary, baseline X-30 retained; document geometry, RF chain, orientation/antenna performance, use external clock/frequency/matching uncertainty, avoid assuming exact same scattering volume. |

| SCI-12 | P1 / Ready (offline) | Investigate the dominant apparent-frequency population in the Ursids archive. | OPS-04; quantify recurrence, continuous spectral occupancy, temporal distribution, morphology and matched non-trigger windows around the dominant nominal frequency near -367 Hz. Compare receiver drift and local TX evidence where available. Do not infer physical origin from frequency recurrence alone. |

## Publications & collaboration

| ID | Priority / state | Task and output | Acceptance / dependency |
|---|---|---|---|
| PUB-01 | Done (reported submission) | Article I: foundations and project introduction. | Preserve submitted version and image sources, editorial response pending; do not claim publication. |
| PUB-02 | P1 / Ready | Article II: geometry and reference station. | SCI-09; honor Article I promise regarding geometry; accurately distinguish nominal/actual coverage, technical constraints, and measured vs modeled results; technical figures and source checks. |
| PUB-03 | P1 / Planned | Article III: automatic acquisition, DSP and data integrity. | OPS-02/04, ENG-03 as applicable; reproducible architecture example, real measurements with provenance and version labels; no implication of RTL admission. |
| PUB-04 | P2 / Blocked | Article IV: anatomy of a candidate and validation. | SCI-04/05/06 results or clearly labeled exploratory examples; methods and uncertainty, representative ambiguous/transient/RFI and controls; no morphology alone as proof. |
| PUB-05 | P2 / Blocked | Article V: campaigns, conclusions and open science. | OPS-04, SCI-10 as appropriate; quantitative Ursids results, engineering-only Quadrantids unless admitted, unresolved attribution and next work; reproduce tables/figures from frozen artifacts. |
| COL-01 | P2 / Planned | External observer and expert reviewer contact. | Share non-sensitive protocol/example subset after approval; seek independent review and external comparison, not presumed confirmation. Future technical/scientific paper only if evidence warrants. |

## Completed milestone evidence (do not duplicate work)

- 2026-12-21: initial detector baseline and field trials, hotfix 1.1.1; operational limitations remain in records.
- 2026-12-23: experimental 1.2.0-dev deployment and bounded async writer (PR #3).
- 2026-12-24–28: telemetry, checkpoint/sync and clock guard (PR #7, #10–14).
- 2026-12-29: multi-SDR integration and experimental offline features/components (#15–17).
- 2026-12-30: Ursids closeout (#18), bounded RTL testing and RF controls (#19–20), package/refactor (#21–28).
- 2026-12-31: segmented 24-hour engineering pilot completed per open #29. Do not repeat without evidence-driven reason.

## Backlog policy

No task is “done” solely because code was merged. Close with the acceptance artifact and an evidence level: software, bounded operational, measurement/scientific, or deployment. Use blocked state for missing prerequisites. A field incident or preservation risk overrides P2/P3 work. Keep new features on hold until M01/M02 evidence is safe; drafting and offline analyses can proceed concurrently.
