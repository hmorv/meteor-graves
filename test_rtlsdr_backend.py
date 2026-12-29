"""Hardware-free tests of the RTL ctypes binding and finite async diagnostic."""
import ctypes as C
import hashlib
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from diagnose_rtlsdr import diagnose
from rtlsdr_backend import NativeRTL, RTLStream, RTLDriverError, CENTER_HZ
from rtl_conditioning import INPUT_RATE, DECIMATION, FILTER_LENGTH


class Fn:
    """Callable stand-in for a ctypes function with assignable signature."""
    def __init__(self, func):
        self.func = func

    def __call__(self, *args):
        return self.func(*args)


class FakeLibrary:
    def __init__(self, serials=("other", "00000002"), opened_serial="00000002",
                 rate=INPUT_RATE, center=CENTER_HZ, gain=280,
                 open_rc=0, tuner=6, close_rc=0):
        self.serials = serials
        self.opened_serial = opened_serial
        self.rate = rate
        self.center = center
        self.gain = gain
        self.open_rc = open_rc
        self.close_rc = close_rc
        self.tuner = tuner
        self.open_indices = []
        self.closed = 0
        self.controls = []
        self.ppm = 0
        self.direct = 0
        funcs = {
            "get_device_count": lambda: len(self.serials),
            "get_device_usb_strings": self.enumerate,
            "open": self.open,
            "close": self.close,
            "get_usb_strings": self.identify,
            "get_tuner_type": lambda dev: self.tuner,
            "get_tuner_gains": self.gains,
            "get_direct_sampling": lambda dev: self.direct,
            "get_freq_correction": lambda dev: self.ppm,
            "get_sample_rate": lambda dev: self.rate,
            "get_center_freq": lambda dev: self.center,
            "get_tuner_gain": lambda dev: self.gain,
            "read_async": lambda *args: 0,
            "cancel_async": lambda *args: 0,
        }
        for name in ("set_bias_tee", "set_agc_mode", "set_tuner_gain_mode",
                     "set_tuner_gain", "set_sample_rate", "set_center_freq",
                     "set_freq_correction", "set_direct_sampling", "reset_buffer"):
            funcs[name] = self.control(name)
        for name, func in funcs.items():
            setattr(self, "rtlsdr_" + name, Fn(func))

    def control(self, name):
        def set_value(dev, *args):
            self.controls.append((name, args))
            if name == "set_freq_correction":
                self.ppm = args[0]
            if name == "set_direct_sampling":
                self.direct = args[0]
            return 0
        return set_value

    @staticmethod
    def strings(serial, buffers):
        for buf, value in zip(buffers, ("RTLSDRBlog", "Blog V4", serial)):
            buf.value = value.encode("ascii")
        return 0

    def enumerate(self, index, *buffers):
        return self.strings(self.serials[index], buffers)

    def identify(self, dev, *buffers):
        return self.strings(self.opened_serial, buffers)

    def open(self, pointer, index):
        self.open_indices.append(index)
        if self.open_rc == 0:
            C.cast(pointer, C.POINTER(C.c_void_p))[0] = C.c_void_p(42)
        return self.open_rc

    def close(self, dev):
        self.closed += 1
        return self.close_rc

    @staticmethod
    def gains(dev, values):
        if values is not None:
            values[0], values[1] = 0, 280
        return 2


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library = Path(self.tmp.name) / "librtlsdr.so"
        self.library.write_bytes(b"fake driver")

    def native(self, fake, **kwargs):
        with patch("rtlsdr_backend.C.CDLL", return_value=fake):
            return NativeRTL(self.library, "00000002", **kwargs)

    def test_exact_serial_explicit_library_configuration_and_readback(self):
        fake = FakeLibrary()
        fake.ppm = 7
        fake.direct = 1
        receiver = self.native(fake, driver_build="v2.0.2")
        self.assertEqual(fake.open_indices, [1])
        self.assertIn(("set_bias_tee", (0,)), fake.controls)
        self.assertIn(("set_agc_mode", (0,)), fake.controls)
        self.assertIn(("set_tuner_gain_mode", (1,)), fake.controls)
        self.assertIn(("set_freq_correction", (0,)), fake.controls)
        self.assertIn(("set_direct_sampling", (0,)), fake.controls)
        self.assertIn(("set_sample_rate", (INPUT_RATE,)), fake.controls)
        self.assertIn(("set_center_freq", (CENTER_HZ,)), fake.controls)
        self.assertEqual(fake.controls[-1], ("reset_buffer", ()))
        self.assertEqual(receiver.metadata["usb"]["serial"], "00000002")
        self.assertEqual(receiver.metadata["tuner"], "R828D")
        self.assertEqual(receiver.metadata["library_sha256"],
                         hashlib.sha256(b"fake driver").hexdigest())
        self.assertEqual(receiver.metadata["sample_rate_driver_readback"], INPUT_RATE)
        self.assertIsNone(receiver.metadata["controller_reported_lost_native_samples"])
        self.assertFalse(receiver.metadata["controller_loss_counter_supported"])
        receiver.close()
        receiver.close()
        self.assertEqual(fake.closed, 1)

    def test_duplicate_or_absent_serial_fails_before_open(self):
        for serials in (("00000002", "00000002"), ("other",), ()):
            fake = FakeLibrary(serials=serials)
            with self.subTest(serials=serials), self.assertRaises(RTLDriverError):
                self.native(fake)
            self.assertEqual(fake.open_indices, [])
            self.assertEqual(fake.closed, 0)

    def test_changed_device_and_unsupported_tuner_cleanup(self):
        for fake in (FakeLibrary(opened_serial="other"), FakeLibrary(tuner=0)):
            with self.assertRaises(RTLDriverError):
                self.native(fake)
            self.assertEqual(fake.closed, 1)

    def test_readback_and_unsupported_gain_fail_closed(self):
        for fake in (FakeLibrary(rate=INPUT_RATE-1), FakeLibrary(center=0),
                     FakeLibrary(gain=0)):
            with self.assertRaisesRegex(RTLDriverError, "readback"):
                self.native(fake)
            self.assertEqual(fake.closed, 1)
        fake = FakeLibrary()
        with self.assertRaisesRegex(RTLDriverError, "Exact gain unsupported"):
            self.native(fake, gain_tenths_db=123)
        self.assertEqual(fake.closed, 1)

    def test_control_error_and_open_failure(self):
        fake = FakeLibrary()
        fake.rtlsdr_set_bias_tee = Fn(lambda *args: -1)
        with self.assertRaisesRegex(RTLDriverError, "set_bias_tee"):
            self.native(fake)
        self.assertEqual(fake.closed, 1)
        fake = FakeLibrary(open_rc=-3)
        with self.assertRaisesRegex(RTLDriverError, "open returned -3"):
            self.native(fake)
        self.assertEqual(fake.closed, 0)

    def test_close_failure_not_silently_retried(self):
        fake = FakeLibrary(close_rc=-1)
        receiver = self.native(fake)
        with self.assertRaisesRegex(RTLDriverError, "close"):
            receiver.close()
        receiver.close()
        self.assertEqual(fake.closed, 1)


