#!/usr/bin/env python3
"""Deterministic regression tests for the detector; no RF hardware is required."""
import csv
import json
import math
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

from detector import DEFAULTS, RADAR, Recorder, synth


class DetectorRegressionTests(unittest.TestCase):
    def run_synthetic_session(self, blocks=None):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        config = DEFAULTS.copy()
        config["min_free_gib"] = 0
        recorder = Recorder(
            config,
            192000,
            temporary_directory.name,
            True,
            {"test": True},
        )
        if blocks is None:
            blocks = synth(192000, 30, config["center_hz"], seed=42)
        for samples, stamp, dropped in blocks:
            recorder.feed(samples, stamp, dropped)
        recorder.close()

        with (recorder.path / "events.csv").open(
            newline="", encoding="utf-8"
        ) as stream:
            events = list(csv.DictReader(stream))
        metadata = json.loads((recorder.path / "session.json").read_text())
        health = [
            json.loads(line)
            for line in (recorder.path / "health.jsonl").read_text().splitlines()
        ]
        with np.load(next((recorder.path / "spectra").glob("S*.npz"))) as archive:
            spectra = {key: archive[key].copy() for key in archive.files}
        event_spectra = {}
        for event in events:
            with np.load(recorder.path / event["spectrogram"]) as archive:
                event_spectra[event["id"]] = {
                    key: archive[key].copy() for key in archive.files
                }
        return events, metadata, health, spectra, event_spectra

    def portable_reference_blocks(self, fs, seconds, center):
        seed = 42
        block_size = 8192
        start = 1700000000.0
        amplitude = math.sqrt(3.0) * 0.002
        mask64 = np.uint64(0xFFFFFFFFFFFFFFFF)

        def uniform_noise(indices, stream):
            values = indices + np.uint64(seed + stream * 0x9E3779B9)
            values = (values ^ (values >> np.uint64(30))) * np.uint64(
                0xBF58476D1CE4E5B9
            )
            values = (values ^ (values >> np.uint64(27))) * np.uint64(
                0x94D049BB133111EB
            )
            values ^= values >> np.uint64(31)
            values &= mask64
            return (values >> np.uint64(11)).astype(np.float64) / 2**53 - 0.5

        for position in range(0, int(fs * seconds), block_size):
            count = min(block_size, int(fs * seconds) - position)
            sample_indices = np.arange(
                position, position + count, dtype=np.uint64
            )
            t = np.arange(position, position + count, dtype=np.float64) / fs
            real = uniform_noise(sample_indices, 0) * amplitude
            imaginary = uniform_noise(sample_indices, 1) * amplitude
            samples = real + 1j * imaginary
            frequency_offset = RADAR - center
            samples += 0.0007 * np.exp(
                2j * np.pi * (frequency_offset - 1300) * t
            )
            for start_s, duration, doppler, chirp, echo_amplitude in (
                (12, 0.35, 300, 0, 0.002),
                (17, 1.1, -550, 130, 0.002),
                (23, 0.12, 950, -300, 0.003),
            ):
                selected = (t >= start_s) & (t < start_s + duration)
                relative_time = t[selected] - start_s
                samples[selected] += echo_amplitude * np.exp(
                    2j
                    * np.pi
                    * (
                        (frequency_offset + doppler) * relative_time
                        + 0.5 * chirp * relative_time**2
                    )
                )
            yield (
                samples.astype(np.complex64),
                start + (position + count) / fs,
                0,
            )

    def test_synthetic_numerical_and_format_baseline(self):
        reference_directory = Path(__file__).parent / "tests" / "fixtures"
        manifest = json.loads(
            (reference_directory / "detector_v1_0_reference.json").read_text(
                encoding="utf-8"
            )
        )
        with np.load(
            reference_directory / "detector_v1_0_reference.npz",
            allow_pickle=False,
        ) as reference_archive:
            reference = {
                key: reference_archive[key].copy()
                for key in reference_archive.files
            }

        events, metadata, health, spectra, event_spectra = self.run_synthetic_session(
            self.portable_reference_blocks(
                manifest["sample_rate"],
                manifest["duration_s"],
                DEFAULTS["center_hz"],
            )
        )

        self.assertEqual(
            list(events[0]),
            [
                "id",
                "utc_start",
                "utc_end",
                "duration_s",
                "peak_bin_snr_db",
                "doppler_peak_hz",
                "doppler_min_hz",
                "doppler_max_hz",
                "hits",
                "quality",
                "segment",
                "spectrogram",
            ],
        )
        self.assertEqual(len(events), manifest["candidate_count"])
        for event, expected in zip(events, manifest["events"]):
            self.assertEqual(event["id"], expected["id"])
            self.assertEqual(int(event["hits"]), expected["hits"])
            self.assertEqual(event["quality"], expected["quality"])
            self.assertLessEqual(
                abs(float(event["duration_s"]) - expected["duration_s"]),
                manifest["tolerances"]["duration_s"],
            )
            self.assertLessEqual(
                abs(float(event["peak_bin_snr_db"]) - expected["peak_bin_snr_db"]),
                manifest["tolerances"]["snr_db"],
            )
            self.assertLessEqual(
                abs(float(event["doppler_peak_hz"]) - expected["doppler_peak_hz"]),
                manifest["tolerances"]["doppler_hz"],
            )

        self.assertEqual(metadata["fft_size"], manifest["fft_size"])
        self.assertEqual(metadata["hop_samples"], manifest["hop_samples"])
        self.assertEqual(metadata["window"], "Hann")
        self.assertEqual(metadata["config"]["threshold_db"], 13)
        self.assertTrue(
            {
                "version",
                "config",
                "source",
                "sample_rate",
                "fft_size",
                "hop_samples",
                "bin_hz",
                "hop_s",
                "window",
                "power",
            }.issubset(metadata)
        )
        self.assertTrue(
            {"archive", "stop"}.issubset(
                {record["type"] for record in health}
            )
        )
        self.assertTrue(all({"utc", "type"}.issubset(record) for record in health))
        archive_health = next(record for record in health if record["type"] == "archive")
        self.assertTrue(
            {
                "file",
                "first_utc",
                "last_utc",
                "frames",
                "valid_frames",
                "broadband_frames",
                "valid_seconds",
                "free_gib",
                "gaps",
                "lost_samples",
                "events",
                "callback_offset_s",
            }.issubset(archive_health)
        )
        self.assertIn("lost_samples", health[-1])

        self.assertEqual(
            spectra["power_db_x10"].shape,
            tuple(manifest["spectra_shape"]),
        )
        self.assertEqual(set(spectra), set(manifest["npz_fields"]))
        for key, dtype in manifest["npz_dtypes"].items():
            if key == "segment":
                self.assertIn(
                    spectra[key].dtype,
                    (np.dtype(np.int32), np.dtype(np.int64)),
                )
            else:
                self.assertEqual(str(spectra[key].dtype), dtype)
        # One unit here is the archive's 0.1 dB quantization step.
        power_tolerance = manifest["tolerances"]["power_db_x10"]
        np.testing.assert_array_less(
            np.abs(
                spectra["power_db_x10"].astype(np.int32)
                - reference["spectra_power_db_x10"].astype(np.int32)
            ),
            power_tolerance + 1,
        )
        for key in ("valid", "broadband"):
            np.testing.assert_array_equal(
                spectra[key], reference[f"spectra_{key}"]
            )
        np.testing.assert_array_equal(
            spectra["segment"].astype(np.int64),
            reference["spectra_segment"].astype(np.int64),
        )
        np.testing.assert_allclose(
            spectra["doppler_axis_hz"],
            reference["spectra_doppler_axis_hz"],
            rtol=0,
            atol=manifest["tolerances"]["frequency_hz"],
        )
        np.testing.assert_allclose(
            spectra["utc_unix"] - spectra["utc_unix"][0],
            reference["spectra_utc_relative_s"],
            rtol=0,
            atol=manifest["tolerances"]["timestamp_s"],
        )
        np.testing.assert_allclose(
            spectra["noise_dbfs"],
            reference["spectra_noise_dbfs"],
            rtol=0,
            atol=manifest["tolerances"]["noise_db"],
        )
        np.testing.assert_allclose(
            spectra["peak_bin_snr_db"],
            reference["spectra_peak_bin_snr_db"],
            rtol=0,
            atol=manifest["tolerances"]["snr_db"],
        )
        np.testing.assert_allclose(
            spectra["peak_doppler_hz"],
            reference["spectra_peak_doppler_hz"],
            rtol=0,
            atol=manifest["tolerances"]["doppler_hz"],
        )

        for event in events:
            saved = event_spectra[event["id"]]
            self.assertEqual(set(saved), set(manifest["npz_fields"]))
            self.assertEqual(
                saved["power_db_x10"].shape[1], manifest["spectra_shape"][1]
            )
            for key, dtype in manifest["npz_dtypes"].items():
                if key == "segment":
                    self.assertIn(
                        saved[key].dtype,
                        (np.dtype(np.int32), np.dtype(np.int64)),
                    )
                else:
                    self.assertEqual(str(saved[key].dtype), dtype)
            self.assertTrue(np.all(np.diff(saved["utc_unix"]) > 0))
        self.assertEqual(
            [event_spectra[event["id"]]["power_db_x10"].shape for event in events],
            [tuple(shape) for shape in manifest["event_spectra_shapes"]],
        )
        expected_offsets = np.cumsum(
            [0] + [shape[0] for shape in manifest["event_spectra_shapes"]]
        )
        np.testing.assert_array_equal(
            reference["event_offsets"], expected_offsets
        )
        actual_event_power = np.concatenate(
            [
                event_spectra[event["id"]]["power_db_x10"]
                for event in events
            ],
            axis=0,
        )
        np.testing.assert_array_less(
            np.abs(
                actual_event_power.astype(np.int32)
                - reference["event_power_db_x10"].astype(np.int32)
            ),
            power_tolerance + 1,
        )

    def test_seeded_spectral_values_are_repeatable(self):
        first = self.run_synthetic_session()
        second = self.run_synthetic_session()
        for first_event, second_event in zip(first[0], second[0]):
            for key in first_event:
                if key not in {"utc_start", "utc_end"}:
                    self.assertEqual(first_event[key], second_event[key])
        for key in first[3]:
            if key == "utc_unix":
                continue
            np.testing.assert_array_equal(first[3][key], second[3][key])
        for event_id in first[4]:
            for key in first[4][event_id]:
                if key == "utc_unix":
                    continue
                np.testing.assert_array_equal(
                    first[4][event_id][key], second[4][event_id][key]
                )

    def test_reported_gap_starts_a_new_segment(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        config = DEFAULTS.copy()
        config["min_free_gib"] = 0
        recorder = Recorder(
            config, 192000, temporary_directory.name, True, {"test": "gap"}
        )
        samples = np.zeros(32768, dtype=np.complex64)
        stamp = time.time()
        recorder.feed(samples, stamp, 0)
        recorder.feed(samples, stamp + 1, 96000)
        recorder.close()

        self.assertEqual(recorder.gaps, 1)
        self.assertEqual(recorder.drop_total, 96000)
        segment_ids = set()
        for path in (recorder.path / "spectra").glob("S*.npz"):
            with np.load(path) as archive:
                segment_ids.update(np.unique(archive["segment"]).tolist())
        self.assertEqual(len(segment_ids), 2)


if __name__ == "__main__":
    unittest.main()
