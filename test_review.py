#!/usr/bin/env python3
"""Tests for incremental manual review and interrupted-session handling."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np

from review import review, update_manual_review


class ManualReviewTests(unittest.TestCase):
    def test_existing_classifications_are_preserved_and_new_ids_are_added(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "manual_review.csv"
            path.write_text(
                "id,classification,notes\nE000001,meteor_probable,checked by reviewer\n",
                encoding="utf-8",
            )
            events = [{"id": "E000001"}, {"id": "E000002"}]

            update_manual_review(path, events)
            update_manual_review(path, events)

            with path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            rows[0],
            {
                "id": "E000001",
                "classification": "meteor_probable",
                "notes": "checked by reviewer",
            },
        )
        self.assertEqual(rows[1]["id"], "E000002")
        self.assertEqual(rows[1]["classification"], "pending")

    def test_failed_atomic_replace_keeps_original_file_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "manual_review.csv"
            path.write_text(
                "id,classification,notes\nE000001,pending,original\n",
                encoding="utf-8",
            )
            original = path.read_bytes()
            with patch("review.os.replace", side_effect=OSError("replace failed")):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    update_manual_review(path, [{"id": "E000002"}])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(temporary_directory).glob("*.tmp")), [])


class IncompleteSessionTests(unittest.TestCase):
    def test_archived_spectra_and_event_can_be_plotted_and_reviewed(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            session = Path(temporary_directory) / "session"
            spectra = session / "spectra"
            events_directory = session / "events"
            spectra.mkdir(parents=True)
            events_directory.mkdir()
            timestamp = datetime(
                2026, 12, 21, 18, 0, tzinfo=timezone.utc
            ).timestamp()
            metadata = {
                "hop_s": 0.02,
                "bin_hz": 10.0,
                "simulation": False,
            }
            (session / "session.json").write_text(
                json.dumps(metadata), encoding="utf-8"
            )
            archive = {
                "utc_unix": np.array([timestamp, timestamp + 0.02]),
                "doppler_axis_hz": np.array([-5.0, 5.0]),
                "power_db_x10": np.zeros((2, 2), dtype=np.int16),
                "valid": np.ones(2, dtype=bool),
                "broadband": np.zeros(2, dtype=bool),
                "noise_dbfs": np.zeros(2, dtype=np.float32),
            }
            np.savez_compressed(spectra / "S000001.npz", **archive)
            np.savez_compressed(events_directory / "E000001.npz", **archive)
            (session / "events.csv").write_text(
                "id,utc_start,utc_end,duration_s,peak_bin_snr_db,"
                "doppler_peak_hz,doppler_min_hz,doppler_max_hz,hits,"
                "quality,segment,spectrogram\n"
                "E000001,2026-12-21T18:00:00+00:00,"
                "2026-12-21T18:00:00.040000+00:00,0.04,15,0,0,0,2,"
                "candidate,0,events/E000001.npz\n",
                encoding="utf-8",
            )

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                review(session, plots=True, archive="S000001.npz")

            self.assertTrue((session / "review" / "E000001.png").is_file())
            self.assertTrue((session / "review" / "S000001.png").is_file())
            with (session / "review" / "manual_review.csv").open(
                newline="", encoding="utf-8"
            ) as stream:
                self.assertEqual(
                    list(csv.DictReader(stream))[0]["id"], "E000001"
                )

    def test_missing_event_and_spectra_files_leave_a_reviewable_session(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            session = Path(temporary_directory) / "session"
            session.mkdir()
            metadata = {"hop_s": 0.02, "bin_hz": 10.0, "simulation": False}
            metadata_path = session / "session.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            original_metadata = metadata_path.read_bytes()
            standard_output = io.StringIO()
            standard_error = io.StringIO()
            with redirect_stdout(standard_output), redirect_stderr(standard_error):
                review(session)

            self.assertIn("WARNING:", standard_error.getvalue())
            self.assertIn("0 candidates", standard_output.getvalue())
            self.assertEqual(metadata_path.read_bytes(), original_metadata)
            with (session / "review" / "manual_review.csv").open(
                newline="", encoding="utf-8"
            ) as stream:
                self.assertEqual(
                    list(csv.reader(stream)),
                    [["id", "classification", "notes"]],
                )

    def test_incomplete_event_row_is_ignored_without_losing_existing_review(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            session = Path(temporary_directory) / "session"
            session.mkdir()
            (session / "session.json").write_text(
                json.dumps({"hop_s": 0.02, "bin_hz": 10.0}),
                encoding="utf-8",
            )
            (session / "events.csv").write_text(
                "id,utc_start,utc_end,duration_s,peak_bin_snr_db,"
                "doppler_peak_hz,doppler_min_hz,doppler_max_hz,hits,"
                "quality,segment,spectrogram\n"
                "E000001,2026-12-21T18:00:00Z\n",
                encoding="utf-8",
            )
            review_directory = session / "review"
            review_directory.mkdir()
            manual_path = review_directory / "manual_review.csv"
            manual_path.write_text(
                "id,classification,notes\nE000009,unknown,keep this\n",
                encoding="utf-8",
            )
            standard_error = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(standard_error):
                review(session)

            self.assertIn("incomplete event row", standard_error.getvalue())
            with manual_path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(
                rows,
                [{"id": "E000009", "classification": "unknown", "notes": "keep this"}],
            )

    def test_corrupt_metadata_fails_clearly_without_writing_review_outputs(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            session = Path(temporary_directory) / "session"
            session.mkdir()
            (session / "session.json").write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "incomplete or unreadable"):
                review(session)
            self.assertFalse((session / "review").exists())


if __name__ == "__main__":
    unittest.main()
