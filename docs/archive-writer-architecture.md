# Proposed bounded archive writer

**Status: opt-in integration deployed in an experimental field trial; sustained hardware qualification pending.** See [deployment record](async-deployment-20261223.md).
See [standalone archive writer](archive-writer.md) and
[experimental asynchronous detector](async-detector.md) for the implemented
contract and limitations. The synchronous path remains the default.

## Current source layout

The writer, acknowledgement coordinator and profiler now reside in
`meteor_graves/storage/` (`archive_writer.py`, `async_archive.py` and
`archive_timing.py`). Root-level module names remain compatibility aliases.
This is a layout-only change; the publication and acknowledgement contracts,
diagnostic schemas and historical validation scope are unchanged.

## Motivation

The documented 1.1.0 Pi observations reported 60 of 64 acquisition queue
blocks occupied and NPZ writes taking roughly 620–624 ms. At 192 kS/s and
2048 samples per block, 64 blocks represent about 0.683 s. The development
1.1.1 default of 512 blocks represents about 5.46 s and 8 MiB of IQ payload
when full (excluding object overhead). This absorbs temporary latency, not
a sustained throughput deficit.

The larger queue did not eliminate field overflows. The
[2026-12-23 acquisition stall audit](acquisition-stall-audit-20261223.md)
records seven associations with long writes and a deterministic baseline
reproduction. This supports proceeding with the bounded writer design,
not a claim of field validation or proof of the underlying storage cause.

## Proposed flow

Opt-in synchronous stage instrumentation is now implemented; see
[archive timing](archive-timing.md) for the diagnostic schema, test-only
CLI and measurement limits. It is not a writer implementation.

```text
receiver callback -> bounded IQ queue -> DSP / event segmentation
                                         |
                                   immutable archive jobs
                                         |
                                  bounded writer queue
                                         |
                               single archive writer -> disk
```

Preserve time order, deterministic naming, metadata and archive schemas.
A writer job owns finalized immutable arrays; do not share buffers that
the DSP can subsequently modify. Preserve atomic publication of each NPZ.
Define an explicit ordering/consistency policy for CSV event references and
their corresponding archive files; test interrupted writes.

Use a bounded capacity derived from measured archive size and storage
latency. Apply explicit backpressure or stop acquisition on saturation.
Never silently drop jobs, use an unbounded queue or delete original data.
Propagate writer failures to acquisition, preserve primary and secondary
errors, and account separately for IQ and unpersisted archive work.
Report queued/writing/completed/failed jobs and queue high-water marks,
write duration, free space and shutdown reason.

## Shutdown contract

Stop accepting IQ, drain already accepted blocks when safe, finalize the
DSP outputs, signal the writer to finish accepted jobs, join it and close
resources. A disk error or forced termination may prevent full drainage;
record what is known, and mark unquantifiable losses as unknown. Do not
report a clean shutdown if a required write failed.

## Acceptance criteria

- Reproduce the baseline scientific results and existing file schemas.
- Test deterministic slow writes, queue saturation, write exceptions,
  interruption and simultaneous failures.
- Demonstrate bounded memory and explicit loss/error accounting.
- Compare sustained Pi acquisition against the current synchronous writer
  under equivalent configuration and storage conditions.
- Document any format or ordering changes separately before deployment.

No campaign data should be used as a destructive migration test.
