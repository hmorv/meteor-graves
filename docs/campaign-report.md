# Experimental offline campaign report

Run only on a separate computer and on explicit, stable, closed copies of
detector 1.1.1 observations; never on the active campaign receiver.
The 23 December experimental 1.2.0-dev sessions are intentionally not
accepted by this implementation. A future version must explicitly validate
async stop and index accounting and preserve detector-version strata. The
report does not modify inputs, start acquisition, update manual labels or
publish results. It reruns the frozen v0.1 morphology/context/combined,
v0.2 and v0.3 pipelines into a new independent output directory. Classifier
and dependency source hashes must match the independently evaluated frozen
chain exactly; do not normalize or edit those files.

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
