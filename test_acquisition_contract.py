"""Hardware-free tests for the first-stage common live source interface."""
import ctypes as C
import unittest
from unittest.mock import patch

import numpy as np

import acquisition
import airspy_backend
import detector


class AcquisitionContractTests(unittest.TestCase):
    def test_native_callback_preserves_iq_timing_loss_and_ownership(self):
        rx = object.__new__(airspy_backend.Airspy)
        rx.q = acquisition.BoundedSampleQueue(maxsize=2)
        rx.error = None
        values = [0.125, -0.5, 0.75, 0.25, -0.25, 0.5]
        raw = (C.c_float * len(values))(*values)
        transfer = airspy_backend.Transfer(None, None, raw, 3, 17)
        with (patch.object(airspy_backend.time, "time", return_value=12345.25),
              patch.object(airspy_backend.time, "monotonic", return_value=12.5)):
            self.assertEqual(rx.callback(C.pointer(transfer)), 0)

        # Native callback storage may be reused immediately.
        raw[0] = 0.0
        block = rx.q.get(timeout=0)
        self.assertIsInstance(block, acquisition.SampleBlock)
        self.assertIsInstance(block, tuple)
        self.assertEqual(len(block), 4)
        self.assertEqual(block.samples.dtype, np.dtype(np.complex64))
        np.testing.assert_array_equal(
            block.samples, np.array([0.125-0.5j, 0.75+0.25j, -0.25+0.5j],
                                    dtype=np.complex64))
        self.assertEqual(block[1:], (12345.25, 17, 12.5))

    def test_airspy_metadata_exact_legacy_schema(self):
        rx = object.__new__(airspy_backend.Airspy)
        rx.rates = [192000, 256000]
        rx.firmware = "test-firmware"
        rx.library_version = "1.6.8"
        rx.settings = {"set_hf_agc": {"requested": 0, "return_code": 0}}
        rx.q = acquisition.BoundedSampleQueue(maxsize=512)
        self.assertEqual(rx.source_metadata(), {
            "type": "airspyhf",
            "rates": [192000, 256000],
            "firmware": "test-firmware",
            "library_version": "1.6.8",
            "controls": {"set_hf_agc": {"requested": 0, "return_code": 0}},
            "queue_capacity_blocks": 512,
        })

    def test_legacy_imports_keep_type_identity(self):
        for name in ("AcquisitionError", "BoundedSampleQueue", "CleanupError"):
            self.assertIs(getattr(detector, name), getattr(acquisition, name))
        for name in ("Airspy", "Transfer", "CB", "LibraryVersion"):
            self.assertIs(getattr(detector, name), getattr(airspy_backend, name))
