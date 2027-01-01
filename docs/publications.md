# Meteor GRAVES — URE publication plan

**Draft date:** 2027-01-01.\
**Audience:** Spanish-speaking radio amateurs, especially readers of *Radioaficionados* (URE).\
**Author:** Hugo Moragues Valencia (EA6AJT).\
**Language:** manuscripts Spanish; this repository planning document English.\
**Status:** Article I submitted according to maintainer context; II–V proposed, not promised to editorial staff. No publication dates assumed.

## Editorial strategy

Tell the story of a scientific instrument built by a radio amateur, from the physical mechanism to geometry, acquisition, measurement, and actual results. Keep mathematical details intelligible, use original station figures and concise reproducible examples. The first submitted manuscript, *Observación radioeléctrica de meteoros desde Mallorca: el proyecto Meteor GRAVES*, was reviewed from the saved final illustrated draft. It already explains ionization, underdense/overdense idealized regimes, frequency dependence, GRAVES, bistatic reception and the limits of counting candidates. It explicitly promises a detailed study of the effective observing region in the next installment (section 6); do not defer geometry to the end of the series.

Proposed sequence differs from the earlier tentative instrumentation-first plan to respect that promise. Article II will introduce hardware in the geometric context; Article III will focus on digital acquisition and evidence, IV on interpretation/validation, and V on campaign findings and future open science. The series can remain at five articles without forcing an unvalidated meteor-rate conclusion.

| Article | Working title (English planning gloss) | Scope and indicative length | Evidence gate / timing |
|---|---|---|---|
| I | Radio meteor observations from Mallorca: the Meteor GRAVES project | Foundations already submitted; approximately 2,047 words reported, saved illustrated draft 7 pages including references. | Submitted 26 Dec (operator context), not confirmed published. |
| II | Bistatic geometry and the receiving station | Why Mallorca can receive transients; modeled observing region; antenna, VHF receiver and station environment. 2,000–2,500 words. | Draft now, complete after source/geometry verification SCI-09. Jan–Feb target. |
| III | From IQ samples to an auditable observing instrument | Sample stream, FFT, automated triggers, continuous spectra, archive integrity, receiver portability. 2,000–2,500 words. | OPS-02/04 and relevant engineering evidence. Feb–Mar target. |
| IV | Anatomy of a candidate: measuring and interpreting radio echoes | Time-frequency morphology, apparent Doppler, duration, context, ambiguity, control samples and validation. 2,000–2,500 words. | SCI-04/05/06 results, or transparently limited exploratory discussion. Spring target. |
| V | What we learned: Ursids, Quadrantids and the next observing campaign | Exposure, rate comparison, unresolved origins, instrumental study, reproducibility and open collaboration. 2,500–3,000 words. | OPS-04 and SCI-10 as appropriate; RTL admission status explicit. Spring/summer if ready; delay or reduce claims rather than manufacture clear results. |

Lengths and windows are planning estimates, not editorial acceptance, requested page limits or compensation guarantees.

## Article I — submitted baseline

Retain the actual submitted DOCX and illustration sources, reference version and submission correspondence separately from Git. Do not rewrite accepted or pending wording without editorial coordination. Link II to section 6's geometry promise; avoid repeating the extended plasma explanation or underdense/overdense theory unnecessarily. Article I's idealized model figures are not measured spectra.

## Article II — recommended next manuscript

**Question:** What can a single passive receiver in Palma actually observe, and why is effective coverage not simply the visible sky over the station?

1. Introduce the transmitter–scatterer–receiver geometry and nominal frequency; explain bistatic path length, specular condition and why favorable orientation/illumination are needed. Clarify that GRAVES's own bistatic monitoring system is distinct from our passive transmitter–trail–receiver path.
2. Locate JM19HN and the transmitter using verified public sources. Describe the separation and Earth curvature/line-of-sight; compare height assumptions via a simple, explicitly idealized model. Explain why the meteor radiant may alter the distribution of observable geometries; do not infer a shower-specific rate from radiant elevation alone.
3. Discuss antenna polarization, radiation pattern, urban obstruction, receiver/feedline and local RF. Present the Airspy + Pi 4 + X-30 as the Ursids reference, not a fully calibrated instrument. The RTL is an engineering alternative, not equivalent performance by design. No claim that a Yagi automatically improves detection.
4. Explain what this geometry permits and does not permit: apparent frequency offset is not direct speed, one receiver does not locate a trail; no calibrated effective volume or actual radar illumination history established.
5. Bridge to III: short signals and variable conditions motivate continuous automated recording, UTC timing and reproducible archives.

