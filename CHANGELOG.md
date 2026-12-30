# Changelog

## Unreleased

- Complete the repository layout with shared station log formatting in
  `meteor_graves/`, a compact architecture map and optional local wheel
  packaging. Preserve all legacy CLI/import paths, the unchanged recorder
  entry point, standalone clock guard, frozen classifier sources and
  scientific regression fixtures. Include the reporting HTML asset but no
  station-local configuration or observation data in the wheel. No detector
  version, scientific settings, data format, service or field deployment
  changes; no release or publication.

- Move verified observation checkpoints, the incremental desktop store and
  the read-only SSH stdio helper/client into `meteor_graves/synchronization/`.
  Preserve legacy imports and CLI exit codes, standard-library-only execution
  and direct absolute-path invocation of the complete checkout. Only the
  direct-execution import bootstrap changes in the implementations.
  No checkpoint/store schema, payload verification, SSH protocol, acquisition,
  scientific admission or field deployment changes.

- Move reports, review, snapshot publication, read-only report serving and
  the test-session admission helper into `meteor_graves/reporting/`; move
  observation status and bounded station telemetry into
  `meteor_graves/monitoring/`. Keep implementation bytes and the live HTML
  asset unchanged, together with the existing CLI/import compatibility
  paths, scientific and presentation provenance, spectrogram cache keys,
  URLs and schemas. No acquisition, classifier, service or field deployment
  changes.

- Move the experimental offline classifier chain, spectral diagnostics,
  morphology features and components, independent review preparation, and
  shared observation helpers into `meteor_graves/analysis/` byte for byte.
  Retain legacy root CLI entry points and module aliases. Resolve campaign
  and daily-report provenance against the imported implementation files,
  preserving all frozen classifier hashes and manifest keys. No scientific
  rule, measurement, data schema, acquisition or station deployment changes.

- Move the bounded archive writer, asynchronous archive coordinator and
  archive timing implementation into `meteor_graves/storage/`. Preserve
  the three legacy import names as aliases of the same module objects,
  including writer exceptions and diagnostic mock targets. Keep the
  existing stress-manifest keys and hash the actual implementations.
  No detector, queue semantics, archive publication, scientific schema,
  configuration or station deployment changes.

- Move receiver contracts, the Airspy and RTL-SDR adapters, and RTL IQ
  conditioning into `meteor_graves/acquisition/`. Keep the five legacy
  module names as compatibility aliases of the same implementations.
  Preserve detector source, regression fixtures, filtering coefficients,
  acquisition behavior, scientific admission, output schemas and station
  configuration. No field deployment.

- Move six engineering diagnostics and validation implementations into
  `tools/`. Preserve the legacy root scripts and import paths as temporary
  compatibility entry points and use module execution in current examples.
  Keep stress harness provenance keys stable and hash the moved
  implementations rather than the entry points. No detector, classifier,
  scientific admission, data schema or station deployment changes.

- Reorganize software tests into the `tests/` package, preserving discovery,
  test cases and the detector 1.0.0 regression fixtures. Update focused
  unittest commands and test-local imports and paths. No runtime, scientific
  algorithm, output schema, configuration or field deployment changes.

- Add a separate, explicitly opted-in asynchronous RTL endurance test
  of up to six hours (initially 30 minutes), preserving the ordinary 60-second limit and
  scientific exclusion. Record monotonic duration-limit evidence and
  audit nominal duration plausibility, queue/writer and timing diagnostics.
  No DSP, RF settings, classifier or field service changes. Record the
  reported Pi 4 short tests and successful antenna-connected 30-minute
  endurance audit. Preserve compatibility with the earlier 1800-second
  limit in saved metadata. Record successful reported six-hour Pi 4
  endurance audit and sampled host telemetry; RF calibration, continuity
  and scientific admission remain pending.