class FakeAsync:
    def __init__(self, *, behavior="paced", interval=0.015, delay=0,
                 ignore_cancel=False, close_error=False):
        self.behavior = behavior
        self.interval = interval
        self.delay = delay
        self.ignore_cancel = ignore_cancel
        self.close_error = close_error
        self.entered = threading.Event()
        self.ready = threading.Event()
        self.release = threading.Event()
        self.cancel_calls = 0
        self.closed = 0
        self.metadata = {"type": "fake-native", "controller_loss_counter_supported": False}

    def read_async(self, callback, buffer_count, buffer_bytes):
        self.entered.set()
        if self.delay:
            time.sleep(self.delay)
        self.ready.set()
        if self.behavior == "early":
            return 0
        if self.behavior == "native_error":
            return -5
        if self.behavior == "stall":
            self.release.wait(2)
            return 0
        buffer = (C.c_ubyte * buffer_bytes)()
        def emit(length=buffer_bytes, pointer=buffer):
            C.memset(buffer, 128, buffer_bytes)
            callback(pointer, length, None)
            C.memset(buffer, 5, buffer_bytes)
        if self.behavior == "burst":
            for _ in range(10):
                emit()
        elif self.behavior == "short":
            emit(buffer_bytes - 2)
        elif self.behavior == "odd":
            emit(buffer_bytes - 1)
        elif self.behavior == "null":
            emit(buffer_bytes, None)
        elif self.behavior == "poststop":
            emit()
            self.release.wait(2)
            emit()
            return 0
        else:
            while not self.release.is_set():
                emit()
                self.release.wait(self.interval)
        self.release.wait(2)
        return 0

    def cancel_async(self):
        self.cancel_calls += 1
        if not self.ready.is_set():
            return -2
        if not self.ignore_cancel:
            self.release.set()
        return 0

    def close(self):
        self.closed += 1
        if self.close_error:
            raise RTLDriverError("mock close error")


