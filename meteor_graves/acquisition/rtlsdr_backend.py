"""Experimental native RTL-SDR transport, deliberately independent of Recorder.

The legacy librtlsdr async callback contains bytes, length and context, but
no controller-loss counter. This module is NOT an acquisition.Receiver:
it must not supply a fabricated zero to the Airspy-oriented SampleBlock.
"""
import ctypes as C
from collections import deque
import hashlib
from pathlib import Path
import threading
import time
from typing import NamedTuple

from .rtl_conditioning import INPUT_RATE, OUTPUT_RATE, conditioning_metadata

CENTER_HZ = 143_040_000
CALLBACK = C.CFUNCTYPE(None, C.POINTER(C.c_ubyte), C.c_uint32, C.c_void_p)
TUNERS = {5: "R820T", 6: "R828D"}


class RTLDriverError(RuntimeError):
    pass


class NativeRTL:
    """Open one explicitly selected receiver using an explicit library file."""

    def __init__(self, library, serial, gain_tenths_db=280, driver_build=None):
        if not isinstance(serial, str) or not serial or "\x00" in serial:
            raise ValueError("A nonempty exact USB serial is required")
        if type(gain_tenths_db) is not int or not 0 <= gain_tenths_db <= 600:
            raise ValueError("Manual gain must be integer tenths of dB (0..600)")
        path = Path(library).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("Supply the path to the native librtlsdr file")
        fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
        self.lib = C.CDLL(str(path))
        self.dev = C.c_void_p()
        self.closed = False
        p = C.c_void_p
        u = C.c_uint32
        i = C.c_int
        chars = C.POINTER(C.c_char)
        for name, result, args in (
            ("get_device_count", u, []),
            ("get_device_usb_strings", i, [u, chars, chars, chars]),
            ("open", i, [C.POINTER(p), u]),
            ("close", i, [p]),
            ("get_usb_strings", i, [p, chars, chars, chars]),
            ("get_tuner_type", i, [p]),
            ("get_tuner_gains", i, [p, C.POINTER(i)]),
            ("set_bias_tee", i, [p, i]),
            ("set_direct_sampling", i, [p, i]),
            ("get_direct_sampling", i, [p]),
            ("set_agc_mode", i, [p, i]),
            ("set_tuner_gain_mode", i, [p, i]),
            ("set_tuner_gain", i, [p, i]),
            ("get_tuner_gain", i, [p]),
            ("set_freq_correction", i, [p, i]),
            ("get_freq_correction", i, [p]),
            ("set_sample_rate", i, [p, u]),
            ("get_sample_rate", u, [p]),
            ("set_center_freq", i, [p, u]),
            ("get_center_freq", u, [p]),
            ("reset_buffer", i, [p]),
            ("read_async", i, [p, CALLBACK, p, u, u]),
            ("cancel_async", i, [p]),
        ):
            fn = self._fn(name)
            fn.argtypes = args
            fn.restype = result
        # Fail closed on ambiguous or inaccessible enumeration. Verify the
        # selected identity again after opening because enumeration can change.
        matches = []
        for index in range(self._fn("get_device_count")()):
            identity = self._strings("get_device_usb_strings", index)
            if identity["serial"] == serial:
                matches.append(index)
        if len(matches) != 1:
            raise RTLDriverError(f"Expected exactly one matching USB serial; found {len(matches)}")
        try:
            self._check("open", self._fn("open")(C.byref(self.dev), matches[0]))
            if not self.dev:
                raise RTLDriverError("Driver returned a null device handle")
            identity = self._strings("get_usb_strings", self.dev)
            if identity["serial"] != serial:
                raise RTLDriverError("USB serial changed between enumeration and open")
            tuner = self._get("get_tuner_type")
            if tuner not in TUNERS:
                raise RTLDriverError(f"Experimental R820T/R828D path does not accept tuner {tuner}")
            n = self._get("get_tuner_gains", None)
            if not 1 <= n <= 256:
                raise RTLDriverError(f"Invalid supported gain count: {n}")
            values = (i * n)()
            if self._get("get_tuner_gains", values) != n:
                raise RTLDriverError("Supported gain count changed")
            gains = list(values)
            if gain_tenths_db not in gains:
                raise RTLDriverError(f"Exact gain unsupported; available tenths of dB: {gains}")
            controls = {}
            # Receive-only diagnostic; never deliberately enable bias power.
            for name, value in (("set_bias_tee", 0), ("set_agc_mode", 0),
                                ("set_tuner_gain_mode", 1)):
                self._set(name, value)
                controls[name] = value
            if self._get("get_direct_sampling") != 0:
                self._set("set_direct_sampling", 0)
            if self._get("get_direct_sampling") != 0:
                raise RTLDriverError("Direct sampling is not disabled")
            if self._get("get_freq_correction") != 0:
                self._set("set_freq_correction", 0)
            if self._get("get_freq_correction") != 0:
                raise RTLDriverError("Frequency correction readback is not zero")
            self._set("set_sample_rate", INPUT_RATE)
            self._set("set_center_freq", CENTER_HZ)
            self._set("set_tuner_gain", gain_tenths_db)
            rate = self._get("get_sample_rate")
            center = self._get("get_center_freq")
            gain = self._get("get_tuner_gain")
            if (rate, center, gain) != (INPUT_RATE, CENTER_HZ, gain_tenths_db):
                raise RTLDriverError(f"Unexpected rate/frequency/gain readback: {rate}/{center}/{gain}")
            self._set("reset_buffer")
            self.metadata = {
                "type": "rtlsdr_experimental_diagnostic",
                "usb": identity,
                "device_index_at_open": matches[0],
                "tuner": TUNERS[tuner],
                "library_path": str(path),
                "library_sha256": fingerprint,
                "driver_build_user_reported": driver_build,
                "sample_rate_requested": INPUT_RATE,
                "sample_rate_driver_readback": rate,
                "effective_sample_rate_nominal": OUTPUT_RATE,
                "center_hz_requested": CENTER_HZ,
                "center_hz_driver_readback": center,
                "gain_mode_requested": "manual",
                "gain_tenths_db_requested": gain_tenths_db,
                "gain_tenths_db_driver_readback": gain,
                "supported_gain_tenths_db": gains,
                "frequency_correction_ppm_driver_readback": 0,
                "direct_sampling_driver_readback": 0,
                "acknowledged_controls": controls,
                "controller_loss_counter_supported": False,
                "controller_reported_lost_native_samples": None,
                "conditioning": conditioning_metadata(),
                "readback_scope": "driver values, not independently calibrated RF/clock measurements",
            }
        except BaseException as exc:
            try:
                self.close()
            except Exception as cleanup:
                raise exc from cleanup
            raise

    def _fn(self, name):
        return getattr(self.lib, "rtlsdr_" + name)

    @staticmethod
    def _check(name, result):
        if result != 0:
            raise RTLDriverError(f"rtlsdr_{name} returned {result}")

    def _strings(self, name, argument):
        buffers = [C.create_string_buffer(256) for _ in range(3)]
        self._check(name, self._fn(name)(argument, *buffers))
        # Invalid/empty serials cannot establish a device identity.
        strings = [b.value.decode("utf-8", errors="strict") for b in buffers]
        if not strings[2]:
            raise RTLDriverError("Device has an empty USB serial")
        return dict(zip(("manufacturer", "product", "serial"), strings))

    def _get(self, name, *args):
        return self._fn(name)(self.dev, *args)

    def _set(self, name, *args):
        self._check(name, self._get(name, *args))

    def read_async(self, callback, buffer_count, buffer_bytes):
        return self._get("read_async", callback, None, buffer_count, buffer_bytes)

    def cancel_async(self):
        return self._get("cancel_async")

    def close(self):
        if not self.closed:
            self.closed = True
            if self.dev:
                dev, self.dev = self.dev, C.c_void_p()
                self._check("close", self._fn("close")(dev))


