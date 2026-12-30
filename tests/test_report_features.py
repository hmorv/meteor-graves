#!/usr/bin/env python3
"""Tests for optional report images and read-only local publication."""
import csv
import hashlib
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import numpy as np

from daily_report import write_report
from report_assets import package_spectrograms, safe_id
from report_index import report_entries, write_index
from serve_reports import ReportServer, published_file
from tests import test_report_html


def snapshot(directory):
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob("*") if p.is_file()}


class ReportAssetsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.data = self.root / "data"
        self.output = self.root / "reports"
        self.data.mkdir()
        self.report = test_report_html.ReportHtmlTests().report()
        for session in ("a", "b"):
            directory = self.data / session
            (directory / "events").mkdir(parents=True)
            (directory / "session.json").write_text(
                json.dumps({"hop_s": .02, "bin_hz": 10.0}), encoding="utf-8")
            with (directory / "events.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["id", "utc_start", "utc_end", "spectrogram"])
                writer.writeheader()
                writer.writerow({"id": "E1", "utc_start": "2026-12-21T00:00:00Z",
                                 "utc_end": "2026-12-21T00:00:00.040000Z",
                                 "spectrogram": "events/E1.npz"})
            np.savez_compressed(directory / "events" / "E1.npz",
                                utc_unix=np.array([1797811200., 1797811200.02]),
                                doppler_axis_hz=np.array([-5., 5.]),
                                power_db_x10=np.zeros((2, 2), dtype=np.int16),
                                noise_dbfs=np.zeros(2))

    def test_optional_packaging_uses_both_ids_and_preserves_input(self):
        before = snapshot(self.data)
        plain = write_report(self.report, self.data, self.output)
        self.assertFalse((plain / "spectrograms").exists())
        warnings = []
        output = write_report(self.report, self.data, self.output, True, warnings)
        self.assertEqual(warnings, [])
        for session in ("a", "b"):
            image = output / "spectrograms" / session / "E1.png"
            self.assertEqual(image.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(snapshot(self.data), before)
        self.assertEqual(json.loads((output / "summary.json").read_text(encoding="utf-8")), self.report)

    def test_missing_and_corrupt_archives_are_reported_without_stale_image(self):
        output = write_report(self.report, self.data, self.output, True)
        (self.data / "a" / "events" / "E1.npz").unlink()
        (self.data / "b" / "events" / "E1.npz").write_bytes(b"bad archive")
        before = snapshot(self.data)
        warnings = []
        write_report(self.report, self.data, self.output, True, warnings)
        self.assertEqual(len([s for s in warnings if "spectrogram unavailable" in s]), 2)
        document = (output / "report.html").read_text(encoding="utf-8")
        self.assertIn('"unavailable":["a/E1","b/E1"]', document)
        self.assertEqual(snapshot(self.data), before)

    def test_spectrogram_cache_checks_source_plot_and_image_integrity(self):
        destination = self.output / "2026-12-21"
        destination.mkdir(parents=True)
        with patch("review.plot", wraps=__import__("review").plot) as plot:
            package_spectrograms(self.report, self.data, destination)
            self.assertEqual(plot.call_count, 2)
            package_spectrograms(self.report, self.data, destination)
            self.assertEqual(plot.call_count, 2)
            image = destination / "spectrograms" / "a" / "E1.png"
            image.write_bytes(b"corrupt")
            package_spectrograms(self.report, self.data, destination)
            self.assertEqual(plot.call_count, 3)
            metadata = self.data / "b" / "session.json"
            metadata.write_text(json.dumps({"hop_s": .03, "bin_hz": 10.0}), encoding="utf-8")
            package_spectrograms(self.report, self.data, destination)
            self.assertEqual(plot.call_count, 4)
            source = self.data / "a" / "events" / "E1.npz"
            np.savez_compressed(source, utc_unix=np.array([1797811200., 1797811200.02]),
                                doppler_axis_hz=np.array([-5., 5.]),
                                power_db_x10=np.ones((2, 2), dtype=np.int16),
                                noise_dbfs=np.zeros(2))
            package_spectrograms(self.report, self.data, destination)
            self.assertEqual(plot.call_count, 5)
            from report_assets import file_digest
            with patch("report_assets.file_digest", side_effect=lambda path:
                       "changed-plot-code" if path.name == "review.py" else file_digest(path)):
                package_spectrograms(self.report, self.data, destination)
            self.assertEqual(plot.call_count, 7)
        manifest = json.loads((destination / "spectrograms" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["images"]), {"a/E1", "b/E1"})
        self.assertIn("event_archive_sha256", manifest["images"]["a/E1"])

    def test_cli_with_spectrograms_writes_only_derived_outputs(self):
        before = snapshot(self.data)
        result = subprocess.run(
            [sys.executable, "daily_report.py", "--date", "2026-12-21",
             "--data-dir", str(self.data), "--output-dir", str(self.output),
             "--with-spectrograms"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for session in ("a", "b"):
            self.assertTrue((self.output / "2026-12-21" / "spectrograms" / session / "E1.png").is_file())
        self.assertEqual(snapshot(self.data), before)

    def test_compressed_archive_error_does_not_abort_other_images(self):
        destination = self.output / "2026-12-21"
        destination.mkdir(parents=True)
        load = np.load

        def sometimes_corrupt(path, *args, **kwargs):
            if Path(path).parent.parent.name == "a":
                raise zlib.error("corrupt compressed stream")
            return load(path, *args, **kwargs)

        with patch("numpy.load", side_effect=sometimes_corrupt):
            result = package_spectrograms(self.report, self.data, destination)
        self.assertEqual(result["unavailable"], ["a/E1"])
        self.assertTrue((destination / "spectrograms" / "b" / "E1.png").is_file())

    def test_unsafe_source_and_output_paths_are_rejected(self):
        for name in ("../escape", "a.", "CON", "nul.txt", "LPT1"):
            self.assertFalse(safe_id(name))
        source = self.data / "a" / "events.csv"
        source.write_text("id,utc_start,utc_end,spectrogram\n"
                          "E1,2026-12-21T00:00:00Z,2026-12-21T00:00:01Z,../secret.npz\n",
                          encoding="utf-8")
        report = dict(self.report, events=[self.report["events"][0],
                      dict(self.report["events"][0], session_id="../escape", candidate_id="../escape/E1")])
        destination = self.output / "2026-12-21"
        destination.mkdir(parents=True)
        result = package_spectrograms(report, self.data, destination)
        self.assertEqual(set(result["unavailable"]), {"a/E1", "../escape/E1"})
        self.assertFalse((self.root / "escape").exists())
        with self.assertRaises(ValueError):
            write_report(dict(report, date_utc="../escape"), self.data, self.output)
        with self.assertRaisesRegex(ValueError, "outside"):
            write_report(self.report, self.data, self.data / "reports")

    def test_linked_image_target_is_not_overwritten(self):
        destination = self.output / "2026-12-21"
        image_dir = destination / "spectrograms" / "a"
        image_dir.mkdir(parents=True)
        protected = self.root / "protected"
        protected.write_bytes(b"preserve")
        try:
            os.link(protected, image_dir / "E1.png")
        except OSError as error:
            self.skipTest(f"Hard links unavailable: {error}")
        result = package_spectrograms(self.report, self.data, destination)
        self.assertIn("a/E1", result["unavailable"])
        self.assertEqual(protected.read_bytes(), b"preserve")

    def test_symbolic_link_paths_are_refused(self):
        destination = self.output / "2026-12-21"
        destination.mkdir(parents=True)
        linked = self.data / "a" / "events" / "E1.npz"
        original_is_symlink = Path.is_symlink
        with patch.object(Path, "is_symlink", autospec=True,
                          side_effect=lambda path: path == linked or original_is_symlink(path)):
            result = package_spectrograms(self.report, self.data, destination)
        self.assertIn("a/E1", result["unavailable"])
        self.assertTrue(any("symbolic link" in warning for warning in result["warnings"]))


class ReportPublicationTests(unittest.TestCase):
    def test_index_and_restricted_http_server(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            output = root / "published"
            destination = write_report(test_report_html.ReportHtmlTests().report(), data, output)
            (output / "secret.txt").write_text("private", encoding="utf-8")
            (output / ".runtime").mkdir()
            (output / ".runtime" / "temporary.txt").write_text("temporary", encoding="utf-8")
            image = destination / "spectrograms" / "a" / "E1.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"synthetic PNG")
            entries, warnings = report_entries(output)
            self.assertEqual(warnings, [])
            self.assertEqual(entries[0][0], "2026-12-21")
            index = (output / "index.html").read_text(encoding="utf-8")
            self.assertIn("2026-12-21/report.html", index)
            self.assertIn("2026-12-22T00:00:00Z", index)
            self.assertIn("latest recorded UTC hour", index)
            self.assertEqual(write_index(output), [])
            self.assertEqual(published_file(output, "/2026-12-21/report.html"), destination / "report.html")
            for path in ("/secret.txt", "/../secret.txt", "/2026-12-21/../../secret.txt",
                         "/2026-12-21/%2e%2e/secret.txt", "/2026-12-21/", "/2026-12-21/config.json"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    published_file(output, path)
            report_path = destination / "report.html"
            original_is_symlink = Path.is_symlink
            with patch.object(Path, "is_symlink", autospec=True,
                              side_effect=lambda path: path == report_path or original_is_symlink(path)):
                with self.assertRaises(ValueError):
                    published_file(output, "/2026-12-21/report.html")
            with ReportServer(("127.0.0.1", 0), output) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    for method, path, expected in (("GET", "/", 200),
                                                   ("GET", "/2026-12-21/report.html", 200),
                                                   ("GET", "/2026-12-21/spectrograms/a/E1.png", 200),
                                                   ("GET", "/secret.txt", 404),
                                                   ("POST", "/2026-12-21/report.html", 501)):
                        connection.request(method, path)
                        response = connection.getresponse()
                        self.assertEqual(response.status, expected)
                        response.read()
                    connection.close()
                finally:
                    server.shutdown()
                    thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
