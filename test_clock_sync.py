import contextlib
import io
import subprocess
import unittest
from unittest.mock import patch

import wait_for_clock_sync as gate


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class ProbeTests(unittest.TestCase):
    def test_only_explicit_yes_is_ready(self):
        for value, expected in [("yes\n", True), ("no\n", False),
                                ("", False), ("unknown", False),
                                ("yes\nno\n", False), ("YES", False)]:
            with self.subTest(value=value), patch.object(
                    gate.subprocess, "run",
                    return_value=subprocess.CompletedProcess(
                        gate.TIMEDATECTL, 0, stdout=value, stderr="")) as run:
                self.assertEqual(gate.probe_sync(0.5)[0], expected)
                run.assert_called_once_with(
                    gate.TIMEDATECTL, capture_output=True, text=True,
                    timeout=0.5, check=False)

    def test_nonzero_exit_with_yes_is_not_ready(self):
        with patch.object(gate.subprocess, "run", return_value=
                          subprocess.CompletedProcess(gate.TIMEDATECTL, 1,
                                                      stdout="yes\n", stderr="")):
            self.assertFalse(gate.probe_sync(1)[0])

    def test_command_unavailable_or_timed_out_is_not_ready(self):
        for error in [FileNotFoundError("missing"),
                      PermissionError("denied"),
                      subprocess.TimeoutExpired(gate.TIMEDATECTL, 1),
                      UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad byte")]:
            with self.subTest(error=error), patch.object(
                    gate.subprocess, "run", side_effect=error):
                self.assertFalse(gate.probe_sync(1)[0])


class WaitTests(unittest.TestCase):
    def run_wait(self, responses, timeout=5, poll=2, probe_duration=0):
        clock = FakeClock()
        messages = []
        calls = []
        answers = iter(responses)

        def probe(query_timeout):
            calls.append(query_timeout)
            clock.now += min(query_timeout, probe_duration)
            return next(answers)

        result = gate.wait_for_sync(
            timeout, poll, probe=probe, monotonic=clock.monotonic,
            sleep=clock.sleep, report=messages.append)
        return result, clock, messages, calls

    def test_ready_immediately(self):
        result, clock, messages, calls = self.run_wait([(True, "yes")])
        self.assertTrue(result)
        self.assertEqual(clock.sleeps, [])
        self.assertEqual(calls, [3])
        self.assertIn("acquisition may start", messages[-1])

    def test_waits_until_ready(self):
        result, clock, messages, calls = self.run_wait(
            [(False, "no"), (False, "no"), (True, "yes")])
        self.assertTrue(result)
        self.assertEqual(clock.sleeps, [2, 2])
        self.assertEqual(calls, [3, 3, 1])
        self.assertEqual(sum(m.endswith(": no") for m in messages), 1)

    def test_unavailable_never_starts_and_wait_is_bounded(self):
        result, clock, messages, calls = self.run_wait(
            [(False, "error")] * 3)
        self.assertFalse(result)
        self.assertEqual(clock.now, 5)
        self.assertEqual(clock.sleeps, [2, 2, 1])
        self.assertEqual(calls, [3, 3, 1])
        self.assertIn("acquisition must not start", messages[-1])

    def test_probe_timeout_respects_remaining_budget(self):
        result, clock, messages, calls = self.run_wait(
            [(False, "timed out")], timeout=1, probe_duration=3)
        self.assertFalse(result)
        self.assertEqual(calls, [1])
        self.assertEqual(clock.now, 1)
        self.assertEqual(clock.sleeps, [])

    def test_late_ready_does_not_pass_deadline(self):
        result, clock, messages, calls = self.run_wait(
            [(True, "yes")], timeout=1, probe_duration=3)
        self.assertFalse(result)
        self.assertEqual(clock.now, 1)

    def test_cli_exit_status_and_defaults(self):
        for result, status in [(True, 0), (False, 1)]:
            with self.subTest(result=result), patch.object(
                    gate, "wait_for_sync", return_value=result) as wait:
                self.assertEqual(gate.main([]), status)
                self.assertEqual(wait.call_args.args, (120, 2))

    def test_cli_rejects_nonpositive_or_invalid_timeout(self):
        for value in ["0", "-1", "invalid"]:
            with self.subTest(value=value), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    gate.main(["--timeout", value])
                self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
