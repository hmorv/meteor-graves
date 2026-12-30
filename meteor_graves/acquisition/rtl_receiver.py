"""Experimental, test-only bridge from the native RTL stream to Recorder."""
import copy
import time

from .contracts import AcquisitionError, SampleBlock
from .rtl_conditioning import DECIMATION, INPUT_RATE, OUTPUT_RATE, StreamingDecimator, normalize_u8_iq
from .rtlsdr_backend import NativeRTL, RTLStream


class RTLReceiver:
    """Continuously condition accepted native blocks; never invent loss counts.

    All queue accounting is native IQ pairs, not effective DSP samples.
    An observed transport or conditioning failure terminates the segment.
    There is no recovery/resume or assumption of verified ADC continuity.
    """
    fs = OUTPUT_RATE
    profile_writes = False

    def __init__(self, cfg, *, native=None):
        options = cfg["rtl"]
        self.native = native if native is not None else NativeRTL(
            options["library"], options["serial"],
            options.get("gain_tenths_db", 280), options.get("driver_build"),
        )
        try:
            self.stream = RTLStream(self.native, queue_blocks=cfg["queue_capacity_blocks"])
        except Exception as exc:
            try:
                self.native.close()
            except Exception as cleanup:
                raise exc from cleanup
            raise
        self.decimator = StreamingDecimator()
        self.q = self  # Recorder's read-only queue snapshot interface
        self.error = None
        self.started = False
        self.stopped = False
        self.native_processed = 0
        self.output_samples = 0
        self.first_center = self.last_center = None
        self.conditioning_seconds = 0.0
        self.min_offset = self.max_offset = None
        self.clock_reference = None
        self.grid_reference = None
        self.max_clock_offset_change = 0.0
        self.max_grid_residual = 0.0

    def source_metadata(self):
        meta = copy.deepcopy(self.native.metadata)
        meta.update(
            type="rtlsdr_experimental",
            queue_capacity_blocks=self.stream.queue_blocks,
            queue_sample_units="native_complex_pairs",
            controller_loss_counter_supported=False,
            controller_reported_lost_native_samples=None,
            unknown_controller_loss_possible=True,
            acquisition_scope="test_only_unverified_continuity",
            timestamp_basis="host callback end corrected by nominal FIR sample-center grid; USB latency unknown",
        )
        return meta

    def snapshot(self):
        s = self.stream.snapshot()
        return dict(
            depth=s["queue_depth"], capacity=s["queue_capacity_blocks"],
            peak_depth=s["queue_peak_depth"],
            pending_samples=None, peak_pending_samples=None,
            sample_units="native_complex_pairs",
            pending_native_samples=s["pending_native_samples"],
            peak_pending_native_samples=s["queue_peak_depth"] * s["native_buffer_bytes"] // 2,
            native_sample_rate=INPUT_RATE,
            native_transport=s,
            conditioning_native_samples=self.native_processed,
            conditioned_output_samples=self.output_samples,
            dequeued_unconditioned_native_samples=s["dequeued_native_samples"]-self.native_processed,
            first_input_center_index=self.first_center,
            last_input_center_index=self.last_center,
            conditioning_elapsed_s=self.conditioning_seconds,
            effective_end_offset_min_s=self.min_offset,
            effective_end_offset_max_s=self.max_offset,
            max_wall_minus_monotonic_change_s=(
                self.max_clock_offset_change if self.clock_reference is not None else None
            ),
            max_callback_grid_residual_s=(
                self.max_grid_residual if self.grid_reference is not None else None
            ),
        )

    @property
    def requires_process_exit(self):
        return self.stream.snapshot()["read_thread_alive"]

    def _capture_error(self):
        s = self.snapshot()
        native_error = s["native_transport"]["error"]
        if native_error and self.error is None:
            self.error = AcquisitionError(
                native_error["reason"], native_error["detail"],
                controller_reported_samples=None, internal_discarded_samples=None,
                pending_samples=None, loss_unknown=True, queue_snapshot=s,
            )
        elif self.error is not None:
            self.error.queue_snapshot = s
        return self.error

    def _condition(self, raw):
        begin = time.perf_counter()
        # Do not silently continue across a host wall-clock step. Smaller
        # drift/jitter is diagnostic only; no ADC timing claim.
        clock = raw.wall_stamp-raw.monotonic_stamp
        if self.clock_reference is None:
            self.clock_reference = clock
            self.grid_reference = (raw.end_index, raw.monotonic_stamp)
        self.max_clock_offset_change = max(self.max_clock_offset_change, abs(clock-self.clock_reference))
        if self.max_clock_offset_change >= 1.0:
            self.stream.fail("clock_discontinuity", "RTL host wall-minus-monotonic clock changed by at least one second")
            raise self._capture_error()
        residual = (raw.monotonic_stamp-self.grid_reference[1])-(raw.end_index-self.grid_reference[0])/INPUT_RATE
        self.max_grid_residual = max(self.max_grid_residual, abs(residual))
        b = self.decimator.process(normalize_u8_iq(raw.payload))
        if b.input_end_index != raw.end_index or not len(b.samples):
            raise RuntimeError("Unexpected conditioned block count/index")
        center = b.first_input_center_index
        if self.last_center is not None and center != self.last_center + DECIMATION:
            raise RuntimeError("Conditioned sample-center discontinuity")
        offset = b.effective_end_offset_s
        if self.first_center is None:
            self.first_center = center
        self.last_center = center + (len(b.samples)-1)*DECIMATION
        self.min_offset = offset if self.min_offset is None else min(self.min_offset, offset)
        self.max_offset = offset if self.max_offset is None else max(self.max_offset, offset)
        self.native_processed += len(raw.payload)//2
        self.output_samples += len(b.samples)
        self.conditioning_seconds += time.perf_counter()-begin
        # Apply the same offset to both clocks. None means unavailable
        # controller loss count, never an exact zero.
        return SampleBlock(b.samples, raw.wall_stamp+offset, None, raw.monotonic_stamp+offset)

    def blocks(self, stop_requested=None):
        if self.started or self.stopped:
            raise RuntimeError("RTL receiver is single-use")
        self.started = True
        self.stream.start()
        last_activity = time.monotonic()
        while True:
            if stop_requested and stop_requested() and not self.stopped:
                self.stop()
            error = self._capture_error()
            if error is not None:
                raise error
            raw = self.stream.take(timeout=0 if self.stopped else 0.1)
            if raw is not None:
                last_activity = raw.monotonic_stamp
                try:
                    block = self._condition(raw)
                except AcquisitionError:
                    raise
                except Exception as exc:
                    self.stream.fail("conditioning_error", repr(exc))
                    raise self._capture_error() from exc
                yield block
            elif self.stopped:
                if not self.output_samples:
                    self.stream.fail("no_conditioned_samples", "No effective IQ samples were produced")
                    raise self._capture_error()
                return
            elif time.monotonic()-last_activity >= 2.0:
                self.stream.fail("callback_timeout", "No new RTL callback within two seconds")
                raise self._capture_error()

    def stop(self):
        if not self.stopped:
            self.stopped = True
            self.stream.stop()
        self._capture_error()
        if self.requires_process_exit:
            raise RuntimeError("RTL native thread still active after stop")

    def close(self):
        self.stream.close()
