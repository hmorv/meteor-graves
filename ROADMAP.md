# Roadmap

Status snapshot: 2026-12-25. Priorities are provisional; this document is not a
release announcement or a commitment to delivery dates.

| Stage | Status | Exit criterion |
|---|---|---|
| P0 — Preserve campaign observations | Active | Sessions backed up, coverage and interruptions documented; original outputs preserved |
| P1 — Stabilize acquisition | Experimental async field trial active | Regression passes and sustained Raspberry Pi acquisition is documented |
| P2 — Validate scientific performance | Planned | Sensitivity and false-candidate measurements reported with conditions and uncertainty |
| P3 — Reproducible offline analysis | Combined triage and opt-in dashboard prototypes | Versioned derived outputs, provenance and tests; no mutation of live detections |
| P4 — Decouple archive writes if justified | Opt-in detector deployed experimentally; sustained hardware validation pending | Bounded writer and measured benefit without DSP/schema regression |
| P5 — Multi-SDR support | Experimental development | Airspy refactor and RTL test-only recorder integration; finite Pi 3 and Pi 4 functional audits passed; Pi 4 antenna-connected 30-minute and six-hour endurance audits passed; RF calibration, continuity and scientific admission pending |
| P6 — Campaign reporting | Development | Reproducible hourly exposure, classifications, uncertainty and figures |

## P0: Ursids 2026

- Continue acquisition with the established configuration whenever practical.
- Keep backups, retain health records and log every interruption or change.
- Review detected candidates and a preselected sample of non-triggered windows.
- Treat earlier short acquisitions as provisional observations, not proof of
  sustained reliability or detection efficiency.

## P1: Operational reliability

- Recorded: detector 1.1.1 hotfix (commit `5de0b38`) passed 26/26 ARM64
  software tests and was deployed on the reference Pi on 21 December 2026
  at 19:47:50 UTC; effective queue capacity 512 blocks.
- Verify sustained acquisition with the larger queue using campaign health
  records and controlled tests; do not infer stability from deployment alone.
- Measure queue occupancy, NPZ write latency, storage, temperature and
  shutdown/loss accounting in controlled tests.
- Validate a restart and clean shutdown without overwriting sessions.
- A bounded, opt-in systemd clock synchronization guard is implemented
  with deterministic tests; see [clock sync guard](docs/clock-sync-guard.md).
  Target-Pi startup validation is pending. Document the 28 December power
  interruption separately; offline UTC reconstruction, orphan recovery and
  telemetry warnings remain separate work.

- Seven closed 1.1.1 sessions associate queue overflow with long synchronous
  NPZ writes; deterministic callback/queue stall baseline added. See
  [acquisition stall audit](docs/acquisition-stall-audit-20261223.md).
  Stage timing and bounded writer integration are implemented. After eight
  reported overflow restarts, the maintainer authorized the experimental
  1.2.0-dev field trial on 23 December. See the
  [deployment record](docs/async-deployment-20261223.md). Collect 12/24/72 h
  evidence before considering release; do not infer stability from startup.

## P2: Scientific verification

- Establish a reliable frequency reference and measure receiver gain stability
  and overload behavior at VHF.
- Extend synthetic tests across seeds, echo durations, amplitudes, Doppler
  slopes and interfering signals; characterize performance as a function of
  those injected conditions.
- Review real candidates and non-detections without asserting ground truth
  where it is unavailable.

## P3: Offline analysis

- Experimental [multicomponent support analysis](docs/offline-multicomponent-analysis.md)
  retains disconnected simultaneous spectral regions and unresolved
  graph branches within original candidates without source labels.
  Review real development cases and small/noisy regions before proposing
  any decision layer; separate physical evidence and independent
  validation are required.

- Experimental continuous-spectrum morphology feature extraction (phases 1a,
  1b and 2b) measures context persistence, multiband structure, local contrast,
  time-linked ridge support, signed slopes and intensity-envelope descriptors
  on stable closed copies; [method and validation gates](docs/continuous-morphology-features.md).
  Keep v0.3 frozen. The new measurements are provisional, not source labels.
  Replay the same frozen Ursids development sample to verify preservation
  of schema 2 measurements, explicit long-event admission and fragment
  diagnostics before proposing any separate decision layer. A new, independently reviewed holdout is required for any
  later rule evaluation.

