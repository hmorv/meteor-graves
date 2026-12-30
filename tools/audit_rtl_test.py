#!/usr/bin/env python3
"""Read-only integrity check of a finite experimental RTL recorder session."""
import argparse
import csv
import json
import math
from pathlib import Path
import zipfile

import numpy as np

from rtl_conditioning import DECIMATION, FILTER_LENGTH, INPUT_RATE, OUTPUT_RATE, GROUP_DELAY_INPUT_SAMPLES


def require(condition, message):
    if not condition:
        raise ValueError(message)


def endurance_duration(meta, records, native_samples):
    """Check declared bounded mode and nominal-duration plausibility, not RF continuity."""
    source = meta["source"]
    markers = [r for r in records if r["type"] == "rtl_endurance_duration_reached"]
    if "rtl_endurance_test" not in source:
        require(not markers, "Unexpected endurance duration marker")
        return None
    mode = source["rtl_endurance_test"]
    require(isinstance(mode, dict) and type(mode.get("schema_version")) is int
            and mode["schema_version"] == 1 and type(mode.get("maximum_seconds")) is int
            and mode["maximum_seconds"] in (1800, 21600), "Invalid RTL endurance metadata")
    requested = mode.get("requested_seconds")
    require(type(requested) in (float, int) and math.isfinite(requested)
            and 60 < requested <= mode["maximum_seconds"],
            "Invalid requested endurance duration")
    require(meta.get("archive_writer", {}).get("mode") == "async_experimental",
            "Endurance test requires asynchronous archive metadata")
    require(len(markers) == 1 and markers[0].get("requested_seconds") == requested,
            "Missing or inconsistent endurance duration marker")
    elapsed = markers[0].get("elapsed_seconds")
    require(type(elapsed) in (float, int) and math.isfinite(elapsed)
            and requested <= elapsed <= requested + 2.0,
            "Endurance duration limit was not reached within its timing tolerance")
    nominal = native_samples / INPUT_RATE
    tolerance = max(0.5, requested * 0.001)
    require(abs(nominal - requested) <= tolerance,
            "Endurance nominal native duration outside plausibility tolerance")
    return dict(schema_version=1, requested_seconds=requested,
                duration_limit_elapsed_seconds=elapsed, nominal_native_seconds=nominal,
                nominal_minus_requested_seconds=nominal-requested,
                nominal_duration_tolerance_seconds=tolerance)


