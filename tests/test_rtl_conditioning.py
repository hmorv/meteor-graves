"""Hardware-independent tests of RTL u8 conversion, FIR and clock mapping."""
import hashlib
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy import signal

from rtl_conditioning import (
    normalize_u8_iq, StreamingDecimator, filter_coefficients,
    conditioning_metadata, INPUT_RATE, OUTPUT_RATE, DECIMATION,
    FILTER_LENGTH, GROUP_DELAY_INPUT_SAMPLES,
)
from validate_rtl_iq import replay


class ConditioningTests(unittest.TestCase):
    def test_normalization_order_scale_and_ownership(self):
        raw = bytearray([0, 255, 127, 128, 128, 127])
        iq = normalize_u8_iq(raw)
        raw[0] = 123
        self.assertEqual(iq.dtype, np.dtype(np.complex64))
        np.testing.assert_array_equal(iq, np.array([
            (-127.5+127.5j)/128, (-0.5+0.5j)/128, (0.5-0.5j)/128
        ], np.complex64))
        self.assertEqual(normalize_u8_iq(b"").size, 0)
        with self.assertRaises(ValueError):
            normalize_u8_iq(b"\x00")

    def test_frequency_response_and_coefficients(self):
        h = filter_coefficients()
        self.assertEqual(len(h), FILTER_LENGTH)
        np.testing.assert_array_equal(h, h[::-1])
        self.assertEqual(GROUP_DELAY_INPUT_SAMPLES % DECIMATION, 0)
        f, response = signal.freqz(h, worN=131072, fs=INPUT_RATE)
        db = 20 * np.log10(np.maximum(np.abs(response), 1e-12))
        self.assertLess(float(np.max(np.abs(db[f <= 40000]))), 0.01)
        self.assertLess(float(np.max(db[f >= 96000])), -75.0)
        meta = conditioning_metadata()
        self.assertEqual(meta["filter_sha256_le_float32"],
                         hashlib.sha256(h.astype("<f4").tobytes()).hexdigest())
        self.assertEqual(INPUT_RATE // DECIMATION, OUTPUT_RATE)
        h[0] = 0  # cannot change the internal coefficients
        self.assertNotEqual(filter_coefficients()[0], 0)

    def test_partition_invariance_and_full_support_reference(self):
        rng = np.random.default_rng(42)
        samples = (rng.normal(size=131077) +
                   1j*rng.normal(size=131077)).astype(np.complex64)
        reference = signal.lfilter(filter_coefficients(), np.array([1], np.float32), samples)
        first = FILTER_LENGTH - 1
        expected = reference[first::DECIMATION]
        single = StreamingDecimator().process(samples)
        self.assertEqual(single.first_input_center_index, GROUP_DELAY_INPUT_SAMPLES)
        np.testing.assert_allclose(single.samples, expected, rtol=2e-6, atol=2e-6)
        for sizes in ([1, 2, 5, 23, 41, 97, 4097, 8191],
                      [65536, 65536, 5], [127, 513, 8192, 19, 3043]):
            d = StreamingDecimator()
            pos = 0
            pieces = []
            next_center = GROUP_DELAY_INPUT_SAMPLES
            i = 0
            while pos < len(samples):
                n = sizes[i % len(sizes)]
                b = d.process(samples[pos:pos+n])
                pos += len(samples[pos:pos+n])
                self.assertEqual(b.input_end_index, pos)
                if len(b.samples):
                    self.assertEqual(b.first_input_center_index, next_center)
                    next_center += len(b.samples) * DECIMATION
                    self.assertAlmostEqual(
                        b.effective_end_offset_s, (next_center-pos) / INPUT_RATE)
                    pieces.append(b.samples)
                else:
                    self.assertIsNone(b.first_input_center_index)
                    self.assertIsNone(b.effective_end_offset_s)
                i += 1
            np.testing.assert_array_equal(np.concatenate(pieces), single.samples)

    def test_constant_tones_frequency_and_group_delay(self):
        indexes = np.arange(60000)
        for f in (10000, -12500, 40000, -40000):
            with self.subTest(f=f):
                x = np.exp(2j*np.pi*f*indexes/INPUT_RATE).astype(np.complex64)
                b = StreamingDecimator().process(x)
                centers = b.first_input_center_index + DECIMATION*np.arange(len(b.samples))
                ref = np.exp(2j*np.pi*f*centers/INPUT_RATE)
                ratio = np.mean(b.samples / ref)
                self.assertLess(abs(20*np.log10(abs(ratio))), 0.01)
                self.assertLess(abs(np.angle(ratio)), 1e-6)

    def test_alias_suppression_in_stream(self):
        indexes = np.arange(60000)
        # Both +/-10 kHz aliases after decimating by six.
        for f in (192000+10000, -192000-10000):
            x = np.exp(2j*np.pi*f*indexes/INPUT_RATE).astype(np.complex64)
            b = StreamingDecimator().process(x)
            self.assertLess(float(np.sqrt(np.mean(np.abs(b.samples)**2))), 10**(-75/20))

    def test_reset_discards_history_and_preserves_no_padding_policy(self):
        d = StreamingDecimator()
        d.process(np.ones(109, np.complex64))
        d.reset()
        empty = d.process(np.ones(FILTER_LENGTH-1, np.complex64))
        self.assertEqual(len(empty.samples), 0)
        b = d.process(np.ones(1, np.complex64))
        self.assertEqual(len(b.samples), 1)
        self.assertEqual(b.first_input_center_index, GROUP_DELAY_INPUT_SAMPLES)
        self.assertAlmostEqual(float(b.samples[0].real), 1, places=5)
        self.assertEqual(len(d.process(np.empty(0, np.complex64)).samples), 0)
        with self.assertRaises(ValueError):
            d.process(np.ones(10, np.complex128))


class ReplayTests(unittest.TestCase):
    def test_real_file_format_replay_metadata_and_chunk_sizes(self):
        raw = bytes([0, 255, 128, 127, 10, 250]) * 1000
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"source.iq"
            file.write_bytes(raw)
            a = replay(file, 2048, hashlib.sha256(raw).hexdigest())
            b = replay(file, 16)
            for key in ("source_sha256", "source_bytes", "raw_complex_samples",
                        "output_complex_samples", "first_input_center_index",
                        "last_input_center_index", "adc_rail_code_fraction"):
                self.assertEqual(a[key], b[key])
            self.assertAlmostEqual(a["output_rms_normalized"], b["output_rms_normalized"], places=6)
            self.assertEqual(file.read_bytes(), raw)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                replay(file, expected_sha256="0"*64)

    def test_odd_payload_and_invalid_chunk_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"odd.iq"
            file.write_bytes(b"abc")
            with self.assertRaises(ValueError):
                replay(file)
            file.write_bytes(b"abcd")
            with self.assertRaises(ValueError):
                replay(file, 3)


if __name__ == "__main__":
    unittest.main()