class TransportTests(unittest.TestCase):
    def stream(self, native, **kwargs):
        s = RTLStream(native, buffer_bytes=16384, **kwargs)
        self.addCleanup(native.release.set)
        return s

    def test_callback_copies_bytes_and_preserves_native_index(self):
        native = FakeAsync(behavior="poststop")
        s = self.stream(native)
        s.start()
        raw = s.take(1)
        self.assertIsNotNone(raw)
        self.assertEqual(raw.payload, bytes([128])*16384)
        self.assertEqual(raw.end_index, 8192)
        s.stop()
        s.close()
        state = s.snapshot()
        self.assertEqual(state["accepted_native_samples"], 8192)
        self.assertEqual(state["dequeued_native_samples"], 8192)
        self.assertEqual(state["post_stop_unaccepted_native_samples"], 8192)
        self.assertEqual(state["native_cancel_rc"], 0)
        self.assertIsNone(state["controller_reported_lost_native_samples"])
        self.assertIsNone(state["error"])

    def test_overflow_is_terminal_and_pending_prefix_explicit(self):
        native = FakeAsync(behavior="burst")
        s = self.stream(native, queue_blocks=1)
        s.start()
        deadline = time.monotonic() + 1
        while s.error is None and time.monotonic() < deadline:
            time.sleep(0.001)
        self.assertIsNone(s.take(0))
        s.stop()
        s.close()
        state = s.snapshot()
        self.assertEqual(state["error"]["reason"], "queue_overflow")
        self.assertEqual(state["pending_native_samples"], 8192)
        self.assertEqual(state["queue_peak_depth"], 1)
        self.assertEqual(state["received_complete_native_samples"],
                         state["accepted_native_samples"] + state["rejected_native_samples"] +
                         state["post_stop_unaccepted_native_samples"])
        self.assertGreater(state["rejected_native_samples"], 0)

    def test_malformed_callbacks_rejected(self):
        for behavior in ("short", "odd", "null"):
            with self.subTest(behavior=behavior):
                native = FakeAsync(behavior=behavior)
                s = self.stream(native)
                s.start()
                self.assertIsNone(s.take(0.5))
                s.stop()
                s.close()
                state = s.snapshot()
                self.assertEqual(state["error"]["reason"], "malformed_callback")
                self.assertEqual(state["accepted_native_samples"], 0)
                if behavior == "odd":
                    self.assertEqual(state["malformed_unpaired_or_empty_bytes"], 16383)
                else:
                    self.assertGreater(state["rejected_native_samples"], 0)

    def test_cancel_startup_race_retried(self):
        native = FakeAsync(behavior="stall", delay=0.055)
        s = self.stream(native)
        s.start()
        self.assertTrue(native.entered.wait(1))
        s.stop(timeout=0.5)
        s.close()
        self.assertGreaterEqual(native.cancel_calls, 2)
        self.assertIsNone(s.error)

    def test_stop_timeout_refuses_concurrent_close(self):
        native = FakeAsync(behavior="stall", ignore_cancel=True)
        s = self.stream(native)
        s.start()
        self.assertTrue(native.ready.wait(1))
        s.stop(timeout=0.03)
        self.assertEqual(s.error["reason"], "stop_timeout")
        with self.assertRaisesRegex(RTLDriverError, "running"):
            s.close()
        self.assertEqual(native.closed, 0)
        native.release.set()
        s.stop(timeout=0.5)
        s.close()
        self.assertEqual(native.closed, 1)

    def test_single_use_and_bounded_configuration(self):
        native = FakeAsync(behavior="stall")
        for kwargs in ({"queue_blocks": 0}, {"buffer_count": 1}, {"buffer_bytes": 17}):
            with self.assertRaises(ValueError):
                RTLStream(native, **kwargs)
        s = self.stream(native)
        s.start()
        with self.assertRaises(RuntimeError):
            s.start()
        s.stop()
        s.close()