- Add independent offline multicomponent support-region measurements
  (version 0.1.0, schema 1), with full-band contiguous runs, bounded
  consecutive-frame graphs retaining unresolved branches, separately
  reported coexisting regions, one-frame accounting and unchanged
  phase 2b quality-gate provenance. No source identification, event
  rejection, live acquisition or classifier changes.

- Extend experimental continuous-spectrum morphology measurements (phase 2b,
  feature version 0.3.0, schema 3). Explicitly opt in to measuring original
  `review_long` events under the unchanged data-quality gates. Append seed,
  failed-link and unambiguous-fragment diagnostics without resolving branches
  or changing previously published schema 2 measurements. No acquisition or
  classifier changes.

- Extend experimental continuous-spectrum morphology measurements (phase 1b,
  feature version 0.2.0, schema 2) with anchored, consecutive-frame contrast
  ridges, explicit ambiguous/unsupported links, signed robust slopes,
  early/late trajectory and intensity-envelope descriptors. Keep phase 1a
  measurement definitions, input quality gates, and all frozen classifier
  decisions unchanged. Real-data validation and classification remain pending.

- Add an experimental, independent continuous-spectrum morphology feature
  extractor on stable closed copies: separate pre/post coverage, shared
  persistent-band and multiband measurements, conservative per-bin context
  contrast, and local intensity descriptors. Include selected-candidate mode,
  hashed source inventory and synthetic tests. No classification, acquisition,
  manual-review or report changes; real-data validation remains pending.
- Document both reported ARMhf Pi 3 integrated Blog V4 trials: the
  16-block queue overflow and 32-block finite test/audit success with
  insufficient sustained throughput margin. Preserve test-only scientific
  exclusion; plan separate bounded Raspberry Pi 4 qualification. Evidence
  and documentation only; no code, configuration or field deployment change.

- Integrate the RTL-SDR transport and conditioning into the existing
  detector under an explicit finite test-only opt-in. Preserve Airspy
  defaults and FFT/candidate processing. Record unknown controller loss as
  null, native queue/sample conservation separately, and nominal FIR
  sample-center timestamps. Mark test sessions with a distinct version,
  suffix and admission flag; exclude them from scientific reports,
  status and review. Add a read-only integrity audit, configuration
  example, end-to-end fake-native tests and reported Phase 3 hardware
  evidence. No field deployment, sustained qualification or scientific
  admission changes.

- Add an experimental native RTL-SDR receiver transport and finite live
  diagnostic, with explicit library/serial selection, driver readback,
  bounded raw callback queue, condition-and-account consumer, and guarded
  async cancellation/close. Unknown controller loss remains explicitly
  unsupported. Add simulated-driver and lifecycle tests, and record the
  ARMhf Phase 2 capture replay evidence. No detector/recorder integration,
  observation schema change, actual live backend qualification or deployment.

- Add standalone experimental RTL-SDR IQ conditioning and read-only capture
  replay: fixed-coefficient anti-alias FIR, continuous 1.152 MS/s to 192 kS/s
  decimation, explicit full-support transient and sample-center accounting,
  coefficient provenance, and hardware-independent tests. No receiver
  integration, source-selection CLI, scientific detector changes or
  deployment yet.

- Begin the experimental multi-SDR refactor: extract the shared bounded IQ
  queue and acquisition errors, move native Airspy bindings into a receiver
  adapter, and define the existing callback block and receiver interface.
  Preserve the Airspy default, session source metadata, timestamp policy,
  regression reference, and scientific processing. No RTL-SDR backend,
  modified loss policy, hardware qualification or deployment yet.

- Add an optional systemd pre-start synchronization guard, with bounded
  monotonic polling of `NTPSynchronized`, fail-closed behavior, a reversible
  drop-in, hardware-free tests and deployment instructions. Include it in
  the recommended automatic installation. Record the 28 December 2026
  power-loss and clock-discontinuity evidence. No detector, scientific
  settings, observation schema or field deployment change.