**Figures to create:** original map of transmitter/receiver with approximate separation and scale; bistatic trail diagram with incident/scattered vectors, specular condition and modeled geometry labeled; a separate Earth-curvature/height illustration (assumptions/units); actual station photo and annotated signal-chain diagram. Clearly distinguish schematic, geometry model and observed data. Verify coordinates, distances, illumination claims and copyright/permissions before use. Do not publish a modeled coverage region as measured coverage.

**Evidence readiness:** verify the first article's references, complete SCI-09 with reproducible geometry inputs/model, verify installation details against actual station description. Draft now using the existing foundations; wait only on the geometry/model checks, not classifier completion.

## Article III — instrument and digital pipeline

**Question:** How can a radio amateur build a reliable instrument rather than simply collect screenshots?

- Original architecture and practical hardware: Antenna → SDR → IQ stream → bounded queue → FFT → candidate detector + continuous spectral/event archive → closed-copy analysis. Reference actual package layout without turning article into a changelog.
- Explain 192 kS/s, 16,384 Hann FFT, 4,096 hop, 11.71875 Hz bin spacing, 21.333 ms hop, approximately 85.33 ms window: distinguish bin spacing, ENBW, temporal hop and resolution. Tuning 143.040 MHz vs nominal signal 143.050 MHz; archive ±2.5 kHz about nominal reference; 13 dB threshold, two-frame trigger in reference campaign. Cite effective metadata rather than old provisional values.
- Describe finite queues, initial synchronous-write stalls, asynchronous writer, restart/clock guard, archives and exposure accounting. Explain why continuous quantized spectra enable retrospective context, but do not recover phase/IQ.
- Present RTL conditioning and segmented endurance optionally as an engineering development case: native 1.152 MS/s → fixed FIR → 192 kS/s; test isolation, native losses unknown, nominal time vs validated exposure. Do not make RTL a “scientifically qualified” receiver.
- Include concrete reproducibility instructions for a *separate* test installation, not an instruction to replace a live campaign detector. Cite pinned revision, configuration and limitations.

**Figures:** original block diagram, illustrative FFT/window/hop diagram with units, real labeled spectral record with accompanying original metadata, sample archive/exposure schematic, optional queue/writer health plot from preserved evidence. Use actual measurements only when reproducible; if simulated, mark as simulation.

## Article IV — candidate morphology and validation

**Question:** How can we tell what a radio transient might be, and how can we quantify uncertainty?

- Introduce candidate/probable/confirmed distinction; idealized short decay vs persistent/complex structures, signed apparent Doppler offsets, peak-bin excess, event segmentation and ambiguity.
- Show contextual spectra, including a candidate with finite transient, a recurring rectangular/persistent structure, a drifting feature, overlapping components, noise/control window, and an ambiguous case. Use labels supported by review; aircraft attribution only when evidence warrants it.
- Explain frozen triage v0.3, independent session vs independent human assessment, blind matching and non-trigger controls. Existing v0.3 result (39/40 sampled suggestions visually compatible) is not accuracy for physical meteors. The Ursids paired review demonstrated visually structured candidates relative to controls, not prevalence or confirmed meteor count.
- Summarize injection study over known signal conditions if completed, reporting recovery curve, false candidate rate and fragmentation/merging. Do not extrapolate synthetic SNR to calibrated sensitivity or imply physical-truth precision.
- Use morphology features/multicomponent graphs as investigative measurements, not source identification. State what further independent human and cross-station evidence is needed.

**Figures:** authentic local observation thumbnails with consistent axes and comparable scaling, context/control pair, feature annotations, designed simulation curves (if completed), confusion/agreement representation with denominators and unknown preserved. Include source revision, event/window ID and file/plot provenance separately. Avoid cherry-picking only beautiful compatible examples.

## Article V — results and future of the instrument

**Question:** What do the campaigns demonstrate, what did they not demonstrate, and what should observers do next?

