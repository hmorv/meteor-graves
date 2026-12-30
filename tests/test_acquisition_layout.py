"""Compatibility checks for the acquisition implementation package."""
import importlib
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import detector

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "meteor_graves.acquisition"
MODULES = {
    "acquisition": "contracts",
    "airspy_backend": "airspy_backend",
    "rtl_receiver": "rtl_receiver",
    "rtlsdr_backend": "rtlsdr_backend",
    "rtl_conditioning": "rtl_conditioning",
}


class AcquisitionLayoutTests(unittest.TestCase):
    def test_legacy_and_package_imports_share_module_objects(self):
        for old, new in MODULES.items():
            with self.subTest(module=old):
                current = importlib.import_module(f"{PACKAGE}.{new}")
                legacy = importlib.import_module(old)
                self.assertIs(legacy, current)
                self.assertEqual(Path(current.__file__).resolve(),
                                 ROOT / "meteor_graves" / "acquisition" / f"{new}.py")

    def test_package_first_and_legacy_first_in_fresh_processes(self):
        for package_first in (True, False):
            with self.subTest(package_first=package_first):
                code = f"""
import importlib
pairs = {MODULES!r}
for old, new in pairs.items():
    paths = (f'{PACKAGE}.{{new}}', old)
    if not {package_first!r}:
        paths = paths[::-1]
    a, b = [importlib.import_module(path) for path in paths]
    assert a is b, (old, new)
"""
                result = subprocess.run(
                    [sys.executable, "-B", "-c", code], cwd=ROOT,
                    capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_shared_contracts_and_detector_bindings(self):
        from meteor_graves.acquisition import (
            airspy_backend, contracts, rtl_conditioning, rtl_receiver,
            rtlsdr_backend,
        )
        self.assertIs(detector.Airspy, airspy_backend.Airspy)
        for name in ("AcquisitionError", "BoundedSampleQueue", "CleanupError", "Receiver"):
            self.assertIs(getattr(detector, name), getattr(contracts, name))
        self.assertIs(airspy_backend.SampleBlock, contracts.SampleBlock)
        self.assertIs(rtl_receiver.SampleBlock, contracts.SampleBlock)
        self.assertIs(rtl_receiver.AcquisitionError, contracts.AcquisitionError)
        self.assertIs(rtl_receiver.StreamingDecimator,
                      rtl_conditioning.StreamingDecimator)
        self.assertIs(rtl_receiver.NativeRTL, rtlsdr_backend.NativeRTL)

    def test_legacy_mock_patch_targets_canonical_implementation(self):
        from meteor_graves.acquisition import rtl_receiver
        with patch("rtl_receiver.NativeRTL") as mock_native:
            self.assertIs(rtl_receiver.NativeRTL, mock_native)

    def test_filter_provenance_preserved(self):
        from meteor_graves.acquisition.rtl_conditioning import conditioning_metadata
        metadata = conditioning_metadata()
        self.assertEqual(metadata["filter_version"], "rtl-1152k-192k-fir-v1")
        self.assertEqual(metadata["filter_taps"], 109)
        self.assertEqual(
            metadata["filter_sha256_le_float32"],
            "50353f794876829941583a97f731a6119a1d1663bd39284b09fe6c91ca6a8403",
        )


if __name__ == "__main__":
    unittest.main()
