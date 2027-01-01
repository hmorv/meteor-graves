# Meteor GRAVES — Roadmap 2027

**Proposed revision:** 2027-01-01\
**Replaces:** 2026-12-25 planning snapshot (retain its history in Git).\
Dates are target windows, not commitments. Evidence gates take precedence. Existing detailed work in [validation](docs/validation.md), [methodology](docs/scientific-methodology.md), [multi-SDR architecture](docs/multi-sdr-architecture.md), archive and reporting records is retained; this roadmap coordinates it rather than superseding technical protocols.

## Milestones

| ID | Window | Focus | Exit gate / dependency |
|---|---|---|---|
| M01 | 1–5 Jan, then audit | Quadrantids segmented RTL engineering campaign | OPS-01/02: stable configuration, separate TEST sessions, audit every segment, record actual UTC spans, host gaps and unknown continuity; no unauthorized science admission |
| M02 | Jan | Ursids preservation and reproducible closeout | OPS-03/04: independent raw backup and SHA-256 manifest, terminal writer checks, replay final derived ZIP and reproduce published tables |
| M03 | Jan–Feb | Governance and documentation | ENG-01/02: PR #29 reviewed, branch protections and version policy reviewed, status links repaired; no automatic deployment |
| M04 | Jan–Mar | Receiver / local RF characterization | SCI-01/02/03: near-band frequency reference, frequency drift and uncertainty, RF controls, local TX log and nominal-grid/unknown-loss policy; compare receivers only on defensible matched observations |
| M05 | Feb–Apr | Detector performance study | SCI-04: prespecified simulations and noise/interference control, recovery and false candidate rates with uncertainty; known synthetic limitations |
| M06 | Feb–May | Independent morphology evaluation | SCI-05/06/07: freeze v0.3, independently reviewed candidates and non-triggers with continuous context, experimental component measurements, fresh holdout before changing rules |
| M07 | Spring–early summer | Stable observing baseline and release decision | ENG-03/04, OPS-05: regressions, intended-host and failure qualification, restoration exercise, approved release/deployment decision, documented capability labels; admission decided separately |
| M08 | Before Perseids | Preregister next major campaign | OPS-06, SCI-08: verified forecast, observing windows/matched control hours, configuration freeze, valid exposure and acceptance criteria, storage/telemetry checks; calibration and admission appropriate to intended claims |
| M09 | Aug–Dec | Major campaign and long-term monitoring | OPS-07: stable approved instrument, validated evidence, versioned summaries, investigate seasonal/daily variation without overclaiming; optional other showers if ready |
| M10 | Throughout year | URE articles II–V | PUB-02–05: geometry commitment, technical instrument, morphology/measurement, results/outlook with evidence gates; see publication plan |
| M11 | H2 | External replication | COL-01: share protocol, reproducible installation and selected permitted artifacts; seek comparisons with independent observers, not automatic confirmation |

## Immediate operational sequence (no changes during a segment)

1. Preserve current Quadrantids run; obtain status, segment audit results and configuration/launcher/source fingerprints. The experiment may span the predicted maximum while remaining engineering-only. Keep raw records even for failed segments, never silently bridge gaps.
2. Before each subsequent cycle check free space, clock sync, temperature/undervoltage, queue/writer health and exclusive USB access. Follow existing guard/launcher and stop safely on evidence of failure. No gain, filter, frequency correction, threshold or detector change merely to improve counts.
3. At end, freeze the evidence; compare actual UTC spans to the planned peak/reference windows. If coverage is incomplete, report that. Record a separate campaign plan/closeout; no scientific reports ingest TEST sessions.
4. Do not repeat the successful 24-hour pilot solely to satisfy the outdated roadmap. Assess new evidence and prioritize calibration/continuity rather than more endurance by default.
5. During acquisition, draft publication II and archive/review Ursids on desktop copies, not on the active receiver's resources.

## Decision points

- **G1 (after Quadrantids):** decide whether RTL remains an engineering receiver or may enter a separately specified admission study. A passing audit or completed campaign does not change `scientific_admission`. If timing/continuity cannot be quantified sufficiently, retain quarantine and characterize the limitation.
- **G2 (after RF and simulation work):** decide whether to promote new detector/classifier work; prefer unchanged reference baseline unless evidence justifies a change. Document receiver-specific uncertainty and keep historical nominal axes.
- **G3 (before next observing campaign):** choose Airspy or qualified RTL configuration, or separately controlled simultaneous streams. Preregister exposure, exclusions, planned comparisons and stop conditions before inspecting the target data.
- **G4 (release):** assess actual intended-host evidence and rollback, resolve branch policy, produce versioned release notes/tag only with authorization. A software preview can be released with explicit experimental restrictions if approved; do not imply validated meteor identification.
- **G5 (publication):** check each number/figure against frozen evidence; a negative or inconclusive result is publishable. If validation slips, narrow the claim or delay the relevant article, rather than altering the investigation to fit an editorial deadline.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Large volumes of raw spectra, silent loss | Independent verified backup, restore test, capacity budget, manifest and explicit gaps |
| Uncalibrated frequency and RF differences | Relative measurements are hypotheses; repeat near 143 MHz, matched gain/antenna/control and uncertainty |
| Unknown RTL controller loss / host clock jumps | Keep null loss, nominal time separate, investigate external continuity reference, record UTC/monotonic anomalies and exclude invalid exposure |
| Overfitting morphology to Ursids | Freeze rules and strata; independent reviewers and untouched data; retain uncertainty and controls |
| Source confusion, recurrent carriers, local transmissions | Contextual spectra, randomized RF controls, TX/PTT logs, external coincidence methodology |
| Feature-driven scope creep | Close research questions first; issue IDs and explicit exit gates; park new adapters/UI/ML unless needed for a measured problem |
| Public claims outpace evidence | Editorial claim checklist, reproduce figures, source provenance and review |

## Proposed review cadence

At every segment/campaign close: record evidence and disposition. Monthly: update STATUS and BACKLOG; replan dependencies and release decisions. Before any observing configuration change: review active campaign and record approval. Before publication submission: freeze evidence and revision. Do not use this roadmap to authorize remote changes.
