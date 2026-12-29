#!/usr/bin/env python3
"""Short, standalone live RTL-SDR transport/conditioning diagnostic.

No observation archives, no detector, no scientific or RF qualification.
Use an external timeout to guard against a hung native USB operation.
"""
import argparse
import json
import math
import os
import signal
import sys
import threading
import time

import numpy as np

from rtl_conditioning import (
    DECIMATION, FILTER_LENGTH, INPUT_RATE, OUTPUT_RATE, StreamingDecimator,
    normalize_u8_iq,
)
from rtlsdr_backend import NativeRTL, RTLStream


def diagnose(native, seconds, *, stop_requested=None, stall_timeout=2.0,
             stop_timeout=5.0, queue_blocks=16, buffer_count=12,
             buffer_bytes=131072):
    """Own a configured native device; run one finite diagnostic and close."""
    try:
        for label, value in (("Duration", seconds), ("Stall timeout", stall_timeout),
                             ("Stop timeout", stop_timeout)):
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{label} must be finite and positive")
        stream = RTLStream(native, queue_blocks=queue_blocks, buffer_count=buffer_count,
                           buffer_bytes=buffer_bytes)
    except Exception as exc:
        # No worker has been started. The caller handed over the device.
        try:
            native.close()
        except Exception as cleanup:
            raise exc from cleanup
        raise
    decimator = StreamingDecimator()
    processed = outputs = rail_codes = 0
    power = conditioning_seconds = 0.0
    first_center = last_center = None
    min_offset = max_offset = None
    clock_reference = None
    max_clock_offset_change = 0.0
    max_callback_grid_residual = 0.0
    grid_reference = None
    interrupted = False
    close_error = None

    def consume(raw):
        nonlocal processed, outputs, rail_codes, power, conditioning_seconds
        nonlocal first_center, last_center, min_offset, max_offset
        nonlocal clock_reference, max_clock_offset_change, grid_reference
        nonlocal max_callback_grid_residual
        start = time.perf_counter()
        block = decimator.process(normalize_u8_iq(raw.payload))
        if block.input_end_index != raw.end_index:
            raise RuntimeError("Raw sample accounting discontinuity")
        count = len(block.samples)
        if count:
            center = block.first_input_center_index
            if last_center is not None and center != last_center + DECIMATION:
                raise RuntimeError("Conditioned sample-center discontinuity")
            if first_center is None:
                first_center = center
            last_center = center + (count - 1) * DECIMATION
            offset = block.effective_end_offset_s
            min_offset = offset if min_offset is None else min(min_offset, offset)
            max_offset = offset if max_offset is None else max(max_offset, offset)
            power += float(np.sum(np.abs(block.samples)**2, dtype=np.float64))
        codes = np.frombuffer(raw.payload, dtype=np.uint8)
        rail_codes += int(np.count_nonzero((codes == 0) | (codes == 255)))
        clock_offset = raw.wall_stamp - raw.monotonic_stamp
        if clock_reference is None:
            clock_reference = clock_offset
            grid_reference = (raw.end_index, raw.monotonic_stamp)
        max_clock_offset_change = max(max_clock_offset_change, abs(clock_offset-clock_reference))
        grid_residual = ((raw.monotonic_stamp-grid_reference[1])
                         - (raw.end_index-grid_reference[0])/INPUT_RATE)
        max_callback_grid_residual = max(max_callback_grid_residual, abs(grid_residual))
        processed += len(raw.payload) // 2
        outputs += count
        conditioning_seconds += time.perf_counter() - start

    begin = time.monotonic()
    acquisition_end = begin
    try:
        stream.start()
        deadline = begin + seconds
        last_activity = begin
        while stream.error is None:
            now = time.monotonic()
            if stop_requested is not None and stop_requested():
                interrupted = True
                break
            if now >= deadline:
                break
            block = stream.take(timeout=min(0.1, deadline-now))
            if block is not None:
                last_activity = block.monotonic_stamp
                consume(block)
            elif stream.error is None and time.monotonic()-last_activity >= stall_timeout:
                stream.fail("callback_timeout", "No new callback block received within the stall budget")
        acquisition_end = time.monotonic()
    except Exception as exc:
        stream.fail("consumer_error", repr(exc))
        acquisition_end = time.monotonic()
    finally:
        try:
            stream.stop(timeout=stop_timeout)
            # On controlled cancellation finish the already accepted prefix,
            # without padding or accepting data after the stop boundary.
            while stream.error is None:
                block = stream.take(timeout=0)
                if block is None:
                    break
                consume(block)
        except Exception as exc:
            stream.fail("shutdown_error", repr(exc))
        try:
            stream.close()
        except Exception as exc:
            close_error = repr(exc)

    states = stream.snapshot()
    expected = max(0, (processed - FILTER_LENGTH) // DECIMATION + 1)
    count_ok = (
        states["received_complete_native_samples"] ==
        states["accepted_native_samples"] + states["rejected_native_samples"] +
        states["post_stop_unaccepted_native_samples"]
        and states["accepted_native_samples"] ==
        states["dequeued_native_samples"] + states["pending_native_samples"]
        and outputs == expected
        and states["dequeued_native_samples"] >= processed
    )
    complete = (
        states["error"] is None and close_error is None and not interrupted
        and count_ok and processed > 0 and outputs > 0
        and states["accepted_native_samples"] == processed
        and states["read_returned"] and states["native_cancel_rc"] == 0
    )
    return {
        "schema_version": 1,
        "status": "diagnostic_complete" if complete else "diagnostic_failed",
        "scope": "live transport and digital conditioning only; not a scientific recording",
        "source": native.metadata,
        "requested_duration_s": seconds,
        "acquisition_loop_wall_seconds": acquisition_end - begin,
        "total_wall_seconds": time.monotonic() - begin,
        "interrupted": interrupted,
        "transport": states,
        "close_error": close_error,
        "processing": {
            "processed_native_samples": processed,
            "dequeued_unprocessed_native_samples": states["dequeued_native_samples"] - processed,
            "unprocessed_accepted_native_samples": states["accepted_native_samples"] - processed,
            "output_complex_samples": outputs,
            "expected_output_complex_samples_for_processed_prefix": expected,
            "accounting_consistent": count_ok,
            "processed_nominal_native_seconds": processed / INPUT_RATE,
            "processed_nominal_to_requested_duration_ratio": processed / INPUT_RATE / seconds,
            "conditioned_nominal_seconds": outputs / OUTPUT_RATE,
            "first_input_center_index": first_center,
            "last_input_center_index": last_center,
            "effective_end_offset_min_s": min_offset,
            "effective_end_offset_max_s": max_offset,
            "conditioning_and_metrics_wall_seconds": conditioning_seconds,
            "conditioning_wall_to_processed_nominal_ratio": (
                conditioning_seconds / (processed / INPUT_RATE) if processed else None
            ),
            "output_rms_normalized": (power / outputs)**0.5 if outputs else None,
            "adc_rail_code_fraction": rail_codes / (2 * processed) if processed else None,
            "max_wall_minus_monotonic_change_s": max_clock_offset_change if processed else None,
            "max_callback_grid_residual_s": max_callback_grid_residual if processed else None,
        },
        "timing_scope": "callback arrival times; no calibrated ADC timestamps, USB latency or NTP claim",
        "loss_scope": "native callback sample count is not an ADC sequence counter; unknown USB loss is not quantified",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, help="Explicit path to the compatible native library")
    parser.add_argument("--serial", required=True, help="Exact USB serial (preserve leading zeroes)")
    parser.add_argument("--driver-build", help="User-reported source tag/commit; not independently verified")
    parser.add_argument("--gain-tenths-db", type=int, default=280)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--queue-blocks", type=int, default=16)
    parser.add_argument("--buffer-count", type=int, default=12)
    parser.add_argument("--buffer-bytes", type=int, default=131072)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 60:
        parser.error("--seconds must be between 1 and 60 for this short diagnostic")
    if not 1 <= args.queue_blocks <= 128 or not 2 <= args.buffer_count <= 32:
        parser.error("Invalid native/application queue capacities")
    if not 16384 <= args.buffer_bytes <= 262144 or args.buffer_bytes % 16384:
        parser.error("Buffer size must be a multiple of 16384 (16384..262144)")
    stop_event = threading.Event()

    def request_stop(_signum, _frame):
        stop_event.set()

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)
    try:
        native = NativeRTL(args.library, args.serial, args.gain_tenths_db, args.driver_build)
        result = diagnose(native, args.seconds, stop_requested=stop_event.is_set,
                          queue_blocks=args.queue_blocks, buffer_count=args.buffer_count,
                          buffer_bytes=args.buffer_bytes)
    except Exception as exc:
        # A failed NativeRTL constructor performs its own cleanup. Diagnose
        # owns an opened receiver and never closes a still-running read.
        result = {"schema_version": 1, "status": "diagnostic_failed",
                  "error": repr(exc),
                  "chained_error": repr(exc.__cause__) if exc.__cause__ else None}
    print(json.dumps(result, indent=2, allow_nan=False), flush=True)
    if result.get("transport", {}).get("read_thread_alive"):
        # A native callback may still enter Python. Avoid interpreter
        # finalization with that thread alive. The OS releases process-owned
        # resources; this is a failure, not a graceful device shutdown.
        sys.stderr.flush()
        os._exit(1)
    return 0 if result["status"] == "diagnostic_complete" else 1


if __name__ == "__main__":
    sys.exit(main())