def audit(session):
    root = Path(session)
    meta = json.loads((root/"session.json").read_text(encoding="utf-8"))
    require(meta.get("version") == "1.3.0-rtl-dev" and meta.get("experimental_test") is True
            and meta.get("scientific_admission") is False and meta.get("simulation") is False,
            "Not an explicit experimental RTL recording")
    require(meta["source"]["type"] == "rtlsdr_experimental"
            and meta["source"]["controller_loss_counter_supported"] is False,
            "Missing explicit RTL source capability")
    require((meta["sample_rate"], meta["fft_size"], meta["hop_samples"]) == (OUTPUT_RATE, 16384, 4096),
            "Unexpected effective rate/FFT/hop")
    raw = (root/"health.jsonl").read_bytes()
    require(raw.endswith(b"\n"), "Incomplete health log")
    records = [json.loads(line) for line in raw.splitlines()]
    require(bool(records) and records[0]["type"] == "start" and records[-1]["type"] == "stop",
            "Missing start or terminal stop")
    stop = records[-1]
    require(stop["reason"] == "duration_limit", "Test did not reach the requested duration")
    require(not any(r["type"] in ("error", "acquisition_loss", "gap", "receiver_stop_failure",
                                  "clock_discontinuity", "stop") for r in records[:-1]),
            "Detected acquisition error or discontinuity")
    for record in records:
        require(record.get("scientific_admission") is False and
                record.get("controller_loss_counter_supported") is False,
                "Missing test-only capability in health record")
        if record["type"] in ("archive", "stop"):
            for name in ("lost_samples", "controller_reported_lost_samples", "internal_discarded_samples"):
                require(name in record and record[name] is None, f"Unsupported effective loss field not null: {name}")
    q = stop["queue"]
    t = q["native_transport"]
    require(t["read_returned"] is True and t["read_thread_alive"] is False
            and t["error"] is None and t["native_read_rc"] == t["native_cancel_rc"] == 0,
            "Native read/cancellation did not finish cleanly")
    require(t["controller_reported_lost_native_samples"] is None and
            t["controller_loss_counter_supported"] is False, "Controller loss count must remain unknown")
    for key in ("pending_native_samples", "rejected_native_samples", "malformed_unpaired_or_empty_bytes"):
        require(t[key] == 0, f"Unexpected native transport count: {key}")
    n = t["accepted_native_samples"]
    endurance = endurance_duration(meta, records, n)
    out = q["conditioned_output_samples"]
    require(n == t["dequeued_native_samples"] == q["conditioning_native_samples"]
            and t["received_complete_native_samples"] == n + t["post_stop_unaccepted_native_samples"]
            and q["dequeued_unconditioned_native_samples"] == 0,
            "Native acceptance/conditioning conservation failure")
    require(out > 0 and out == max(0, (n-FILTER_LENGTH)//DECIMATION+1), "Incorrect conditioned output count")
    require(q["first_input_center_index"] == GROUP_DELAY_INPUT_SAMPLES and
            q["last_input_center_index"] == GROUP_DELAY_INPUT_SAMPLES + (out-1)*DECIMATION,
            "Conditioned sample center range mismatch")
    with (root/"events.csv").open(newline="", encoding="utf-8") as f:
        events = list(csv.DictReader(f))
    require(len(events) == stop["events"], "Event CSV and stop count differ")
    event_names = [f"E{i:06d}.npz" for i in range(1,len(events)+1)]
    require([r["spectrogram"] for r in events] == ["events/"+name for name in event_names] and
            [r["event_id"]+".npz" for r in records if r["type"]=="event_archive"] == event_names,
            "Event acknowledgement inventory mismatch")
    archives = [r for r in records if r["type"] == "archive"]
    spectral_names = [f"S{i:06d}.npz" for i in range(1,len(archives)+1)]
    require(bool(archives) and [r["file"] for r in archives] == spectral_names, "Spectral index mismatch")
    for folder,names in (("spectra", spectral_names), ("events",event_names)):
        require(sorted(p.name for p in (root/folder).iterdir()) == names, f"{folder} inventory differs")
        for name in names:
            with zipfile.ZipFile(root/folder/name) as z:
                require(z.testzip() is None, f"CRC failure: {name}")
    if "archive_writer" in meta:
        a = stop["async_archive"]
        w = a["writer"]
        count = len(archives)+len(events)
        require(w["state"]=="closed" and w["accepted"]==w["completed"]==a["indexed"]==count
                and a["indexed_events"]==len(events) and a["indexed_spectra"]==len(archives)
                and all(w[k]==0 for k in ("failed","cancelled","rejected_capacity","rejected_state","queued","in_flight"))
                and not a["pending_metadata"] and a["unindexed_completed"]==0
                and a["metadata_failure"] is None and a["rejected"] is None,
                "Async writer accounting failure")
    else:
        require("async_archive" not in stop, "Unexpected async summary")
    first = t["first_accepted_callback_wall_unix_s"] - (
        t["native_buffer_bytes"]//2-GROUP_DELAY_INPUT_SAMPLES)/INPUT_RATE + meta["fft_size"]/2/OUTPUT_RATE
    frames=valid=0
    hop=meta["hop_samples"]/OUTPUT_RATE
    for row in archives:
        with np.load(root/"spectra"/row["file"], allow_pickle=False) as a:
            times=a["utc_unix"]
            size=len(times)
            require(size>0 and times.ndim==1 and size==row["frames"]
                    and a["power_db_x10"].shape==(size,len(a["doppler_axis_hz"]))
                    and a["valid"].shape==(size,) and a["segment"].shape==(size,)
                    and np.all(a["segment"]==0) and int(a["valid"].sum())==row["valid_frames"],
                    "Spectral array/health mismatch")
            expected=first+(frames+np.arange(size))*hop
            require(np.allclose(times,expected,rtol=0,atol=1e-6),"Unexpected nominal frame grid")
            frames+=size
            valid+=int(a["valid"].sum())
    require(frames==max(0,(out-meta["fft_size"])//meta["hop_samples"]+1),
            "Spectral frames do not match complete FFT windows")
    result = {
        "status":"rtl_test_integrity_ok",
        "session":root.name,
        "scientific_admission":False,
        "controller_reported_lost_native_samples":None,
        "native_samples_conditioned":n,
        "conditioned_samples":out,
        "nominal_conditioned_seconds":out/OUTPUT_RATE,
        "spectral_archives":len(archives),
        "frames":frames,
        "initialized_frames":valid,
        "nominal_initialized_frame_seconds":valid*hop,
        "candidate_records":len(events),
        "queue_peak_blocks":q["peak_depth"],
        "queue_capacity_blocks":q["capacity"],
        "conditioning_wall_to_nominal_ratio":q["conditioning_elapsed_s"]/(n/INPUT_RATE),
        "detector_wall_to_nominal_ratio":stop["processing_realtime_ratio"],
        "scope":"test-only archive integrity and nominal sample grid; neither continuity, RF calibration nor scientific exposure verified",
    }

    if endurance is not None:
        w = stop["async_archive"]["writer"]
        depths = [r["queue"]["depth"] for r in archives]
        endurance.update(
            archive_sampled_queue_depth_max=max(depths),
            archive_sampled_queue_depth_first=depths[0],
            archive_sampled_queue_depth_last=depths[-1],
            writer_peak_jobs=w["peak_jobs"], writer_max_jobs=w["max_jobs"],
            writer_max_write_seconds=w["max_write_s"],
            free_gib_min_after_archive=min(r["free_gib_after"] for r in archives),
            combined_processing_wall_to_nominal_ratio=(
                result["conditioning_wall_to_nominal_ratio"] +
                result["detector_wall_to_nominal_ratio"]),
            max_host_clock_offset_change_s=q["max_wall_minus_monotonic_change_s"],
            max_callback_grid_residual_s=q["max_callback_grid_residual_s"],
        )
        result["endurance"] = endurance
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("session",type=Path)
    try:
        print(json.dumps(audit(p.parse_args().session),indent=2,allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as exc:
        p.exit(1,f"RTL test audit failed: {exc}\n")


if __name__ == "__main__":
    main()