- Independent v0.2.0 comparison is available on stable closed copies:
  additional short/decaying transient hints and frequency recurrence
  diagnostics. Preserve the v0.1 baseline; evaluate on the development sample
  and a separate preselected held-out sample before changing classification
  policy. The 100-candidate AI-assisted blind comparison is now recorded in
  [held-out validation](docs/classifier-heldout-validation.md); expert
  validation remains pending. Retire these sessions from future independent
  evaluation if their results inform new rules. A separate spectral diagnostic
  now measures individual cleanliness gates and contiguous local component
  width versus total strong-bin occupancy. Run it on desktop closed copies
  and investigate the results. Experimental v0.3.0 now implements only the
  width-gate refinement selected in the
  [blinded development review](docs/classifier-v03-development-review-run01.md).
  Its rule replay on saved diagnostics reproduces the 17 projected promotions.
  The maintainer completed full source replay; see [replay run 01](docs/classifier-v03-replay-run01.md).
  Freeze the version before a new independent holdout; do not tune further
  on these three sessions.
  An opt-in dashboard comparison view for v0.1/v0.2/v0.3 is available on stable copies;
  validate its behavior independently of acquisition and keep its paired
  counts distinct from manual review and scientific rates.

- Experimental event-only [morphology suggestions](docs/offline-classification.md)
  are available for closed copies; validate on independent reviewed samples before
  integrating into reporting. A separate continuous-context prototype now records
  persistent/drifting hints and nearby candidate links; robust aircraft association
  and scientific validation remain planned.
- An independent combination tool now joins completed event and context runs
  with provenance checks and conservative, explainable rules. Opt-in
  dashboard integration now displays independently verified combined outputs
  without changing scientific totals or manual labels. Reference samples and
  independent evaluation remain planned.

- Define a derived-run manifest with detector version, source session,
  archived input hashes, algorithm parameters and output schema version.
- Assess what can be reconstructed from quantized spectra; do not imply that
  raw IQ or the original per-bin baseline can always be recovered.
- Implement reviewable, independent offline redetection only after tests
  establish its applicable limits.

## P4–P5: Architecture proposals

See [archive writer proposal](docs/archive-writer-architecture.md) and
[multi-SDR architecture](docs/multi-sdr-architecture.md).
Preserve the Airspy baseline before introducing another receiver or sample
conditioning stage. A [deterministic stall comparison](docs/archive-stress.md)
now exercises both publication modes under virtual arrivals and compares
completed outputs to a no-stall reference. The separate
[wall-clock paced stress harness](docs/archive-stress-realtime.md) now adds
independent paced arrivals, controls and resource measurements. The
maintainer reproduced the planned desktop matrix in Windows runs 02/03
(1/10 s quiet, 30/60 s quiet and busy); all comparison gates passed,
including explicit archive-capacity stops. Short ARM64 simulation and paced
quiet-profile tests passed as reported by the maintainer; extended ARM64
stress, actual storage fault recovery and sustained operational qualification
remain pending.

## P6: Reporting and external comparison

- Review the development status and daily report tools, including incomplete
  sessions, source compatibility and archived-data performance. Independent
  testing on two detector 1.0.0 observation copies is reported in
  [offline reporting](docs/offline-reporting.md). The maintainer reports that
  the previous interactive reports were also tested on Raspberry Pi using two
  historical sessions; the new mobile presentation still needs Pi validation.
- Review the standalone interactive HTML dashboard and its separation of
  filtered candidate counts from unfiltered exposure and rates.
- Review opt-in packaged spectrograms, independent review drafts and restricted
  local report access before any deployment or scheduled report generation.
- Review the development updater's locked, staged snapshots, conservative image
  invalidation and read-only status JSON. Example units are not installed.
  Validate CPU, storage, rollover and failure recovery independently before
  concurrent reporting on the campaign Pi.
- Review bounded snapshot retention, separately archived history, total storage
  and per-run budgets, best-effort detector reserve checks and historical
  revisions before any deployment.
