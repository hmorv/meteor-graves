#!/usr/bin/env python3
"""Fail-closed, bounded systemd pre-start check for host clock synchronization."""

import argparse
import subprocess
import time

TIMEDATECTL = (
    "/usr/bin/timedatectl", "show", "--property=NTPSynchronized", "--value"
)
PROBE_TIMEOUT_S = 3.0


def probe_sync(timeout):
    """Return readiness and a short diagnostic; only an explicit yes is ready."""
    try:
        result = subprocess.run(
            TIMEDATECTL, capture_output=True, text=True, timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "timedatectl query timed out"
    except (OSError, UnicodeError) as exc:
        return False, f"timedatectl unavailable: {exc}"

    if result.returncode != 0:
        return False, f"timedatectl failed (exit {result.returncode})"
    value = result.stdout.strip()
    if value == "yes":
        return True, "NTPSynchronized=yes"
    if value == "no":
        return False, "NTPSynchronized=no"
    return False, "timedatectl returned an unexpected synchronization value"


def wait_for_sync(timeout_s, poll_s, *, probe=probe_sync,
                  monotonic=time.monotonic, sleep=time.sleep, report=print):
    """Wait for synchronization using elapsed time, not the adjustable UTC clock."""
    deadline = monotonic() + timeout_s
    report(f"Clock sync gate: waiting up to {timeout_s:g} s")
    previous = None
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            report("Clock sync gate: timeout; acquisition must not start")
            return False
        ready, diagnostic = probe(min(PROBE_TIMEOUT_S, remaining))
        remaining = deadline - monotonic()
        if ready and remaining > 0:
            report(f"Clock sync gate: {diagnostic}; acquisition may start")
            return True
        if not ready and diagnostic != previous:
            report(f"Clock sync gate: {diagnostic}")
            previous = diagnostic
        if remaining > 0:
            sleep(min(poll_s, remaining))


def positive_seconds(value):
    seconds = int(value)
    if seconds <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return seconds


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=positive_seconds, default=120,
                        help="maximum wait in seconds (default: 120)")
    parser.add_argument("--poll", type=positive_seconds, default=2,
                        help="poll interval in seconds (default: 2)")
    args = parser.parse_args(argv)
    return 0 if wait_for_sync(args.timeout, args.poll,
                              report=lambda msg: print(msg, flush=True)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
