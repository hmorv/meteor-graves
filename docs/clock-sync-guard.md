# Systemd acquisition clock synchronization guard

Status: implementation and deterministic software tests; field validation
and any deployment require maintainer verification.

## Why this exists

The 28 December 2026 power-loss reboot exposed a startup timing hazard:
the NTP client stepped the host clock after acquisition had already
anchored its sample timestamps. See [incident record](power-loss-20261228.md).
The detector already records clock discontinuities and preserves its sample
clock. This guard changes service startup policy only; it does not change
the detector's timestamp policy or rewrite any observations.

The existing service orders startup after `time-sync.target`, which is not
by itself a guarantee of effective NTP synchronization. The
[systemd 252 time-wait-sync documentation](https://www.freedesktop.org/software/systemd/man/252/systemd-time-wait-sync.service.html)
describes the separate synchronization waiting service. We do not change
the system's global time services or their enablement.

## Behavior

- An `ExecStartPre` process checks
  `/usr/bin/timedatectl show --property=NTPSynchronized --value`.
- Only successful command completion with exactly `yes` after trimming
  surrounding whitespace permits startup.
- A monotonic 120-second deadline limits each attempt; polls are separated
  by two seconds, and individual queries are bounded by three seconds and
  the remaining budget. A clock step cannot extend the wait.
- A timeout, unavailable command, unrecognized result or persistent status
  of `no` fails the pre-start command. No acquisition begins in that attempt.
  The existing `Restart=on-failure` / `RestartSec=30` policy can then retry,
  subject to other systemd start limits and overrides.
- The example drop-in sets `TimeoutStartSec=150s` to allow for the bounded
  helper, including startup overhead. It does not replace ExecStart, the
  working directory, user, detector version, scientific settings, output
  directory or existing restart policy.

The helper uses only Python's standard library. The deployment requires a
systemd host with Python 3 and a working NTP service exposed through
timedatectl. The synchronization status is a host-reported readiness
indicator, **not** a measurement or guarantee of absolute UTC accuracy.
It does not prevent subsequent NTP steps, monitor continuous synchronization
or correct historical UTC timestamps. Manual detector runs bypass the guard.
If NTP cannot synchronize, acquisition is deliberately withheld; the
maintainer must restore synchronization or explicitly choose a different
operating policy.

## Validation and deployment on an existing station

Do not replace an existing customized service file or its experimental
detector override. Before making changes, record the effective service
configuration, UTC, verified NTP status, running detector/session and
software provenance. Keep the existing receiver running:

```bash
date -u
timedatectl show -p NTPSynchronized --value
systemctl --no-pager --full cat meteor-graves.service
systemctl show meteor-graves.service -p MainPID -p ExecStart -p Restart -p RestartUSec
```

From the reviewed development checkout, test without accessing the receiver:

```bash
python3 -B -m unittest -v tests.test_clock_sync
python3 -B wait_for_clock_sync.py --timeout 5 --poll 1
```

Only after confirming that the named destination files do not already
contain unrelated configuration, install the isolated drop-in (root-owned
helper, no live data access):

```bash
sudo install -D -m 0644 wait_for_clock_sync.py /usr/local/lib/meteor-graves/wait_for_clock_sync.py
sudo install -D -m 0644 examples/systemd/30-clock-sync.conf /etc/systemd/system/meteor-graves.service.d/30-clock-sync.conf
sudo systemd-analyze verify /etc/systemd/system/meteor-graves.service
sudo systemctl daemon-reload
systemctl --no-pager --full cat meteor-graves.service
systemctl show meteor-graves.service -p MainPID -p ExecStart -p ExecStartPre -p Restart -p RestartUSec -p TimeoutStartUSec
```

Check that the PID and effective ExecStart are unchanged and that the new
ExecStartPre and startup timeout are present. Reloading the unit manager
does not apply the pre-start guard retroactively to the running process.
The next service start will run it. Do not restart a healthy campaign
acquisition merely to test the guard. If the verification command fails,
do not reload; investigate before activation.

At the next authorized start, retain the journal evidence showing the
guard's decision, subsequent acquisition, session metadata, first archive
and callback offset. Confirm that the restart policy is still effective.
Validate a boot with delayed NTP in a non-observing test environment (or
during separately approved maintenance), not by changing the live clock,
disabling live NTP or cutting power. The mock tests do not establish real
network behavior or field UTC accuracy.

## Rollback

Remove only the added drop-in and reload systemd; leave the earlier
detector overrides and all observation datasets untouched:

```bash
sudo rm /etc/systemd/system/meteor-graves.service.d/30-clock-sync.conf
sudo systemctl daemon-reload
systemctl --no-pager --full cat meteor-graves.service
```

A root-owned helper left in /usr/local/lib is harmless without the
drop-in. Removing the drop-in does not restart the detector. If acquisition
was withheld, restore the previous policy only as an explicit operational
decision and document the synchronization status and UTC uncertainty.

## Raspberry Pi deployment verification (2026-12-28)

Deployment verified at 12:37:29 UTC on the observing Raspberry Pi 4.

- Windows regression: 379 discovered, 369 passed, 10 skipped.
- Linux regression: 379 discovered, 370 passed, 9 skipped.
- ARM64 clock synchronization tests: 10 passed, 0 failed.
- Installed synchronization helper executed successfully as user pi.
- Systemd configuration verification passed.
- Clock synchronization drop-in installed without interrupting acquisition.
- Detector PID remained unchanged: 2200.
- Experimental detector 1.2.0-dev and async writer settings preserved.
- Startup guard timeout: 120 seconds; poll interval: 2 seconds.
- Systemd startup timeout: 150 seconds.
- Existing restart delay: 30 seconds.
- Archive S000029.npz: 1407 valid frames, zero reported gaps or sample losses.
- Recorded callback offset: +0.373 ms.

Actual service startup with delayed NTP remains pending field validation.
No deliberate restart was performed during the observing campaign.