- Phase 1 [observation checkpoints](docs/observation-checkpoints.md):
  experimental desktop-only, single-session acknowledgement-prefix copies,
  verification and conservative partial daily reports. Phase 2
  [incremental desktop store](docs/incremental-observation-sync.md):
  single-source deduplicated objects, preserved cut history and independent
  export. Phase 3 [remote observation sync](docs/remote-observation-sync.md)
  implements a read-only SSH helper and paced desktop pull; real SSH and
  resource validation remain pending. Retention, multi-session assembly
  and scientific cutoff policy remain separate planned tasks.
- Experimental independent [station telemetry](docs/live-telemetry.md) is
  implemented with bounded health reads, a separate sample and stale/unknown
  states. Validate load and a one-shot deployment on the target Pi before
  scheduling; this does not bind process identity to a session or make a
  consistent scientific input snapshot.
- Campaign reporting now admits cleanly closed 1.2.0-dev copies with explicit
  async publication/index conservation checks, separate version strata and
  no silent pooling. Validate on real closed copies after the current field
  trial; no new classification rules.
- Daily dashboard admission of cleanly closed 1.2.0-dev classifier runs and
  recorded writer diagnostics are implemented. Validate with real closed
  field copies and stage a separate web deployment before promotion. No
  live writer backlog telemetry or automated classifier scheduling.
- Prepare a reproducible Ursids report and plan a separate Quadrantids campaign.
- Include equivalent UTC windows, valid exposure, flagged and reviewed counts,
  representative positive and contaminated spectra and explicit limitations.
- Seek comparable external station observations without assuming exact
  coincidence or identical observed volumes.

Do not deploy a new algorithm simply to meet a campaign date. Release gates
are described in [validation](docs/validation.md).

## 25 December checkpoint priorities

See [interim checkpoint](docs/ursids-campaign-checkpoint-20261225.md).
The following work is proposed for review; existing release gates remain.

| Work item | Priority | Exit criterion |
|---|---|---|
| MG-A01 Record checkpoint | P0 | Dated evidence; separate cuts; no scientific changes |
| MG-A02 Preserve inputs | P0 | Verified closed-session archive hashes and UTC/quality/exclusion register |
| MG-A03 Async field qualification | P0 | Observed 72 h checkpoint, eventual clean terminal accounting and file reconciliation; no forced stop |
| MG-A04 Frozen closed-copy replay | P1 | 1.1.1 and admitted 1.2.0-dev separate strata; reconcile counts and manifests |
| MG-A05 Exposure/provenance audit | P1 | NPZ intervals vs metadata estimates; report dependency hashes; boundary, missing and overlap tests |
| MG-A06 Independent human review | P1 | Preselected stratified candidates and non-triggers; blinded review, weights, uncertainty and agreement |
| MG-A07 Dominant frequency study | P1 | Continuous context, recurrence and non-trigger occupancy across comparable windows/classes |
| MG-A08 RF and synthetic validation | P2 | Isolated calibrated reference, sensitivity/false candidate grid, storage fault checks |
| MG-A09 Campaign interpretation | P2 | Matched UTC windows by version, veto-consistent numerator/denominator, uncertainty and source limits |
| MG-A10 Desktop performance and reporting gates | P2 | Long-copy benchmark, pinned tests and browser validation, separate Pi load test and consistent snapshot design |
| MG-A11 Multi-SDR / detector algorithm work | P3 | Airspy baseline and campaign gates complete before new scientific behavior |

No new viewer or replacement classifier is required. Keep v0.3 frozen and
use existing offline tools. The previous development and independent review
sets and the 25 December exploratory clips must not serve as fresh holdouts
for any future rule informed by them. Generalize the blind-package generator
in a separate tool without changing the historical frozen run.

## Repository maintenance (planned)

- Review stale local and remote feature/fix/docs branches periodically.
  Before deleting any, fetch and prune remote-tracking refs, check merged
  PRs and ancestry against the intended integration branch (including
  squash/rebase cases), and confirm there are no unique changes, active
  reviews, release/revert recovery dependencies or deployed revisions
  requiring retention. Preserve master, develop, release tags and any
  operational references. Review candidates with the maintainer, then
  delete only explicitly approved obsolete local and remote branches;
  do not force-delete or run automatic bulk deletion.