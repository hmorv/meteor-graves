# Experimental RTL-SDR native transport diagnostic

## Scope

Phase 3 adds `rtlsdr_backend.py` and `diagnose_rtlsdr.py`. They are
independent of the Airspy adapter, detector, recorder, service and campaign
data. They exercise only native USB acquisition, bounded raw-buffer
transport and [digital conditioning](rtl-conditioning.md), with no FFT,
event detection or archive writer.

The binding uses the standard Osmocom
[public C API header](https://github.com/osmocom/rtl-sdr/blob/master/include/rtl-sdr.h):
explicit library and receiver identification, checked configuration calls,
blocking asynchronous read, a copied byte buffer in the callback, explicit
cancellation and close after read-thread completion. Do not assume the
driver can be interrupted safely from an arbitrary callback or that an
unresponsive native call can be forcibly stopped by Python alone.

A compatible library must be provided explicitly by filesystem path; the
diagnostic records the resolved path and SHA-256. A user-reported driver
build label is optional and is never inferred from the file hash. It does
not install or replace the system library. Phase 3 accepts the R820T/R828D
tuner types, but does not establish hardware qualification for either.
The actual initial hardware target is the already identified Blog V4.
Do not infer V4 support solely from a tuner number.

## Configuration and loss contract

The fixed diagnostic configuration is nominal 143.040 MHz, native
1.152 MS/s, 192 kS/s effective after conditioning, manual tuner gain
(default 28.0 dB). The exact serial must match one enumerated device and
be confirmed again after open. The requested gain must occur in the
driver's supported list. Rate, tuning, gain, direct sampling and zero
hardware PPM correction are checked by driver readback. The bias tee
and digital AGC are explicitly requested off, and tuner manual gain mode
is requested; the successful return codes acknowledge those controls,
not independent measurements of physical settings. The receiver is not
retuned while streaming.

The legacy callback exposes a buffer pointer and byte count, not an
ADC sequence counter or controller loss count. A successful diagnostic
does not mean all native samples were delivered. The metadata explicitly
uses JSON null for the unsupported exact loss count. Unknown loss is a
capability limitation, not evidence that a specific loss occurred.

The callback copies fixed-size, complete buffers into an application
queue. Defaults: 131,072 bytes per buffer (65,536 native complex pairs),
12 native buffers and 16 application queue blocks (2 MiB maximum queued
payload). Buffers are never referenced after returning to the driver.
The consumer normalizes and decimates; it never invents samples. On an
observed anomaly (short/odd/empty callback, null pointer, queue overflow,
consumer exception, unexpected read return or callback stall), the
diagnostic fails and does not continue consuming another segment. A
failure leaves an explicit count of any accepted but unprocessed prefix.

All transport sample counts are in native complex sample pairs unless
labelled bytes. The two conservation identities are:

- received complete pairs = accepted + rejected + post-stop unaccepted;
- accepted = dequeued + pending.

Malformed odd/empty callback payloads are separately classified in bytes,
not attributed an exact valid IQ count. The conditioning output count is
verified for the processed prefix. A controlled stop drains the accepted
prefix only after successful native cancellation and return; callbacks
after the stop boundary are counted separately. No zero-padding or
retry across a discontinuity is permitted. Driver-buffer samples that
never reached a callback cannot be counted by this adapter.

The recorded wall and monotonic stamps are callback arrival observations.
Sample-grid residuals and wall-minus-monotonic changes are diagnostics,
not calibrated latency or ADC time. Digital filter end offsets account
only for the FIR/sample-grid convention documented in Phase 2.
UTC synchronization and recorder-level unknown-loss policy are still
needed before scientific recording.

## Short real-device test

Use the isolated test host and the already compiled compatible library.
Confirm no other process owns the dongle. Do not run this against the
campaign receiver or modify the station service. If the device has been
reconnected, its USB permissions may have changed; check the current device
node and grant only the needed local user access. Do not use blanket
permissions or run the diagnostic as root.

```sh
cd ~/meteor-graves-validation
/usr/bin/python3 -B -m unittest -v tests.test_rtlsdr_backend tests.test_rtl_conditioning

vcgencmd get_throttled
timeout -s INT -k 10s 35s /usr/bin/python3 -B -m tools.diagnose_rtlsdr \
    --library "$HOME/rtl-sdr-dev/install/lib/librtlsdr.so" \
    --serial YOUR_EXACT_SERIAL \
    --driver-build "v2.0.2 (619ac3186ea0ffc092615e1f59f7397e5e6f668c)" \
    --seconds 10
echo "Exit code: $?"
vcgencmd get_throttled
```

The external `timeout` is intentional: it bounds the process lifetime even
if the native open/read/cancel/close call never returns. A forced kill is a
failed diagnostic, not graceful shutdown; verify that the device is
released before attempting another test. In-process cancellation has a
five-second join budget, and the adapter refuses to close an active
native read thread. The callback never invokes the native cancellation
function; only the supervising thread does. If the read thread remains
alive when the in-process budget expires, the CLI emits its failure JSON
and exits the process directly rather than running interpreter finalizers
with a potentially active native callback. Verify device release after any
such failure. The outer watchdog is still required for blocking native
calls that never return to Python at all.

The JSON result should show `diagnostic_complete` (exit 0), accounting
consistent, positive conditioned count, no unexpected or rejected native
callbacks, no unprocessed accepted prefix, and native read/cancel return
codes of zero. Compare processed nominal duration to the requested ten
seconds, application queue peak versus capacity, maximum callback interval
and conditioning wall-to-nominal ratio. These measurements are not a
real-time certification; ten seconds is a functional check only.
The diagnostic report keeps controller-reported loss null even on
success. A timeout, error or interruption returns nonzero. No observation
files are written.

The WPSD Pi 3 has reported undervoltage since USB receiver connection.
Do not start a functional test while current undervoltage is present,
and do not treat a short test as power/endurance validation. Do not use
this host for scientific observations. A stable target host and independent
RF/clock calibration remain necessary.

## Validation and integration status

Development validation on Linux x86_64 (Python 3.11.18, NumPy 1.24.4,
SciPy 1.10.1 and Matplotlib 3.7.5): all 18 new tests passed.
Full unittest discovery ran 408 tests in 45.213 s, with 399 passes,
nine optional browser tests skipped and zero failures.

New hardware-free tests cover exact serial selection, ambiguity, opened
identity, driver readback and control failures, close failure, ownership
of native callback bytes, overflow, malformed buffers, startup-cancel
race, stop timeout, refusal to close an active read, unexpected driver
return, stalls, consumer failure, initialization argument cleanup, and
controlled finite conditioning.

## Reported live Blog V4 functional check (28 December 2026)

On the separate WPSD Pi 3 the maintainer reported 26/26 backend and
conditioning tests passing in 2.634 s. Following temporary USB-node
permission correction, the 10-second native diagnostic returned exit 0.
The resolved library was librtlsdr.so.2.0.1, with SHA-256
`cf35651349f1397892824ea81c616d4bc5951890b4bd7b33135a45b29ca33a95`;
the source build was reported as v2.0.2 commit
`619ac3186ea0ffc092615e1f59f7397e5e6f668c`.
Readbacks matched 143.040 MHz, 1.152 MS/s and manual 28.0 dB gain.
There were 175 complete callbacks: 11,468,800 native IQ pairs accepted,
dequeued and conditioned, 1,911,449 effective complex samples, and no
rejected or pending native pairs. Peak application queue occupancy was
1/16 blocks. Native read and cancel returned zero and the kernel driver
was reattached. Nominal processed duration was 9.9555556 s; conditioning
and metrics wall time was 7.2592708 s (72.9168% of nominal duration).
Maximum accepted callback interval was 0.057959252 s and maximum
callback-grid residual 0.000934476 s; these are arrival diagnostics,
not ADC accuracy or proof of loss-free acquisition. Historical
throttling flags remained 0x50000 before and after the test, not a
power endurance qualification.

Phase 4 introduces the separately marked [finite recorder test](rtl-recorder-test.md).
Integrated real-device operation, sustained performance, power stability
and RF characterization remain separate gates.
