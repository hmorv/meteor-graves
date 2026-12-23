#!/usr/bin/env python3
"""Read closed detector health logs to investigate synchronous write stalls."""
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys


def finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Invalid {name}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Invalid {name}")
    return value


def utc_seconds(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset().total_seconds() != 0:
        raise ValueError("Require explicit UTC timestamps")
    return dt.timestamp()


def read_session(path):
    path = Path(path)
    meta_raw = (path / "session.json").read_bytes()
    health_raw = (path / "health.jsonl").read_bytes()
    meta = json.loads(meta_raw)
    if not health_raw.endswith(b"\n"):
        raise ValueError("Incomplete health log")
    rows = [json.loads(line) for line in health_raw.splitlines()]
    if meta.get("version") != "1.1.1" or meta.get("simulation") is not False:
        raise ValueError("Require real detector 1.1.1 session metadata")
    if not rows or rows[-1]["type"] != "stop" or sum(r["type"] == "stop" for r in rows) != 1:
        raise ValueError("Require closed session with exactly one terminal stop")
    if any(r["type"] == "clock_discontinuity" for r in rows):
        raise ValueError("Clock discontinuity: temporal association is unreliable")
    stamps = [utc_seconds(r["utc"]) for r in rows]
    if any(b < a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("Non-monotonic health timestamps")
    fs = finite_number(meta["sample_rate"], "sample_rate")
    cap = meta["queue_capacity_blocks"]
    if fs <= 0 or type(cap) is not int or cap <= 0:
        raise ValueError("Invalid sample rate or effective queue capacity")
    writes = []
    overflows = []
    for i, row in enumerate(rows):
        if row["type"] in ("archive", "event_archive"):
            duration = finite_number(row["write_duration_s"], "write duration")
            writes.append(dict(kind=row["type"], identifier=row.get("file", row.get("event_id")),
                               completed_health_utc=row["utc"], duration_s=duration,
                               _stamp=stamps[i], _index=i))
        if row["type"] == "acquisition_loss" and row.get("reason") == "queue_overflow":
            q = row["queue"]
            if q["capacity"] != cap or q["depth"] != cap:
                raise ValueError("Inconsistent overflow queue snapshot")
            queued = finite_number(q["pending_samples"], "pending_samples")
            rejected = finite_number(row["internal_discarded_samples"], "rejected samples")
            if type(queued) is not int or type(rejected) is not int or queued <= 0 or rejected <= 0:
                raise ValueError("Invalid overflow sample counts")
            span = queued / fs
            # This is observed queued IQ duration at failure, not a measured stall threshold.
            prior = [w for w in writes if stamps[i] - w["_stamp"] <= 60]
            slow = [w for w in prior if w["duration_s"] >= span]
            def public(w):
                return {**{k: v for k, v in w.items() if not k.startswith("_")},
                        "seconds_before_loss_health": stamps[i] - w["_stamp"]}
            overflows.append(dict(loss_health_utc=row["utc"], queue_capacity_blocks=cap,
                                  pending_samples=queued, rejected_samples=rejected,
                                  queued_iq_seconds=span,
                                  preceding_writes=[public(w) for w in prior],
                                  preceding_writes_at_least_queued_iq_duration=[public(w) for w in slow]))
    stats = {}
    for kind in ("archive", "event_archive"):
        values = sorted(w["duration_s"] for w in writes if w["kind"] == kind)
        stats[kind] = dict(count=len(values),
                           median_s=statistics.median(values) if values else None,
                           p95_nearest_rank_s=values[math.ceil(.95 * len(values))-1] if values else None,
                           max_s=max(values) if values else None)
    if not stats["archive"]["count"]:
        raise ValueError("No spectral archive timing records")
    if path.joinpath("session.json").read_bytes() != meta_raw or path.joinpath("health.jsonl").read_bytes() != health_raw:
        raise ValueError("Inputs changed during analysis")
    return dict(session_id=path.name, detector_version=meta["version"],
                sample_rate=fs, queue_capacity_blocks=cap,
                source_sha256={"session.json": hashlib.sha256(meta_raw).hexdigest(),
                               "health.jsonl": hashlib.sha256(health_raw).hexdigest()},
                write_latency=stats, stop_reason=rows[-1]["reason"],
                overflows=overflows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, action="append", type=Path)
    parser.add_argument("--closed-copy", required=True, action="store_true")
    args = parser.parse_args()
    try:
        paths = [p.resolve() for p in args.session]
        if len({p.name for p in paths}) != len(paths):
            raise ValueError("Duplicate session identity")
        sessions = [read_session(p) for p in paths]
        report = dict(schema_version=1,
                      scope="Health-log association only; not causal timing or raw archive verification",
                      lookback_seconds=60, sessions=sessions)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"Acquisition diagnostic failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