- Define Ursids campaign window, version strata, valid exposure, interruptions and comparison method. Use final report rather than interim count: 6,732 candidates total, 6,646 in qualified hours, 195.715 valid h, 33.958 candidates/h. Reproduce headline table/figures from archived derived ZIP and verify terminal source records before stronger integrity claims.
- Explain the absence of a distinct candidate-rate increase on the planned 22 Dec maximum day. This is not evidence that no Ursid meteors were received. Show descriptive matched-hour rates and exploratory frequency concentration (87% in the defined band). Keep software-change and local RF/source ambiguity visible.
- Explain Quadrantids engineering sessions separately: use actual completed/audited January data only, not a prediction or extrapolated pilot count; TEST and null controller loss explicitly stated. No meteor-rate comparison across receivers without characterization and admission. If it remains test-only, publish the engineering learning rather than a shower result.
- If available, show controlled receiver comparison/calibration and synthetic/real review evidence. If unavailable, state that it is pending and why; do not claim new scientific conclusions.
- Close with next campaign protocols, stable observing configuration, open source/reproducibility, contribution instructions, collaboration and possibility of substantial scientific follow-up. No assertion of ZHR, meteoroid parameters, physically confirmed counts or membership without evidence.

**Figures:** daily and equivalent-hour rates with valid denominators, version/excluded-hour annotated timeline, exploratory peak-offset distribution, separate RTL engineering panel with coverage gaps/audit measures, representative context examples. Results should remain publishable even if the meteor-shower signal is inconclusive.

## Bibliography and verification workflow

The first manuscript already cites the following sources (listed here for continuity; external pages/editions were not independently revalidated in this audit). Before drafting each claim, open the exact source, verify the relevant page/section, edition/date, figure permission and applicability, record full citation and accessed date. Do not copy illustrative images from these sources without rights.

- International Meteor Organization, [Handbook for Meteor Observers](https://www.imo.net/files/books/Handbook_for_meteors_observers.pdf), chapters 1 and 6; verify edition and use for basic theory/terminology and observing methods.
- IAU Commission F1, [Definitions of terms in meteor astronomy](https://www.iau.org/static/science/scientific_bodies/commissions/f1/meteordefinitions_approved.pdf), terminology.
- BRAMS, [Theory: Radio meteor](https://brams.aeronomie.be/theory/radio-meteor), scattering; seek primary peer-reviewed papers for quantitative geometry and underdense models (II/IV).
- French Assemblée nationale, [Rapport d'information n° 1574 (2019)](https://www.assemblee-nationale.fr/dyn/opendata/RINFANR5L15B1574.html), GRAVES background; do not extrapolate current beam/illumination operation from historical descriptions.
- BAA, [UK Beacon Project](https://britastro.org/wp-content/uploads/2022/01/UK-Beacon-Flyer_0.pdf); CAMRAS, [Observing meteors with radio](https://www.camras.nl/en/use/astronomy/meteors/observing-meteors-with-radio/), outreach/observer context.
- [IMO calendar](https://www.imo.net/calendar/) and [HamSCI MSQP](https://www.hamsci.org/msqp): verify relevant campaign year's forecast and observing protocol rather than equating a predicted maximum with observed activity.

Additional research before III: validated DSP references (FFT/Hann noise bandwidth, windowing, overlap, detection), official receiver/library documentation for relevant driver versions. Before IV/V: primary studies of radio-meteor scattering, bistatic response, independent observer network methods, sample-design/reviewer agreement, uncertainty for dependent and clustered counts. Maintain a source ledger (claim, exact page/section, source URL/DOI, access date, role); no unsupported quantitative assertion. Consult the repository's [README references](../README.md) and [methodology](scientific-methodology.md) for continuity.

## Editorial production checklist (per installment)

- [ ] Define central question, target audience and continuity with adjacent articles.
- [ ] Verify factual claims against cited evidence; note simulated/model/observed distinction.
- [ ] Reproduce every data figure/table using frozen input, script, parameters and Git revision; preserve output hashes privately.
- [ ] Define UTC, sample/window units, denominators, exclusions, uncertainty and version strata where material.
- [ ] Use original station photos/plots/diagrams or obtain rights; include clear captions, figure numbering, scale, legible labels and high-resolution separate figures.
- [ ] Preserve Spanish manuscript, figure sources, bibliographic record and actual submission/response dates; no publication claim before confirmation.
- [ ] Check that no public attachment leaks private logs, configuration secrets, raw review keys or unpublished data.
- [ ] Maintain a final claims table (established, exploratory, unresolved, proposed); remove unsupported source identity, ZHR, calibrated flux and physical-parameter claims.
- [ ] Obtain maintainer approval before sending.

**Editorial decision:** Draft Article II during the ongoing engineering campaign, using desktop work only. Articles III–V progressively depend on scientific and operational evidence; editorial deadlines must not drive acquisition changes or classifier promotion.
