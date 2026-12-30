"""Compatibility checks for checkpoint and incremental synchronization layout."""
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "meteor_graves.synchronization"
MODULES = ("observation_checkpoint", "observation_sync", "remote_observation_sync")


class SynchronizationLayoutTests(unittest.TestCase):
    def commands(self, name):
        return (
            [sys.executable, "-B", "-S", str(ROOT / f"{name}.py")],
            [sys.executable, "-B", "-S", "-m", f"{PACKAGE}.{name}"],
            [sys.executable, "-B", "-S",
             str(ROOT / "meteor_graves" / "synchronization" / f"{name}.py")],
        )

    def test_legacy_and_package_imports_share_implementation(self):
        for name in MODULES:
            with self.subTest(module=name):
                current = importlib.import_module(f"{PACKAGE}.{name}")
                self.assertIs(importlib.import_module(name), current)
                self.assertEqual(Path(current.__file__).resolve(),
                                 ROOT / "meteor_graves" / "synchronization" / f"{name}.py")
        from meteor_graves.synchronization import (
            observation_checkpoint, observation_sync, remote_observation_sync,
        )
        self.assertIs(observation_sync.oc, observation_checkpoint)
        self.assertIs(remote_observation_sync.oc, observation_checkpoint)
        self.assertIs(remote_observation_sync.sync, observation_sync)

    def test_all_cli_forms_without_third_party_packages(self):
        with tempfile.TemporaryDirectory() as foreign_cwd:
            for name in MODULES:
                with self.subTest(module=name):
                    results = [
                        subprocess.run(command + ["--help"],
                                       cwd=ROOT if index == 1 else foreign_cwd,
                                       capture_output=True, text=True, timeout=60)
                        for index, command in enumerate(self.commands(name))
                    ]
                    for result in results:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertIn("usage:", result.stdout.lower())
                        self.assertEqual(result.stdout, results[0].stdout)
                        self.assertEqual(result.stderr, results[0].stderr)

    def test_failure_exit_status_and_stderr_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / "missing")
            cases = (
                ("observation_checkpoint", ["verify", "--bundle", missing],
                 b"Checkpoint failed:"),
                ("observation_sync", ["verify", "--store", missing],
                 b"Observation sync failed:"),
                # EOF on the stdio wire must not produce status text or
                # JSON on stdout; the client treats stdout as binary frames.
                ("remote_observation_sync", ["serve"],
                 b"Remote observation sync failed:"),
            )
            for name, args, prefix in cases:
                for index, command in enumerate(self.commands(name)):
                    with self.subTest(module=name, form=index):
                        result = subprocess.run(
                            command + args, cwd=ROOT if index == 1 else directory,
                            input=b"", capture_output=True, timeout=60,
                        )
                        self.assertEqual(result.returncode, 1, result.stderr)
                        self.assertEqual(result.stdout, b"")
                        self.assertTrue(result.stderr.startswith(prefix), result.stderr)

    def test_module_first_in_fresh_standard_library_process(self):
        code = f"""
import importlib
for name in reversed({MODULES!r}):
    current = importlib.import_module(f'{PACKAGE}.{{name}}')
    legacy = importlib.import_module(name)
    assert current is legacy, name
"""
        result = subprocess.run(
            [sys.executable, "-B", "-S", "-c", code], cwd=ROOT,
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
