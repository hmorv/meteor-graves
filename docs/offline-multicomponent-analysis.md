# Experimental offline multicomponent support analysis

**Version:** 0.1.0, independent output schema 1. Measurements only.
This tool does not infer a physical source, classify a meteor, reject an
event, alter original candidate identity, or replace the frozen classifier.

## Motivation

A single original candidate can include simultaneous spectral signals.
A timed, narrowband burst can overlap a short transient on another
frequency. A whole-event duration, frequency or envelope veto could
suppress the second feature. Conversely, multiple graph regions are not
evidence of multiple physical emitters: noise, spectral leakage, drift,
interrupted illumination, and unresolved crossing components may produce
several regions or merge them. A region is a numerical observation, not a
new original candidate or a meteor count.

## Usage

Use a documented stable copy of a closed session, not the live station.
The entire selected continuous archive inventory is scanned; this is a
desktop tool, not a validated Raspberry Pi workload.

```bash
python morphology_components.py --session copied-sessions/SESSION_ID --closed-copy --output-dir analysis/SESSION_ID-components01
```

As with the existing morphology measurements, `--event-id E000001` may
be repeated to select original IDs (replace the example with real IDs).
`--include-review-long` explicitly admits that original duration-based
flag under identical data-quality gates. Other flags remain withheld;
`--allow-simulation` is required for synthetic/test sessions. The output
must be fresh and outside the source session.

## Data quality and numerical definitions

The tool invokes the existing phase 2b extractor 0.3.0/schema 3 without
modifying its code or gates. It retains the original gate output and
manifest. A failed gate produces one candidate row with
`component_status=not_evaluated` and no region rows.

For a passed gate, independently reconstruct the same complete clean
event and separate pre/post 15 s context, with the same excluded guard,
per-bin reference and archived global-noise excess. Recheck grid,
coverage, peak alignment and agreement of the original near-band
dual-threshold occupancy and median contrast. Do not recover guard or
non-triggered control measurements in this increment.

For each clean event frame across the **full stored band**:

1. Form contiguous runs of bins satisfying both existing cutoffs at
   the same cell: noise-referenced R >=8 dB and context contrast C >=6 dB.
   Each run becomes one graph node, represented by the maximum-C bin
   (ties choose the lower bin).
2. Link every pair of nodes in consecutive frames whose representative
   peaks differ by at most four bins. No same-frame edges, no gap
   bridging, no power-based branch selection. This is a fixed provisional
   numerical step bound, not a velocity criterion.
3. Compute connected regions of the undirected graph. Retain all
   links; if alternatives branch or merge, the group is one **ambiguous
   support region**, not a resolved trajectory or separate sources.
   A chain of short links can also merge distinct phenomena. An actual
   single emission can be fragmented into several disconnected regions.
4. Report all regions spanning at least two consecutive event frames,
   in deterministic first-frame/first-run order. Single-frame regions
   are counted separately in candidate summaries, not reported in the
   region table. Two overlapping FFT frames are not independent
   observations; this reporting floor is not a detection or source rule.
5. Report temporal overlap among separately reported regions. An
   unresolved multirun frame inside one region is different from two
   disconnected regions overlapping. No interpretation or classification
   is attached to either.

Resource limits: existing 64 MiB archive/window and 20,000-frame gates;
100,000 supported run nodes per event. Hitting the latter aborts that
event's graph with `component_status=resource_limit` and no partial
counts or region rows. At most 250,000 reported region rows per session
run; exceeding this fails the entire run before output publication.
Use selected IDs for large exploratory work. No throughput guarantee.

## Output schema 1

`component_candidates.csv`: one row per selected original candidate,
original quality/identity and input `feature_status`, `component_status`,
coverage, archive paths and graph descriptors. Status `ok` means graph
measurement completed; it does not imply a source identification.
Counts are blank for withheld or resource-limited events, not zero.

| Candidate field(s) | Meaning |
|---|---|
| `supported_run_nodes`, `total_regions` | All supported runs and connected regions, including single-frame regions |
| `single_frame_regions`, `reported_regions` | Number omitted from the region table by the two-frame reporting floor; number reported |
| `ambiguous_reported_regions` | Reported regions with a branch node or multiple runs in a frame |
| `reported_overlap_frames`, `reported_overlap_fraction`, `max_simultaneous_reported_regions` | Event frames with at least two separately reported regions, fraction of event frames and peak simultaneous count |

`component_regions.csv`: session ID + original candidate ID + local
region ID, unique only within that original event. Do not aggregate
region counts as candidate or meteor counts.

| Region field(s) | Meaning |
|---|---|
| `start_offset_s`, `end_offset_s`, `support_frames`, `support_fraction` | Half-open hop-based offsets, contiguous supported frames, fraction of original event |
| `run_nodes`, `branch_nodes`, `multi_run_frames`, `max_runs_per_frame` | Number of runs, nodes with >1 predecessor or successor, frames with >1 run, maximum runs in a frame |
| `start_censored`, `end_censored`, `band_edge` | Touches original event boundary or stored band edge; no inference beyond stored support |
| `original_peak_near_frames`, `original_peak_near_fraction` | Region frames with any representative peak within ±2 bins of the original peak; not a primary-source assignment |
| `min_supported_hz`, `max_supported_hz` | Extremal stored supported bins of all runs, not calibrated physical bandwidth |
| `peak_frequency_hz`, `min_run_peak_hz`, `max_run_peak_hz` | Highest-C run peak (first deterministic tie), range of all representative peaks |
| `peak_contrast_db`, `frame_peak_contrast_median_db`, `frame_peak_contrast_iqr_db`, `frame_peak_within_3db_of_median_fraction` | Region maximal C; median, IQR and fraction within ±3 dB of median of strongest C per supported frame. In a branched region the frame maximum may switch between runs. Not a physical trajectory or lifetime. |

`quality_gate_features.csv` and `quality_gate_manifest.json` are the
unchanged phase 2b output bytes. `manifest.json`, written last, records
input archive and metadata hashes, code and gate versions, exact parameters,
counts, output digests and scope. Verify digests before accepting a run.
The module verifies the input inventory, selected archives on reload and
all inventory hashes before publication; ordinary mutation fails closed.
As with other offline tools, this is not a transactional live-session
snapshot or a defense against adversarial mutation.

## Verification and further work

Synthetic tests cover isolated finite bursts, superposed tones and
transients, merge/split ambiguity, deterministic ties and translation,
cross-archive linking, out-of-bound steps, unsupported gaps, both
thresholds in one cell, context cancellation, single-frame accounting,
event/band censoring, quality gates, long-event opt-in, resource limits,
provenance and source mutation. Synthetic recovery is not physical
classification accuracy.

The Ursids development sample, including the recurrent rectangular
duration family, is a post-hoc numerical development check. Review
representative small/noisy regions, overlaps, branches, and controls
before proposing any component-level decision layer. A new independent,
blinded human-reviewed sample and independent source evidence are still
needed. No detector, classification policy, historical candidate count,
exposure-normalized rate, or shower attribution is changed.
