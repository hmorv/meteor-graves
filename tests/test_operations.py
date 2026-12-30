#!/usr/bin/env python3
"""Tests for configuration and acquisition reliability helpers."""
import ctypes as C
import json
import queue
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import detector as detector_module
import airspy_backend
from detector import (
    AcquisitionError,
    Airspy,
    BoundedSampleQueue,
    CleanupError,
    DEFAULTS,
    LibraryVersion,
    Recorder,
    Transfer,
    cleanup_resources,
    load_config,
    validate_config,
)


class ConfigurationTests(unittest.TestCase):
    def test_scientific_defaults_and_generic_station_metadata(self):
        config = DEFAULTS.copy()
        validate_config(config)
        expected = {
            "center_hz": 143040000,
            "half_band_hz": 2500,
            "correction_hz": 0,
            "threshold_db": 13,
            "min_hits": 2,
            "release_s": 0.25,
            "warmup_s": 8,
            "baseline_s": 60,
            "archive_s": 30,
            "max_event_s": 120,
            "sample_rate": 0,
            "queue_capacity_blocks": 512,
        }
        for key, value in expected.items():
            self.assertEqual(config[key], value)
        self.assertEqual(config["station"], "unspecified")
        self.assertEqual(config["locator"], "unspecified")
        self.assertEqual(config["antenna"], "unspecified")

    def test_existing_partial_json_configuration_remains_supported(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "station": "TEST",
                        "locator": "AA00AA",
                        "center_hz": 143040000,
                        "threshold_db": 13,
                    }
                ),
                encoding="utf-8",
            )
            config = load_config(path)
        self.assertEqual(config["station"], "TEST")
        self.assertEqual(config["threshold_db"], 13)
        self.assertEqual(config["half_band_hz"], 2500)
        self.assertEqual(config["queue_capacity_blocks"], 512)

    def test_example_configuration_uses_default_queue_capacity(self):
        config = load_config(Path(__file__).resolve().parents[1] / "config.example.json")
        self.assertEqual(config["queue_capacity_blocks"], 512)

    def test_queue_capacity_can_be_overridden_in_existing_config(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "config.json"
            path.write_text(
                json.dumps({"queue_capacity_blocks": 256}),
                encoding="utf-8",
            )
            config = load_config(path)
        self.assertEqual(config["queue_capacity_blocks"], 256)

    def test_invalid_configuration_values_are_rejected(self):
        invalid_values = [
            ("threshold_db", "13"),
            ("threshold_db", float("nan")),
            ("correction_hz", 10**400),
            ("center_hz", True),
            ("min_free_gib", -1),
            ("sample_rate", 48000),
            ("queue_capacity_blocks", 0),
            ("queue_capacity_blocks", True),
            ("queue_capacity_blocks", 4097),
            ("attenuation_step", 9),
            ("gain_mode", "unsupported"),
            ("station", ""),
        ]
        for key, value in invalid_values:
            with self.subTest(key=key, value=repr(value)[:40]):
                config = DEFAULTS.copy()
                config[key] = value
                with self.assertRaisesRegex(ValueError, key):
                    validate_config(config)

    def test_invalid_json_shape_and_unknown_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "config.json"
            for value, expected in (
                (["not", "an object"], "JSON object"),
                ({"unknown": True}, "Unknown configuration fields"),
            ):
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.subTest(value=value):
                    with self.assertRaisesRegex(ValueError, expected):
                        load_config(path)


class AcquisitionReliabilityTests(unittest.TestCase):
    def test_native_library_version_is_read_when_available(self):
        receiver = object.__new__(Airspy)

        def set_version(pointer):
            version = C.cast(pointer, C.POINTER(LibraryVersion)).contents
            version.major_version = 1
            version.minor_version = 6
            version.revision = 8

        receiver.lib = SimpleNamespace(airspyhf_lib_version=set_version)
        self.assertEqual(receiver.read_library_version(), "1.6.8")
        receiver.lib = SimpleNamespace()
        self.assertEqual(receiver.read_library_version(), "unknown")

    def test_bounded_queue_reports_exact_pending_samples_and_stops_accepting(self):
        sample_queue = BoundedSampleQueue(maxsize=1)
        block = (np.zeros(7, dtype=np.complex64), 1.0, 0, 0.0)
        sample_queue.put_nowait(block)
        with self.assertRaises(queue.Full):
            sample_queue.put_nowait(
                (np.zeros(3, dtype=np.complex64), 2.0, 0, 1.0)
            )
        self.assertEqual(
            sample_queue.snapshot(),
            {
                "depth": 1,
                "pending_samples": 7,
                "capacity": 1,
                "peak_depth": 1,
                "peak_pending_samples": 7,
            },
        )
        self.assertIs(sample_queue.get(timeout=0.1), block)
        self.assertEqual(sample_queue.snapshot()["pending_samples"], 0)
        with self.assertRaises(queue.Empty):
            sample_queue.get(timeout=0)

    def test_callback_overflow_counts_rejected_and_pending_samples_separately(self):
        receiver = object.__new__(Airspy)
        receiver.q = BoundedSampleQueue(maxsize=1)
        receiver.error = None
        receiver.q.put_nowait(
            (np.zeros(5, dtype=np.complex64), 1.0, 0, 0.0)
        )
        native_samples = (C.c_float * 8)(*([0.0] * 8))
        transfer = Transfer(None, None, native_samples, 4, 3)

        result = receiver.callback(C.pointer(transfer))

        self.assertEqual(result, 1)
        self.assertEqual(receiver.error.reason, "queue_overflow")
        self.assertEqual(receiver.error.controller_reported_samples, 3)
        self.assertEqual(receiver.error.internal_discarded_samples, 4)
        self.assertEqual(receiver.error.pending_samples, 5)

    def test_requested_stop_stops_receiver_and_drains_queued_blocks(self):
        receiver = object.__new__(Airspy)
        receiver.q = BoundedSampleQueue(maxsize=2)
        receiver.q.put_nowait(
            (np.zeros(4, dtype=np.complex64), 1.0, 0, 0.0)
        )
        receiver.dev = object()
        receiver.started = False
        receiver.error = None
        receiver.lib = SimpleNamespace(
            airspyhf_is_streaming=lambda device: 0
            if device is receiver.dev
            else 1
        )
        calls = []
        receiver.start = lambda: calls.append("start")
        receiver.stop = lambda: calls.append("stop")

        blocks = receiver.blocks(lambda: True)
        yielded = next(blocks)
        self.assertEqual(len(yielded[0]), 4)
        with self.assertRaises(StopIteration):
            next(blocks)
        self.assertEqual(calls, ["start", "stop"])

    def test_loss_accounting_keeps_reported_discarded_and_pending_distinct(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = DEFAULTS.copy()
            config["min_free_gib"] = 0
            recorder = Recorder(
                config, 192000, temporary_directory, True, {"test": True}
            )
            recorder.feed(
                np.zeros(32768, dtype=np.complex64), time.time(), dropped=5
            )
            failure = AcquisitionError(
                "queue_overflow",
                "queue full",
                controller_reported_samples=0,
                internal_discarded_samples=11,
                pending_samples=17,
                queue_snapshot={"depth": 2, "pending_samples": 17},
                pending_samples_disposition="drained",
            )
            recorder.record_acquisition_failure(failure)
            recorder.close("error")

            records = [
                json.loads(line)
                for line in (recorder.path / "health.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
        loss_record = next(
            item for item in records if item["type"] == "acquisition_loss"
        )
        self.assertEqual(recorder.drop_total, 5)
        self.assertEqual(recorder.internal_discarded_samples, 11)
        self.assertEqual(loss_record["controller_reported_samples"], 0)
        self.assertEqual(loss_record["internal_discarded_samples"], 11)
        self.assertEqual(loss_record["pending_samples_at_failure"], 17)
        self.assertEqual(loss_record["pending_samples_disposition"], "drained")
        self.assertIsNone(loss_record["estimated_lost_samples"])

    def test_processing_failure_preserves_and_counts_secondary_queue_overflow_once(self):
        processing_error = OSError("spectral write failed")
        acquisition_error = AcquisitionError(
            "queue_overflow",
            "Acquisition queue overflow; stream stopped.",
            controller_reported_samples=7,
            internal_discarded_samples=5,
            pending_samples=11,
            queue_snapshot={"depth": 1, "pending_samples": 11},
        )
        queued_block = (
            np.zeros(11, dtype=np.complex64),
            time.time(),
            0,
            0.0,
        )

        class FakeReceiver:
            fs = 192000
            q = BoundedSampleQueue(maxsize=1)
            profile_writes = False

            def source_metadata(self):
                return {"type": "fake", "queue_capacity_blocks": self.q.maxsize}

            def blocks(self, stop_requested):
                if not callable(stop_requested):
                    raise AssertionError("A stop predicate is required.")
                yield np.zeros(4, dtype=np.complex64), time.time(), 0, 0.0

            def stop(self):
                return None

            def close(self):
                return None

        receiver = FakeReceiver()
        receiver.error = acquisition_error
        receiver.q.put_nowait(queued_block)
        recorder_instances = []

        def make_recorder(*args, **kwargs):
            recorder = Recorder(*args, **kwargs)

            def fail_feed(*args, **kwargs):
                if len(args) != 4 or kwargs:
                    raise AssertionError("Unexpected feed call shape.")
                raise processing_error

            recorder.feed = fail_feed
            recorder_instances.append(recorder)
            return recorder

        with tempfile.TemporaryDirectory() as temporary_directory:
            log_calls = []
            with (
                patch.object(
                    detector_module, "load_config", return_value=DEFAULTS.copy()
                ),
                patch.object(detector_module, "Airspy", return_value=receiver),
                patch.object(detector_module, "Recorder", side_effect=make_recorder),
                patch.object(detector_module.signal, "signal"),
                patch.object(
                    detector_module.sys,
                    "argv",
                    ["detector.py", "--out", temporary_directory],
                ),
                patch.object(detector_module, "log", side_effect=log_calls.append),
            ):
                with self.assertRaises(OSError) as raised:
                    detector_module.main()
            recorder = recorder_instances[0]
            session_metadata = json.loads(
                (recorder.path / "session.json").read_text(encoding="utf-8")
            )
            health_records = [
                json.loads(line)
                for line in (recorder.path / "health.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]

        self.assertIs(raised.exception, processing_error)
        self.assertEqual(session_metadata["version"], "1.1.1")
        self.assertEqual(session_metadata["queue_capacity_blocks"], 1)
        self.assertEqual(recorder.drop_total, 7)
        self.assertEqual(recorder.internal_discarded_samples, 5)
        self.assertEqual(recorder.pending_samples_discarded_at_shutdown, 11)
        self.assertTrue(acquisition_error.recorded)
        acquisition_record = next(
            item for item in health_records if item["type"] == "acquisition_loss"
        )
        self.assertEqual(
            acquisition_record["pending_samples_disposition"], "not_drained"
        )
        self.assertEqual(acquisition_record["controller_reported_samples"], 7)
        self.assertEqual(acquisition_record["internal_discarded_samples"], 5)
        self.assertTrue(
            any(
                "ERROR while cleaning up acquisition" in message
                and str(acquisition_error) in message
                for message in log_calls
            )
        )
        recorder.record_acquisition_failure(acquisition_error)
        self.assertEqual(recorder.drop_total, 7)
        self.assertEqual(recorder.internal_discarded_samples, 5)

    def test_receiver_initialization_error_remains_primary_when_close_fails(self):
        class NativeFunction:
            def __init__(self, function):
                self.function = function

            def __call__(self, *args):
                return self.function(*args)

        def open_device(pointer):
            C.cast(pointer, C.POINTER(C.c_void_p)).contents.value = 123
            return 0

        def get_samplerates(device, rates, count):
            if not device.value:
                return 1
            if count == 0:
                C.cast(rates, C.POINTER(C.c_uint32)).contents.value = 1
            else:
                rates[0] = 192000
            return 0

        native_library = SimpleNamespace(
            airspyhf_open=NativeFunction(open_device),
            airspyhf_close=NativeFunction(
                lambda device: 19 if device.value else 0
            ),
            airspyhf_stop=NativeFunction(
                lambda device: 0 if device.value else 1
            ),
            airspyhf_is_streaming=NativeFunction(
                lambda device: 0 if device.value else 1
            ),
            airspyhf_get_samplerates=NativeFunction(get_samplerates),
            airspyhf_set_samplerate=NativeFunction(
                lambda device, rate: 1
                if device.value and rate == 192000
                else 0
            ),
            airspyhf_set_freq=NativeFunction(
                lambda device, frequency: 0
                if device.value and frequency == DEFAULTS["center_hz"]
                else 1
            ),
            airspyhf_set_hf_agc=NativeFunction(
                lambda device, enabled: 0 if device.value and enabled == 0 else 1
            ),
            airspyhf_set_hf_att=NativeFunction(
                lambda device, step: 0 if device.value and step == 0 else 1
            ),
            airspyhf_set_hf_lna=NativeFunction(
                lambda device, enabled: 0 if device.value and enabled == 0 else 1
            ),
            airspyhf_start=NativeFunction(
                lambda device, callback, context: 0
                if device.value and callback and context is None
                else 1
            ),
        )
        log_messages = []
        config = DEFAULTS.copy()
        config["queue_capacity_blocks"] = 23
        with (
            patch("airspy_backend.ctypes.util.find_library", return_value="fake"),
            patch("airspy_backend.C.CDLL", return_value=native_library),
            patch("airspy_backend.log", side_effect=log_messages.append),
            patch.object(
                airspy_backend,
                "BoundedSampleQueue",
                wraps=BoundedSampleQueue,
            ) as queue_factory,
        ):
            with self.assertRaisesRegex(
                RuntimeError, "airspyhf_set_samplerate: 1"
            ) as raised:
                Airspy(config)

        queue_factory.assert_called_once_with(maxsize=23)
        self.assertIsInstance(raised.exception.__cause__, CleanupError)
        self.assertIn(
            "airspyhf_close returned 19",
            str(raised.exception.__cause__),
        )
        self.assertTrue(
            any(
                "failed receiver initialization" in message
                and "airspyhf_close returned 19" in message
                for message in log_messages
            )
        )

    def test_clock_step_is_reported_without_changing_sample_timestamps(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = DEFAULTS.copy()
            config["min_free_gib"] = 0
            recorder = Recorder(
                config, 192000, temporary_directory, True, {"test": True}
            )
            samples = np.zeros(16384, dtype=np.complex64)
            recorder.feed(samples, 1000000.0, monotonic_stamp=100.0)
            recorder.feed(samples, 1000001.5, monotonic_stamp=100.1)
            recorder.close()

            records = [
                json.loads(line)
                for line in (recorder.path / "health.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            archive_path = next((recorder.path / "spectra").glob("S*.npz"))
            with np.load(archive_path) as archive:
                timestamps = archive["utc_unix"].copy()

        clock_record = next(
            item for item in records if item["type"] == "clock_discontinuity"
        )
        self.assertAlmostEqual(clock_record["offset_change_s"], 1.4)
        self.assertTrue(np.allclose(np.diff(timestamps), recorder.step))

    def test_recorder_is_finalized_after_receiver_close_error(self):
        receiver_error = RuntimeError("receiver close failed")
        calls = []

        class FakeRecorder:
            def observe_queue(self, statistics):
                calls.append(("observe", statistics["depth"]))

            def record_pending_samples_at_shutdown(
                self, statistics, reason, stop_failed
            ):
                calls.append(
                    ("pending", statistics["pending_samples"], reason, stop_failed)
                )

            def close(self, reason):
                calls.append(("recorder", reason))

        class FakeReceiver:
            q = SimpleNamespace(
                snapshot=lambda: {"depth": 0, "pending_samples": 0}
            )

            def stop(self):
                calls.append("stop")

            def close(self):
                calls.append("receiver")
                raise receiver_error

        failures = cleanup_resources(FakeReceiver(), FakeRecorder(), "requested")
        self.assertEqual(
            calls,
            [
                "stop",
                ("observe", 0),
                ("pending", 0, "requested", False),
                "receiver",
                ("recorder", "requested"),
            ],
        )
        self.assertEqual(failures, [("receiver", receiver_error)])

    def test_pending_queue_samples_are_recorded_separately_on_processing_shutdown(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = DEFAULTS.copy()
            config["min_free_gib"] = 0
            recorder = Recorder(
                config, 192000, temporary_directory, True, {"test": True}
            )
            sample_queue = BoundedSampleQueue(maxsize=1)
            sample_queue.put_nowait(
                (np.zeros(13, dtype=np.complex64), 1.0, 0, 0.0)
            )

            class FakeReceiver:
                q = sample_queue

                def stop(self):
                    return None

                def close(self):
                    return None

            failures = cleanup_resources(FakeReceiver(), recorder, "error")
            records = [
                json.loads(line)
                for line in (recorder.path / "health.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]

        self.assertEqual(failures, [])
        pending_record = next(
            item for item in records if item["type"] == "pending_samples"
        )
        self.assertEqual(pending_record["pending_samples_at_shutdown"], 13)
        self.assertEqual(
            pending_record["pending_samples_disposition"],
            "discarded_during_shutdown",
        )
        self.assertEqual(recorder.pending_samples_discarded_at_shutdown, 13)
        self.assertEqual(recorder.internal_discarded_samples, 0)

    def test_receiver_stop_failure_is_unknown_even_with_an_empty_queue(self):
        stop_error = RuntimeError("receiver stop failed")
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = DEFAULTS.copy()
            config["min_free_gib"] = 0
            recorder = Recorder(
                config, 192000, temporary_directory, True, {"test": True}
            )

            class FakeReceiver:
                q = BoundedSampleQueue(maxsize=1)

                def stop(self):
                    raise stop_error

                def close(self):
                    return None

            failures = cleanup_resources(FakeReceiver(), recorder, "error")
            records = [
                json.loads(line)
                for line in (recorder.path / "health.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]

        failure_record = next(
            item for item in records if item["type"] == "receiver_stop_failure"
        )
        self.assertEqual(failures, [("receiver stop", stop_error)])
        self.assertTrue(failure_record["unknown_loss"])
        self.assertEqual(failure_record["pending_samples_at_shutdown"], 0)
        stop_record = next(item for item in records if item["type"] == "stop")
        self.assertEqual(stop_record["unknown_loss_events"], 1)


if __name__ == "__main__":
    unittest.main()