class RawBlock(NamedTuple):
    payload: bytes
    wall_stamp: float
    monotonic_stamp: float
    end_index: int   # cumulative accepted native pairs, not ADC sample counter


class RTLStream:
    """Single-use bounded callback transport, with fail-closed anomalies.

    The native thread only copies complete fixed-size callback buffers.
    No normalization, FIR, disk writes or native cancellation in callbacks.
    All counters are in native complex sample pairs unless labelled bytes.
    A stop may allow in-flight callbacks to finish; close is forbidden
    until the native read thread has returned.
    """

    def __init__(self, native, *, queue_blocks=16, buffer_count=12,
                 buffer_bytes=131072):
        if type(queue_blocks) is not int or not 1 <= queue_blocks <= 128:
            raise ValueError("Queue capacity must be 1..128 blocks")
        if type(buffer_count) is not int or not 2 <= buffer_count <= 32:
            raise ValueError("Native buffer count must be 2..32")
        if (type(buffer_bytes) is not int or not 16384 <= buffer_bytes <= 262144
                or buffer_bytes % 16384):
            raise ValueError("Buffer bytes must be a multiple of 16384 (16384..262144)")
        self.native = native
        self.queue_blocks = queue_blocks
        self.buffer_count = buffer_count
        self.buffer_bytes = buffer_bytes
        self._condition = threading.Condition()
        self._queue = deque()
        self._thread = None
        self._stop = False
        self._done = False
        self._closed = False
        self._cb = CALLBACK(self._callback)
        self.error = None
        self.native_read_rc = None
        self.cancel_rc = None
        self.cancel_attempts = 0
        self.received = 0
        self.accepted = 0
        self.dequeued = 0
        self.rejected = 0
        self.after_stop = 0
        self.malformed_bytes = 0
        self.callback_count = 0
        self.peak_depth = 0
        self.first_callback = None
        self.last_callback = None
        self.max_callback_interval = None

    def _fail_locked(self, reason, detail):
        if self.error is None:
            self.error = {"reason": reason, "detail": detail}
        self._condition.notify_all()

    def fail(self, reason, detail):
        with self._condition:
            self._fail_locked(reason, detail)

    def _callback(self, buf, length, _ctx):
        mono, wall = time.monotonic(), time.time()
        with self._condition:
            self.callback_count += 1
            if length <= 0 or length % 2:
                self.malformed_bytes += length
                self._fail_locked("malformed_callback", f"Invalid native byte count: {length}")
                return
            pairs = length // 2
            self.received += pairs
            if self._stop:
                self.after_stop += pairs
                return
            if self.error is not None:
                self.rejected += pairs
                return
            if length != self.buffer_bytes or not buf:
                self.rejected += pairs
                self._fail_locked("malformed_callback", f"Unexpected native callback length/pointer: {length}")
                return
            if len(self._queue) >= self.queue_blocks:
                self.rejected += pairs
                self._fail_locked("queue_overflow", "Native IQ queue is full; aborting continuous segment")
                return
            try:
                payload = C.string_at(buf, length)
                end = self.accepted + pairs
                self._queue.append(RawBlock(payload, wall, mono, end))
                self.accepted = end
                self.peak_depth = max(self.peak_depth, len(self._queue))
                if self.first_callback is None:
                    self.first_callback = (wall, mono)
                if self.last_callback is not None:
                    interval = mono - self.last_callback[1]
                    self.max_callback_interval = max(self.max_callback_interval or 0, interval)
                self.last_callback = (wall, mono)
                self._condition.notify_all()
            except BaseException as exc:
                self.rejected += pairs
                self._fail_locked("callback_error", repr(exc))

    def _read(self):
        try:
            rc = self.native.read_async(self._cb, self.buffer_count, self.buffer_bytes)
            with self._condition:
                self.native_read_rc = rc
                if rc != 0:
                    self._fail_locked("native_read_error", f"rtlsdr_read_async returned {rc}")
                elif not self._stop:
                    self._fail_locked("unexpected_stream_end", "Native read ended without a stop request")
        except BaseException as exc:
            self.fail("native_read_exception", repr(exc))
        finally:
            with self._condition:
                self._done = True
                self._condition.notify_all()

    def start(self):
        if self._thread is not None or self._closed or self._stop:
            raise RuntimeError("RTL stream is single-use")
        self._thread = threading.Thread(target=self._read, name="rtl-sdr-read", daemon=True)
        self._thread.start()

    def take(self, timeout=0.1):
        """Return the next owned raw block, or None on timeout/clean end.

        A transport error prevents further dequeuing, even if a prefix remains.
        The diagnostic accounts for that unprocessed prefix separately.
        """
        deadline = time.monotonic() + timeout
        with self._condition:
            while not self._queue and self.error is None and not self._done:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._condition.wait(remaining)
            if self.error is not None or not self._queue:
                return None
            block = self._queue.popleft()
            self.dequeued += len(block.payload) // 2
            return block

    def stop(self, timeout=5.0):
        """Request native cancellation and wait; never close a running read.

        Cancellation before the read enters native async state can fail.
        Retry until acknowledged, native return, or the monotonic deadline.
        A non-returning native call requires an external process watchdog.
        """
        with self._condition:
            self._stop = True
            self._condition.notify_all()
        if self._thread is None:
            return
        deadline = time.monotonic() + timeout
        while self._thread.is_alive() and time.monotonic() < deadline:
            if self.cancel_rc != 0:
                try:
                    self.cancel_attempts += 1
                    self.cancel_rc = self.native.cancel_async()
                except Exception as exc:
                    self.fail("cancel_exception", repr(exc))
                    break
            self._thread.join(max(0, min(0.02, deadline - time.monotonic())))
        if self._thread.is_alive():
            self.fail("stop_timeout", "Native read did not return; device must not be closed in process")
        elif self.cancel_rc != 0 and self.error is None:
            self.fail("cancel_unacknowledged", "No successful native cancellation was observed")

    def close(self):
        if self._thread is not None and self._thread.is_alive():
            raise RTLDriverError("Refusing to close device while native read is running")
        if not self._closed:
            self._closed = True
            self.native.close()

    def snapshot(self):
        with self._condition:
            pending = self.accepted - self.dequeued
            return {
                "controller_loss_counter_supported": False,
                "controller_reported_lost_native_samples": None,
                "unknown_controller_loss_possible": True,
                "callback_count": self.callback_count,
                "received_complete_native_samples": self.received,
                "accepted_native_samples": self.accepted,
                "dequeued_native_samples": self.dequeued,
                "pending_native_samples": pending,
                "rejected_native_samples": self.rejected,
                "post_stop_unaccepted_native_samples": self.after_stop,
                "malformed_unpaired_or_empty_bytes": self.malformed_bytes,
                "queue_depth": len(self._queue),
                "queue_peak_depth": self.peak_depth,
                "queue_capacity_blocks": self.queue_blocks,
                "queue_capacity_bytes": self.queue_blocks * self.buffer_bytes,
                "native_buffer_count": self.buffer_count,
                "native_buffer_bytes": self.buffer_bytes,
                "first_accepted_callback_wall_unix_s": self.first_callback[0] if self.first_callback else None,
                "first_accepted_callback_monotonic_s": self.first_callback[1] if self.first_callback else None,
                "last_accepted_callback_wall_unix_s": self.last_callback[0] if self.last_callback else None,
                "last_accepted_callback_monotonic_s": self.last_callback[1] if self.last_callback else None,
                "max_accepted_callback_interval_s": self.max_callback_interval,
                "read_returned": self._done,
                "read_thread_alive": self._thread is not None and self._thread.is_alive(),
                "native_read_rc": self.native_read_rc,
                "native_cancel_rc": self.cancel_rc,
                "native_cancel_attempts": self.cancel_attempts,
                "error": dict(self.error) if self.error else None,
            }