- Add opt-in independent station telemetry: bounded latest-session metadata
  and health-tail reads, systemd and hardware observations, atomic JSON and
  a restricted LAN monitor with explicit stale/unavailable states. Include
  example sampler units (not installed). No detector, scientific report
  schema, or classifier changes; no field scheduling or deployment.

- Add an experimental desktop acknowledgement-prefix checkpoint for one
  open 1.2.0-dev async session: exact selected bytes, SHA-256 manifest,
  NPZ CRC checks, source rechecks and staged publication. Daily reports
  explicitly withhold affected rates. No detector, frozen classifier,
  incremental transfer or field scheduling changes.

- Add a desktop-only incremental store for one open async session:
  append-only source prefix checks, SHA-256 addressed NPZ objects, staged
  per-cut manifests, a guarded current pointer, explicit full verification
  and independent phase-1 export. Reuse unchanged archive identities
  without rereading their source payloads. No remote transport, retention,
  field scheduling, detector or classifier change.

- Add opt-in SSH stdio transport for the incremental desktop store:
  fixed acknowledgement capture, paced archive reads, per-file transfer
  digest/CRC checks, final remote source recheck and successful helper
  exit before commit. Hardware-free protocol tests; real SSH and Pi
  resource validation pending. No new daemon or acquisition changes.

- Ignore the updater-owned .runtime directory when indexing report packages,
  preventing a spurious invalid-date warning during snapshot and historical
  revision generation. Preserve warnings for other malformed packages.

- Admit explicitly selected classifier runs for cleanly closed experimental
  1.2.0-dev copies in the daily HTML dashboard, reusing campaign admission
  and source-inventory checks. Display recorded writer configuration and
  terminal accounting in session health and status, without inferring live
  backlog or clean closure. Keep scientific counts and CSV schemas unchanged;
  no detector, scheduler or field deployment change.

- Extend the offline campaign report to cleanly closed experimental 1.2.0-dev
  observations. Require async terminal publication/index conservation, exclude
  failed or incomplete sessions, and split mixed-version runs into separately
  normalized strata (manifest schema 2). Expand detector-version admission
  in three classifier entry points and pin the new exact hashes; scientific
  rules remain unchanged. No acquisition, scheduler or daily dashboard change.

- Record the ARM64 software and paced synthetic checks and the authorized
  experimental 1.2.0-dev field deployment of 23 December 2026, including
  maintenance boundaries, initial archive evidence, rollback and pending
  qualification. Documentation only; no detector or classifier changes.

- Correct paced stress harness clock and deadline waiting after the Windows
  timing run showed coarse quantization. Use the monotonic performance
  counter and bounded sleeps, record clock diagnostics in schema 2, and
  retain the original timing-quality limits. No acquisition changes.

- Add a hardware-free wall-clock paced synthetic IQ stress harness with
  separate producer/consumer, injected real waits, paired paced controls,
  fast science references, scheduling quality gates and CPU/queue/RSS
  diagnostics. No detector changes or hardware qualification.

- Add an isolated deterministic synthetic IQ stall comparison for sync and
  async publication, with 1–60 second virtual arrival schedules, quiet/busy
  profiles, bounded rejection checks, reference equality and JSON/CSV outputs.
  No detector changes or real-time or hardware qualification.

- Integrate the bounded writer through an opt-in experimental detector 1.2.0-dev
  mode. Preserve science output and order NPZ publication before bounded CSV/
  health acknowledgements; expose failure and shutdown accounting. Default
  synchronous 1.1.1 behavior retained. No release or campaign deployment.

- Add a standalone bounded FIFO archive writer with owned array payloads,
  no-replace NPZ publication, fail-stop accounting and drain/timeout behavior.
  Add deterministic tests for capacity, publication and failure paths.
  No detector integration, release or deployment.

- Add opt-in development archive timing for the synchronous detector, including
  monotonic per-attempt stage intervals, nested buffered file API timing,
  boundary queue snapshots and actual callback failure timing. Separate
  diagnostic sidecar and tests for science-output equivalence and failures;
  no asynchronous writer, release or deployment.