class DiagnosticTests(unittest.TestCase):
    def run_diagnostic(self, native, **kwargs):
        self.addCleanup(native.release.set)
        return diagnose(native, 0.2, buffer_bytes=16384, stall_timeout=0.15, **kwargs)

    def test_live_fake_prefix_conditioning_and_accounting(self):
        native = FakeAsync()
        r = self.run_diagnostic(native)
        self.assertEqual(r["status"], "diagnostic_complete", r)
        p, t = r["processing"], r["transport"]
        n = p["processed_native_samples"]
        self.assertGreater(n, 0)
        self.assertEqual(n, t["accepted_native_samples"])
        self.assertEqual(p["output_complex_samples"],
                         (n-FILTER_LENGTH)//DECIMATION+1)
        self.assertEqual(p["first_input_center_index"], 54)
        self.assertEqual(p["last_input_center_index"],
                         54 + (p["output_complex_samples"]-1)*DECIMATION)
        self.assertTrue(p["accounting_consistent"])
        self.assertEqual(p["adc_rail_code_fraction"], 0)
        self.assertIsNone(t["controller_reported_lost_native_samples"])
        self.assertEqual(native.closed, 1)

    def test_unexpected_end_native_failure_and_stall(self):
        for behavior, reason in (("early", "unexpected_stream_end"),
                                 ("native_error", "native_read_error"),
                                 ("stall", "callback_timeout")):
            with self.subTest(behavior=behavior):
                native = FakeAsync(behavior=behavior)
                # Stall must be evaluated before elapsed diagnostic duration.
                r = diagnose(native, 0.25, buffer_bytes=16384, stall_timeout=0.05)
                self.assertEqual(r["status"], "diagnostic_failed", r)
                self.assertEqual(r["transport"]["error"]["reason"], reason)
                self.assertEqual(native.closed, 1)

    def test_close_error_and_interrupted_are_not_success(self):
        native = FakeAsync(close_error=True)
        r = self.run_diagnostic(native)
        self.assertEqual(r["status"], "diagnostic_failed")
        self.assertIn("mock close error", r["close_error"])
        native = FakeAsync()
        r = self.run_diagnostic(native, stop_requested=lambda: True)
        self.assertTrue(r["interrupted"])
        self.assertEqual(r["status"], "diagnostic_failed")
        self.assertEqual(native.closed, 1)

    def test_bad_arguments_close_unstarted_device(self):
        for kwargs in ({"stop_timeout": 0}, {"queue_blocks": 0}):
            native = FakeAsync()
            with self.assertRaises(ValueError):
                diagnose(native, 0.2, **kwargs)
            self.assertEqual(native.closed, 1)
            self.assertFalse(native.entered.is_set())

    def test_consumer_failure_does_not_claim_processed_dequeued_samples(self):
        native = FakeAsync()
        with patch("diagnose_rtlsdr.normalize_u8_iq", side_effect=ValueError("test fault")):
            r = self.run_diagnostic(native)
        self.assertEqual(r["status"], "diagnostic_failed")
        self.assertEqual(r["transport"]["error"]["reason"], "consumer_error")
        self.assertEqual(r["processing"]["processed_native_samples"], 0)
        self.assertGreater(r["processing"]["dequeued_unprocessed_native_samples"], 0)
        self.assertEqual(native.closed, 1)

    def test_hung_read_report_does_not_close_live_thread(self):
        native = FakeAsync(behavior="stall", ignore_cancel=True)
        self.addCleanup(native.release.set)
        r = diagnose(native, 0.1, buffer_bytes=16384,
                     stall_timeout=0.25, stop_timeout=0.03)
        self.assertEqual(r["status"], "diagnostic_failed")
        self.assertTrue(r["transport"]["read_thread_alive"])
        self.assertIn("Refusing to close", r["close_error"])
        self.assertEqual(native.closed, 0)
