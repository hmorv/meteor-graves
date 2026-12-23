# Experimental offline campaign report

Run only on a separate computer and on explicit, stable, closed copies of
detector 1.1.1 and experimental 1.2.0-dev observations; never on the active
campaign receiver. The report does not modify inputs, start acquisition,
update manual labels or publish results. It reruns the v0.1
morphology/context/combined, v0.2 and v0.3 pipelines into a new independent
output directory. Three classifier entry points admit the new detector
metadata version; scientific rules, thresholds and classifier version labels
are unchanged. Their source hashes have changed and are pinned by the
campaign tool. Preserve old run manifests as historical records; regenerate
upstream runs together rather than mixing old and new hashes.


Example:

```powershell
.\.venv\Scripts\python.exe campaign_report.py --closed-copy `
    --session C:\validation\copies\session1 `
    --session C:\validation\copies\session2 `
    --output-dir C:\validation\campaign-run01
```

Repeat `--session` for all desired sessions, including those in different
parent directories. Do not copy or move original data to consolidate them.
Use a fresh output directory for each run. Input copies must contain the
original session.json, events.csv, health.jsonl and complete event and
spectral NPZ inventories. The last health record must be a stop record.
Source configuration must match. Overlapping session spans, clock
discontinuities, missing or extra archives, invalid frame arrays and
uncovered candidate timestamps cause failure. Archive counts, timing and
valid/broadband frame counts are cross-checked against health records.
The code also checks source stat inventories and metadata hashes before
publication; this is not a substitute for immutable input copies.

## Experimental async admission and stratification

For 1.2.0-dev, require the known schema-1 async writer metadata, a clean
terminal stop, a closed writer with matching limits and accepted/completed/
indexed counts equal to the exact event and spectral inventory. Event
acknowledgements must match the CSV exactly in order. Reject previous stop
or error records, failed/cancelled/rejected jobs, unindexed or pending work,
buffered event/spectral frames, temporary artifacts and application/shutdown
IQ discard. A sub-threshold pending hit count below min_hits is permitted:
these frames did not constitute an event. Documented controller loss or
gaps are not automatically equivalent to an archive failure; use only
recorded valid exposure. Reject unsafe async sessions entirely rather than
salvaging prefixes in this tool. Original files remain available for a
separate future recovery workflow.

Multiple versions in one invocation produce separate output directories
named `1.1.1/` and `1.2.0-dev/`, each with the files below. The root
schema-2 manifest lists strata, their totals and hashes of their manifests;
there is no pooled total, rate or plot. Within each stratum the 45-minute
criterion is evaluated independently, even within a shared UTC hour.
Configuration must match across versions except the detector version itself;
async writer budgets must also match within the async stratum. Overlapping
session spans are rejected across all strata. For single-version runs the
existing flat layout and aggregate return shape are retained, with a schema-2
manifest recording the detector version and writer metadata.

The root manifest is required for a complete mixed run: a child manifest
alone does not certify the entire invocation. This validates reported
publication conservation and the existing archive/time/validity checks,
not actual RF continuity, full kernel crash recovery or classifier accuracy.
The standalone daily dashboard integration is outside this change.

## Results

- `manifest.json`: completion marker, configuration, per-session input
  hashes, stop and interruption records, frozen classifier hashes and
  output hashes. If no manifest exists, the output is incomplete; choose
  a fresh path for a retry.
- `hourly.csv`: UTC hour, recorded and valid exposure, broadband veto
  exposure, raw/flagged candidate counts and all v0.3 suggestion categories.
  Hourly rates (all candidates, meteor-like and unknown) are withheld if
  the hour has less than 45 minutes of valid exposure. Empty hours are
  represented and have no rate, not a measured zero rate.
- `daily.csv`: UTC day totals and raw/meteor-like rates per valid hour,
  including partial days; compare like UTC windows separately.
- `candidates.csv`: session and event identity, original duration, peak
  spectral SNR, apparent frequency offset, quality and all three suggestions.
- `campaign_activity.png`: normalized hourly candidate and suggestion
  curves plus coverage bars.
- `classifiers/`: independent derived run artifacts and provenance per
  session. The v0.3 run replays frozen v0.2 against source.

Exposure uses the union of frame-centred archived hop intervals, clipped
to UTC hours; broadband veto seconds are not subtracted. Only candidates
whose starts lie in valid archived coverage are accepted. Candidate counts
include flagged events. The output is not a count of confirmed meteors,
unique meteors, shower membership, velocity or optical ZHR. Unknown is
a separate label, not a negative result. Do not interpret differences in
raw or suggested rates as proof of meteor-shower activity. Campaign
analysis and independent human review remain separate tasks.