- Add a read-only acquisition stall diagnostic and deterministic baseline tests
  for synchronous event and spectral NPZ writes. Document seven field overflow
  associations and remaining causal uncertainty. No detector changes.

- Add an opt-in offline multi-session campaign report using explicit closed
  detector 1.1.1 copies and the frozen v0.3 classifier chain. Verify
  archive inventories and timing/validity against health metadata, reject
  overlapping or incompatible sessions, and export UTC hourly/daily
  candidate suggestions, coverage, provenance and a plot. No detector,
  manual-label or scheduler changes.

- Add opt-in v0.3 comparison to the daily HTML dashboard. Require matching
  verified v0.1 and v0.2 runs; validate whole-session frozen rows, hashes,
  diagnostic evidence and counts. Show three-version paired daily counts,
  v0.3 filters, transition and width evidence without changing manual
  classifications, scientific outputs, scheduler or acquisition.
- Record the maintainer's full v0.3 development source replay (936 candidates,
  exactly 17 projected promotions). Independent scientific evaluation pending.

- Add independent experimental v0.3.0 width-only comparative refinement.
  Replay frozen v0.2 and regenerate spectral diagnostics from source; allow
  additional promotions only when the local contiguous component median is
  at most five bins and every other frozen gate passes. Keep prior suggestions,
  provenance and manual decisions separate. The saved 936-row development
  diagnostic replay yields 17 additional suggestions; full source replay
  and independent field evaluation remain pending. No acquisition changes.

- Add a separate experimental spectral diagnostic for frozen v0.2 runs.
  Verify provenance and replay decisions, expose individual cleanliness and
  promotion gates, and measure contiguous local strong-bin components versus
  dispersed strong bins. No new classifier suggestions, detector settings or
  scientific outputs are produced.

- Record the frozen v0.2.0 held-out candidate comparison (936 candidates,
  100 stratified blind AI-assisted visual reviews), design-weighted
  descriptive results and proposed v0.3 width-gate diagnostics. No code,
  thresholds, scientific counts or deployed services changed.

- Add opt-in v0.1/v0.2 paired comparison to the daily HTML dashboard.
  Verify matching combined runs, source and artifact hashes, whole-session
  identities and counts, version/policy, exported rule evidence and frequency
  recurrence. Show daily paired counts, changed/unchanged/not-compared
  filters, separate labels, evidence and provenance without modifying
  scientific JSON/CSV outputs, manual decisions or the frozen classifiers.
  Scheduled reporting and acquisition remain unchanged.

- Add independent v0.2.0 offline comparative refinement of v0.1 candidate
  triage: strong localized very-short and decaying transient hints,
  descriptive amplitude, Doppler and frequency recurrence diagnostics,
  verified upstream/archive provenance and side-by-side results. Preserve
  v0.1 executables, original reports and manual decisions. Experimental;
  development-set and held-out candidate comparisons recorded; independent
  expert/scientific evaluation pending.

- Opt-in combined classifier suggestions in the offline daily HTML dashboard:
  verified run/source identity and checksums, separate per-category counts,
  filters, conflict flags, viewer reasoning and provenance. Distinguish
  unanalyzed candidates from unknown suggestions. Add a draft-aware pending
  review queue and next-pending viewer navigation. Scientific JSON/CSV,
  manual labels, exposure/rates and scheduled reporting are unchanged.

- Add independent offline combination of event morphology and continuous
  context suggestions. Verify matching source and derived-run checksums,
  schemas, settings and candidate identities; preserve both suggestions and
  explicit decision reasons. Insufficient or conflicting evidence stays
  unknown. All candidates still require review; no detector, manual review,
  reporting or campaign-statistics changes.

- Add independent experimental continuous-spectrum context analysis for closed
  session copies: persistence and drift hints, coverage, nearby candidate
  links, and a separate CSV with an archive provenance manifest. No event
  merging, manual classification, detector or reporting changes.

