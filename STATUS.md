# Meteor GRAVES — Status and repository audit

**Snapshot date:** 2027-01-01 (read-only audit)\
**Audited upstream:** [hmorv/meteor-graves](https://github.com/hmorv/meteor-graves)\
**Pinned development revision:** [c08a598681dde3cf8e6b097d7fcc060290f6d2b2](https://github.com/hmorv/meteor-graves/commit/c08a598681dde3cf8e6b097d7fcc060290f6d2b2)

Evidence levels: **Git-verified** = directly examined remote refs, metadata, file contents or CI results; **documented** = reported evidence in versioned records (original datasets not independently re-audited here); **operator context** = conversation/terminal excerpt, not a live station check; **proposed** = not yet approved or executed.

## Executive status

The Ursids field campaign is **closed**, with an auditable derived closeout report; physical attribution and full raw-data conservation are not established. The architecture refactor is integrated. The RTL-SDR Blog V4 has passed bounded Pi 4 engineering validation, including a segmented 24-hour pilot reported in an open documentation-only PR. Scientific admission remains false. The current Quadrantids activity is a segmented engineering observation, not an admitted scientific meteor-rate campaign.

## 1. GitHub repository

| Item | Verified state |
|---|---|
| Visibility / license | Public, MIT |
| Default branch | `develop` at pinned revision above, merge of PR #28 (30 Dec) |
| `master` | `66fbe08fa27b29ea3fa6e2d6a23a14e6ad0c5945` (PR #8, revert of mistaken PR #6) |
| Divergence | develop 51 commits ahead / 3 behind master; histories diverged, not a simple fast-forward |
| Branches | 32 remote branches (two principal, 30 topic); ancestry inventory below |
| Pull requests | 29 total: #1–28 merged, #29 open; no closed-unmerged PR in returned list |
| GitHub Releases | None returned by releases API; three annotated deployment tags, not releases |
| CI | [Run 52806858527](https://github.com/hmorv/meteor-graves/actions/runs/52806858527), at develop HEAD: Ubuntu and Windows software tests succeeded. Ten latest listed develop runs succeeded. No independent execution or raw test count claimed. |
| PR #29 | [Open](https://github.com/hmorv/meteor-graves/pull/29), head `8d99b42bc58e40a81f16cb2cfe3b2b9020506af3`, one commit ahead, only `docs/rtl-recorder-test.md` changed. Two head workflow runs succeeded ([one run](https://github.com/hmorv/meteor-graves/actions/runs/53003588261)). Merge not performed. |
| Branch protection | develop protected, master not marked protected by branch API. Active ruleset [30147499](https://github.com/hmorv/meteor-graves/rules/30147499), named “Protect master”, targets `~DEFAULT_BRANCH` (now develop); requires PR, resolved review threads, strict Ubuntu/Windows checks, prevents deletion/non-fast-forward; 0 required approving reviews. Confirm intended master protection and release policy before promotion. |

### Deployment tags (annotated; dereferenced targets)

| Tag | Commit target | Meaning |
|---|---|---|
| `deployment/detector-1.2.0-dev-20261223` | `5eb4470d950ec9a926567f55e41ee71683123c3d` | Experimental async detector field deployment |
| `deployment/interactive-tools-3226189` | `32261899987c595d123ecceafda278fb2940d494` | Interactive reporting tools |
| `deployment/web-live-telemetry-20261224` | `f0ada7c1466286314b148f936871be561b123ec4` | Dashboard with independent telemetry |

No version-release tag was returned. Local version headings or historical detector 1.0.0, 1.1.0, 1.1.1 and 1.2.0-dev identifiers are not proof of GitHub release publication. The development package metadata in [pyproject.toml](https://github.com/hmorv/meteor-graves/blob/c08a598681dde3cf8e6b097d7fcc060290f6d2b2/pyproject.toml) is `1.3.0.dev0`, explicitly not a detector version, deployment or release.

### Branch inventory

Each topic head was compared to the pinned develop commit using GitHub compare. “Behind” means its commits are in develop's ancestry, not that every feature is scientifically qualified. Keep the two divergent histories and open branch; even ancestor-only branches should be deleted only after review of local usage and deployment provenance.

Remote count: **32**; topic branches: **30**.

| Branch | Head SHA (short) | Ahead / behind develop | Disposition (proposed) |
|---|---|---:|---|
| `develop` | `c08a598681dd` | 0 / 0 | Keep; integration |
| `docs/remote-sync-validation-20261226` | `2148cf2dae56` | 0 / 41 | Review archive/delete only after approval |
| `docs/rtl-24h-pilot-validation` | `8d99b42bc58e` | 1 / 0 | Keep; open PR #29 |
| `docs/rtl-rf-validation` | `c9b2cc798eae` | 0 / 17 | Review archive/delete only after approval |
| `docs/ursids-campaign-closeout` | `db961e1ed708` | 0 / 23 | Review archive/delete only after approval |
| `docs/ursids-checkpoint-20261225` | `668f0d1a89d6` | 0 / 49 | Review archive/delete only after approval |
| `feature/async-archive-writer` | `ea4cef184126` | 0 / 57 | Review archive/delete only after approval |
| `feature/dashboard-async-compatibility` | `f29d04bdbf38` | 0 / 55 | Review archive/delete only after approval |
| `feature/incremental-observation-sync` | `7faeeb7cbda4` | 0 / 45 | Review archive/delete only after approval |
| `feature/interactive-reports` | `32261899987c` | 0 / 87 | Review archive/delete only after approval |
| `feature/live-telemetry` | `eb4e3611065e` | 0 / 51 | Review archive/delete only after approval |
| `feature/multi-sdr-acquisition` | `4dc2d661df43` | 0 / 35 | Review archive/delete only after approval |
| `feature/observation-checkpoints` | `e9e73189e797` | 0 / 47 | Review archive/delete only after approval |
| `feature/observation-dashboard` | `27e631b0f14e` | 0 / 84 | Review archive/delete only after approval |
| `feature/offline-classifier` | `f0024e7fcb24` | 0 / 68 | Review archive/delete only after approval |
| `feature/offline-morphology-features` | `eb6e39738f7a` | 0 / 29 | Review archive/delete only after approval |
| `feature/offline-multicomponent-analysis` | `021f3e87d3c2` | 0 / 26 | Review archive/delete only after approval |
| `feature/offline-observation-reports` | `e6323d1a2575` | 0 / 88 | Review archive/delete only after approval |
| `feature/remote-observation-sync` | `434508c88c74` | 0 / 43 | Review archive/delete only after approval |
| `feature/rtl-sdr-endurance-validation` | `544616dfe7ff` | 0 / 19 | Review archive/delete only after approval |
| `fix/report-runtime-index` | `1ab8a78c1d58` | 0 / 53 | Review archive/delete only after approval |
| `fix/require-synchronized-clock` | `122247fc2f09` | 0 / 37 | Review archive/delete only after approval |
| `fix/revert-accidental-master-merge` | `ef8952dc52ab` | 2 / 51 | Keep; divergent history |
| `master` | `66fbe08fa27b` | 3 / 51 | Keep; decide role |
| `refactor/acquisition-layout` | `6cf4e6716314` | 0 / 11 | Review archive/delete only after approval |
| `refactor/analysis-layout` | `2c8108c46d6b` | 0 / 7 | Review archive/delete only after approval |
| `refactor/final-layout` | `cb28397e5281` | 0 / 1 | Review archive/delete only after approval |
| `refactor/reporting-layout` | `5312234ed4a4` | 0 / 5 | Review archive/delete only after approval |
| `refactor/storage-layout` | `9f43b3becf83` | 0 / 9 | Review archive/delete only after approval |
| `refactor/synchronization-layout` | `a11594c139eb` | 0 / 3 | Review archive/delete only after approval |
| `refactor/test-layout` | `83720f2051f5` | 0 / 15 | Review archive/delete only after approval |
| `refactor/tool-layout` | `9611fe85a301` | 0 / 13 | Review archive/delete only after approval |

### Pull request inventory

| PR | Title | Target | State / merge date (UTC) |
|---|---|---|---|
| [#1](https://github.com/hmorv/meteor-graves/pull/1) | Feature/observation dashboard | `master` | Merged 2026-12-22 |
| [#2](https://github.com/hmorv/meteor-graves/pull/2) | Feature/offline classifier | `master` | Merged 2026-12-23 |
| [#3](https://github.com/hmorv/meteor-graves/pull/3) | Integrate experimental async acquisition and campaign analysis | `develop` | Merged 2026-12-23 |
| [#4](https://github.com/hmorv/meteor-graves/pull/4) | feat(reporting): support experimental asynchronous detector sessions | `develop` | Merged 2026-12-23 |
| [#5](https://github.com/hmorv/meteor-graves/pull/5) | fix(reporting): ignore temporary runtime directory in report index | `develop` | Merged 2026-12-23 |
| [#6](https://github.com/hmorv/meteor-graves/pull/6) | Feature/live telemetry | `master` | Merged 2026-12-24 |
| [#7](https://github.com/hmorv/meteor-graves/pull/7) | feat(monitoring): add independent live station telemetry | `develop` | Merged 2026-12-24 |
| [#8](https://github.com/hmorv/meteor-graves/pull/8) | Revert "Merge pull request #6 from hmorv/feature/live-telemetry" | `master` | Merged 2026-12-24 |
| [#9](https://github.com/hmorv/meteor-graves/pull/9) | docs: record Ursids 2026 interim checkpoint and scientific audit | `develop` | Merged 2026-12-25 |
| [#10](https://github.com/hmorv/meteor-graves/pull/10) | feat(storage): add verified observation checkpoints | `develop` | Merged 2026-12-26 |
| [#11](https://github.com/hmorv/meteor-graves/pull/11) | feat(storage): add incremental observation synchronization | `develop` | Merged 2026-12-26 |
| [#12](https://github.com/hmorv/meteor-graves/pull/12) | feat(storage): add remote incremental observation synchronization | `develop` | Merged 2026-12-26 |
| [#13](https://github.com/hmorv/meteor-graves/pull/13) | docs(validation): record initial remote observation sync field tests | `develop` | Merged 2026-12-26 |
| [#14](https://github.com/hmorv/meteor-graves/pull/14) | fix(systemd): require synchronized clock before acquisition | `develop` | Merged 2026-12-28 |
| [#15](https://github.com/hmorv/meteor-graves/pull/15) | feat: add experimental RTL-SDR receiver integration | `develop` | Merged 2026-12-29 |
| [#16](https://github.com/hmorv/meteor-graves/pull/16) | Feature/offline morphology features | `develop` | Merged 2026-12-29 |
| [#17](https://github.com/hmorv/meteor-graves/pull/17) | feat: add experimental offline multicomponent analysis | `develop` | Merged 2026-12-29 |
| [#18](https://github.com/hmorv/meteor-graves/pull/18) | docs: Ursids 2026 campaign closeout and validation results | `develop` | Merged 2026-12-30 |
| [#19](https://github.com/hmorv/meteor-graves/pull/19) | feat: qualify bounded RTL-SDR endurance on Raspberry Pi 4 | `develop` | Merged 2026-12-30 |
| [#20](https://github.com/hmorv/meteor-graves/pull/20) | docs: record RTL RF controls and relative frequency comparison | `develop` | Merged 2026-12-30 |
| [#21](https://github.com/hmorv/meteor-graves/pull/21) | refactor: move software tests into dedicated tests package | `develop` | Merged 2026-12-30 |
| [#22](https://github.com/hmorv/meteor-graves/pull/22) | refactor: organize engineering diagnostics and validation tools | `develop` | Merged 2026-12-30 |
| [#23](https://github.com/hmorv/meteor-graves/pull/23) | refactor: organize acquisition and SDR adapters into package | `develop` | Merged 2026-12-30 |
| [#24](https://github.com/hmorv/meteor-graves/pull/24) | refactor: organize archive storage into package | `develop` | Merged 2026-12-30 |
| [#25](https://github.com/hmorv/meteor-graves/pull/25) | refactor: organize offline scientific analysis into package | `develop` | Merged 2026-12-30 |
| [#26](https://github.com/hmorv/meteor-graves/pull/26) | refactor: organize reporting and station monitoring into packages | `develop` | Merged 2026-12-30 |
| [#27](https://github.com/hmorv/meteor-graves/pull/27) | refactor: organize observation synchronization into package | `develop` | Merged 2026-12-30 |
| [#28](https://github.com/hmorv/meteor-graves/pull/28) | refactor: complete repository layout and add local packaging | `develop` | Merged 2026-12-30 |
| [#29](https://github.com/hmorv/meteor-graves/pull/29) | docs: record successful 24-hour segmented RTL pilot | `develop` | Open |


## 2. Documentation audit

The remote tree includes `meteor_graves/{acquisition,analysis,storage,reporting,monitoring,synchronization}`, `tools/`, `tests/` and compatibility CLI/import paths at the root. The recorder entry point and clock guard remain standalone. PRs #21–28 reorganized code and introduced optional wheel packaging; the changelog explicitly disclaims changes to detector behavior, scientific schemas and field deployment. No need for another broad refactor now.

Nine project attachment snapshots were compared by Git blob hash against pinned develop. Only scientific-methodology.md matched exactly; CHANGELOG, README, CITATION, multi-SDR architecture, validation, archive writer architecture, data format and the Ursids campaign scaffold differed. This is a byte comparison rather than proof of substantive changes in every file. Use the pinned remote docs for current technical facts. The attachments must not overwrite remote files.

| Current remote document | Audit finding / next action |
|---|---|
| [README](README.md) | Architecture/packaging current; still describes Ursids as “in progress” and 1.2.0-dev as current field detector. Update dated status and link closeout; distinguish last deployed Airspy from current RTL TEST activity. |
| [CHANGELOG](CHANGELOG.md) | Unreleased refactors/receiver integration; not release notes for a published version. Preserve history. Add dated evidence references only as appropriate after review. |
| [ROADMAP](ROADMAP.md) | Snapshot date 25 Dec; includes later endurance notes but still lists Ursids acquisition active and pending pilot work. Proposed replacement preserves legacy technical references, prioritizes scientific/operational work. |
| [Scientific methodology](docs/scientific-methodology.md) | Defines configuration freeze, 45-minute qualified-hour criterion, uncertainty and review. Keep; add separate Quadrantids engineering protocol and an admission-policy document if approved. |
| [Validation](docs/validation.md) | Gates A–D useful; some historical tests and pending statements describe earlier milestones. Retain dated evidence; append cross-links to latest test and campaign reports, do not erase history. |
| [Multi-SDR architecture](docs/multi-sdr-architecture.md) | Describes phases 1–4 and Pi 3 evidence; high-level status needs Pi 4 6 h/24 h evidence and continuing quarantine distinction. |
| [RTL recorder test](docs/rtl-recorder-test.md) | Merged six-hour and RF controls, open #29 adds 24-hour record. Review #29, not reimplement or repeat without reason. |
| [Archive writer architecture](docs/archive-writer-architecture.md), [data format](docs/data-format.md) | Technical contracts remain; preserve immutable continuous spectral archives and strict loss/accounting semantics. |
| [Ursids campaign scaffold](docs/campaigns/ursids-2026.md) | Still marked ongoing; link the merged [closeout](docs/ursids-campaign-closeout-20261230.md); retain intervention history and note remaining verification. |
| [CITATION](CITATION.cff), LICENSE | Software citation and MIT license present; no formal release version/DOI claim. Update citations only upon actual release. |
| AGENTS / CONTRIBUTING | Existing rules support the proposed project charter; historical deployment statements should be dated rather than implying the running state. |

## 3. Field and science evidence ledger

### Ursids — documented, completed acquisition

Source: [PR #18 closeout](https://github.com/hmorv/meteor-graves/pull/18), [closeout record](https://github.com/hmorv/meteor-graves/blob/c08a598681dde3cf8e6b097d7fcc060290f6d2b2/docs/ursids-campaign-closeout-20261230.md), [power incident](docs/power-loss-20261228.md).

- Fixed analysis window: 2026-12-21 00:00 to 2026-12-30 00:00 UTC exclusive. Acquisition stopped 30 Dec 00:09:09 UTC per operator; post-cutoff tails retained outside campaign count. 24 session metadata records; four versions: 1.0.0, 1.1.0, 1.1.1 and experimental 1.2.0-dev. No comparison across versions without caveat.
- Final derived export: 6,732 unique candidates; 6,646 in 196 qualified UTC hours, 195.715 valid-exposure hours, 33.958 candidates per qualified valid hour. 86 withheld candidates retained; 28 Dec 11:00 and 12:00 UTC clock-affected hours excluded. 21 Dec installation incomplete.
- Recorded archive inventory: 23,782 files, 33,446,448 frames and 18,677,337,812 bytes including post-cutoff contributions. Derived ZIP (not raw backup): `ursids-final-20261230.zip`, SHA-256 `172df04b286495a5704c0328f5558cdd103ccc59d4df2076637aecc41116a330`.
- Principal configured DSP: 192 kS/s (not 256 kS/s), 16,384 FFT, Hann, 4,096 sample hop (21.333 ms), nominal bin 11.71875 Hz, threshold 13 dB, two consecutive trigger frames, 0.25 s closing interval; tuned 143.040 MHz, nominal reference 143.050 MHz, ±2.5 kHz archive. Confirm effective settings from source metadata.
- Daily final counts below supersede earlier provisional counts.

| Dec UTC | All candidates | Qualified candidates | Qualified valid hours | Candidate/h |
|---|---:|---:|---:|---:|
| 21 | 67 | 65 | 5.912 | 10.99 |
| 22 | 707 | 707 | 23.950 | 29.52 |
| 23 | 843 | 843 | 23.854 | 35.34 |
| 24 | 847 | 847 | 24.000 | 35.29 |
| 25 | 807 | 807 | 24.000 | 33.63 |
| 26 | 796 | 796 | 24.000 | 33.17 |
| 27 | 892 | 892 | 24.000 | 37.17 |
| 28 | 857 | 773 | 22.000 | 35.14 |
| 29 | 916 | 916 | 24.000 | 38.17 |
| **Total** | **6732** | **6646** | **195.715 (unrounded aggregation)** | **33.958** |

87.00% (5,857/6,732) have apparent peak offsets inside an exploratory interval [-402.19, -332.19] Hz. Median recorded duration 0.0853 s; median peak-bin SNR 18.20 dB. These are trigger properties, not physical trail lifetimes or calibrated SNR. The matched 22-hour/day 1.2.0-dev comparison Dec 24–26 vs Dec 27–29 was 33.21 vs 35.92 candidates/h, almost entirely increased outside the exploratory band (3.71 vs 6.47/h). No clear increase on the planned 22 Dec maximum day. This does not demonstrate absence of Ursid meteors; no meteor count or shower membership inferred.

**Remaining closure:** protect and rehash full raw archive on an independent medium, confirm actual terminal health/writer conservation, retain analysis scripts and replay final ZIP. The reported derived checks cannot certify raw-byte conservation or exact source attribution.

### Offline morphology and interference — documented exploratory work

| Evidence | What it establishes / does not establish |
|---|---|
| [v0.2 holdout](docs/classifier-heldout-validation.md) | 100 blinded AI-assisted candidate images, sampled from 936. Compatibility, not physical truth; development-involved reviewer. |
| [v0.3 independent session](docs/classifier-v03-independent-validation-run01.md) | 100/366 sampled, 39/40 v0.3 meteor-like suggestions visually compatible; weighted compatibility recovery 49.02%, not physical sensitivity. Independent session, not independent human reviewer. v0.3 frozen; only two incremental promotions sampled, not proof of superiority. |
| [Ursids paired blind review](docs/ursids-blind-review-holdout-run01.md) | 60 candidate + 60 matched controls, compatible labels 18 vs 1, finite transients 37 vs 6. One reviewer, assisted example, selection and context-label limitations. No general meteor purity estimate. |
| [Continuous morphology](docs/continuous-morphology-features.md) / [multicomponent](docs/offline-multicomponent-analysis.md) | Experimental measurements of context, ridges, intensity, graphs, concurrent regions and ambiguous branches. No source labeling or rejection; separate analysis from acquisition. |
| [Local RF and WSJT-X](docs/ursids-wsjtx-correlation-run02.md) | 363 matched nominal TX/RX slots: 55 vs 61 candidate starts. In 54 spectrally complete pairs median paired noise difference -0.014 dB. Weakens simple pervasive FT8 explanation for sampled periods only; voice, intermittent desensitization, other RF and untested periods remain. |

### RTL-SDR — documented test-only qualification

Sources: merged [#15](https://github.com/hmorv/meteor-graves/pull/15), [#19](https://github.com/hmorv/meteor-graves/pull/19), [#20](https://github.com/hmorv/meteor-graves/pull/20), [RTL recorder test](docs/rtl-recorder-test.md), pending [#29](https://github.com/hmorv/meteor-graves/pull/29).

- Pi 3: finite function/integrity after an overflow, insufficient sustained throughput. Pi 4: short, 30 min and six-hour trials passed the recorded engineering gates.
- Reference tested Blog V4; Diamond X-30, no additional LNA, 28 dB requested gain, zero driver PPM correction, librtlsdr v2.0.2, 1.152 MS/s native, fixed FIR decimation 6 to nominal 192 kS/s. Same DSP, distinct source metadata and TEST quarantine.
- Six-hour test: 201 candidate records, max native queue 1/16, writer 2/8, combined processing ratio 0.293575. Controller loss **null**, not zero.
- Open #29 describes four six-hour segments on 30–31 Dec: 580 candidate records (98, 167, 154, 161), 17,236 spectral archives, 4,049,992 frames; nominal initialized time 86,367.829 s, host transition gaps 182.110 s, processing ratios 0.290–0.295, writer peak 2/8, all 17,816 jobs completed/indexed per evidence. Raw NPZ absent from derived evidence ZIP; test audits not independently rerun. No proof of calibrated sample continuity or scientific exposure. Four-segment pilot passed engineering review in proposed record, not yet merged.
- RF controls: termination/antenna/termination (0/4/0 candidate starts), antenna noise +2.05 dB relative to termination mean; not a calibrated noise figure or false-alarm rate. Sequential 117.700 MHz DVOR/DME receiver comparison RTL minus Airspy +229.557 Hz (+1.950 ppm relative), roughly +279 Hz at 143.050 MHz only under a proportional model. Historical mode difference may include instrumental offset; no calibration or PPM change justified. Recheck near target band with reference and uncertainty.
- Pending: RF gain/overload/frequency characterization, unknown-loss/nominal-exposure policy, independent sample continuity evidence, explicit admission/reporting design and separate field-deployment approval. Retain ordinary 60 s and explicit endurance six-hour guards.

### Quadrantids 2027 — operator context, not independently checked live

Operator excerpt on 1 Jan shows `run_quadrantids_2027.sh` launched at 17:23:23 UTC, cycle 1/6, six-hour segment. No later segment outcome is verified by this audit. Preserve the existing segmented TEST run through planned observing windows where safe. The cited predicted maximum around 4 Jan 00:00 UTC is a planning hypothesis, not a measured result; verify forecast/source and actual exposure windows in campaign record. Integrity audits, transition gaps, known/unknown losses and full run manifests still needed. Do not mix with Airspy Ursids rates or treat TEST records as validated shower detections.

## 4. Capability maturity

| Capability | State |
|---|---|
| Airspy recorder, continuous archives | Implemented; extended historical experimental operation, closure limitations remain |
| Async writer, clock guard, telemetry | Implemented; deployment and incident evidence; terminal conservation and controlled recovery review pending |
| Checkpoint, incremental/remote sync | Implemented, initial remote field test record merged (#13); verify actual data restoration, retention and resource budgets |
| Reports and local packaging | Implemented / experimental; preserve provenance and validate concurrent operation; no production schedule inferred |
| Multi-SDR, RTL conditioning/recorder | Integrated, bounded engineering test only |
| Offline classifier v0.3 | Frozen triage, limited visual evaluation, not source identification |
| Continuous morphology/component features | Experimental measurements |
| Scientific detection efficiency | Unmeasured over target signal grid |
| Calibration, optical/radio corroboration, scientific release | Pending |

## 5. Audit boundaries and decisions

This audit checked live GitHub metadata, branches, tags, releases, PR collection, PR #29 file patch, workflow conclusions, ruleset and selected current docs at develop HEAD; no code execution, full source-code review, raw archive replay or Pi access. Repository status is a dated snapshot. The final Article I draft with illustrations was reviewed in the saved document (7 pages, including references); submission on 26 Dec is operator context, not editorial acceptance. The campaign and validation numbers above are documented results, not newly measured or independently reproduced. Verify source evidence before publication. No commits, tags, PR changes, branch changes or deployment actions were performed.

**Recommendations requiring maintainer approval:** review and merge #29, reconcile documentation, decide protection/role of master, archive only provably redundant branches after checking local work, and adopt the accompanying charter/roadmap/backlog/publication plan. Prioritize data and instrument/measurement evidence ahead of new features.