- Add experimental offline morphology suggestions from event NPZ copies,
  with independent feature CSV and versioned provenance manifest. Suggestions
  are not manual decisions or validated meteor classifications; acquisition,
  reporting schemas and campaign statistics are unchanged.

- Add a configurable total report storage budget including abandoned staging,
  independent of the per-run work budget; default to a 3072 MiB safety margin
  and a one-hour snapshot grace period. Add explicit historical report revisions
  for late closed-session copies without replacing existing reports.
- Bound report snapshot retention with an open-page grace period, archive older
  daily packages once, check an explicitly supplied detector reserve and report
  work budget, and distinguish copied-session, report-generation and unchecked
  live status. Old HTTP pages can discover a newer snapshot without discarding
  drafts. Storage checks are best-effort; active-session snapshots and Pi
  resource safety remain unvalidated.
- Add locked staged report snapshots, atomic snapshot selection, UTC rollover
  checks, a status JSON snapshot and non-installed 15-minute systemd examples.
  Add provenance-checked incremental PNG reuse and browser-tab draft recovery.
  Publication and reporting load have not been validated on the campaign Pi.
- Improve the standalone dashboard for mobile and desktop, including responsive
  charts, candidate cards, compact durations and clearer review draft save state.
  Scientific calculations, JSON v2 and scientific CSV formats are unchanged.
- The maintainer reports testing the previous interactive reporting implementation
  on Raspberry Pi on 21 December 2026 using two historical detector 1.0.0
  sessions. The new mobile presentation and concurrent automated reporting load
  remain unvalidated on Raspberry Pi; sustained detector 1.1.1 validation remains
  pending.
- Add opt-in candidate spectrogram packaging, a keyboard-accessible viewer,
  separate CSV review drafts with conflict checks, and a static report index.
  Add a temporary read-only local HTTP server restricted to report files.
  These tools remain development software.
- Add a standalone interactive daily HTML presentation with report-wide
  coverage, filtered event charts and candidate explorer, light/dark themes,
  optional packaged spectrogram viewing and static no-JavaScript tables.
  The existing JSON schema, CSV outputs, exposure and rate calculations remain
  unchanged. Browser presentation is development software, not field-validated.
- Add read-only observation status and UTC daily reporting tools. Reports
  union archived frame-centred exposure, disclose missing or incompatible
  data, withhold ambiguous rates, preserve manual classifications, and
  separate raw candidates from reviewed probable echoes.
- Add reporting tests and document the reporting method and limitations.
  Independent review reported successful offline analysis of two real
  detector 1.0.0 session copies and verified 108 original files unchanged.
  This independent review did not establish sustained detector 1.1.1 validation.
- Preserve incomplete sessions when health/metadata indicate they may affect
  the day, and withhold affected rates. Compare receiver-source metadata and
  distinguish unknown compatibility from matching recorded settings.
- Avoid unnecessary historical archive reads using consistent detector health
  records, with a fallback when timing information is ambiguous. The report
  JSON schema version is now 2 and hourly CSV includes compatibility status.

## 1.1.1 (deployed hotfix; not formally released)

- The maintainer reports 26/26 software tests passing on the reference
  Raspberry Pi (ARM64) at commit `5de0b38` on 21 December 2026. Production
  restarted at 19:47:50 UTC via a systemd override; the new session metadata
  confirmed detector 1.1.1, effective queue capacity 512 blocks, Airspy library
  1.6.8 and firmware R6.0.0-CD. This records deployment, not sustained
  operational or scientific validation. See the campaign intervention log.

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
  detector 1.1.0 queue measurements and the subsequently deployed detector 1.1.1
  hotfix. Sustained validation remains pending.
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
  acquisition stability, and sustained detector 1.1.1 field behavior remain unvalidated.
- Archived spectra are quantized and do not contain raw IQ; offline redetection
  and algorithm changes require separately versioned outputs and validation.
- Concurrent `manual_review.csv` read-modify-replace operations are not locked.
