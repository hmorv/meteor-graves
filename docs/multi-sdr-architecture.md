# Multi-SDR architecture

**Status:** phases 1–4 development work implemented; no field deployment.
The existing Airspy adapter is separated from the recorder. Standalone
RTL-SDR conditioning and native transport have reported ARMhf replay and
short live diagnostic evidence. The detector now admits finite,
explicitly isolated RTL test sessions only, with unsupported controller
loss recorded as null. A finite integrated ARMhf Pi 3 audit has passed after an earlier queue
overflow. Intended-host sustained performance, continuity qualification
and calibration remain pending.

## Current source layout

The receiver implementations now reside in `meteor_graves/acquisition/`:
`contracts.py` (formerly `acquisition.py`), `airspy_backend.py`,
`rtl_receiver.py`, `rtlsdr_backend.py` and `rtl_conditioning.py`.
Root-level imports are compatibility aliases of the same module objects.
The phase descriptions below retain their historical source names and
validation scope. The layout change does not qualify hardware, alter
acquisition algorithms or admit RTL test recordings to scientific analysis.

## Separation of responsibilities

Keep receiver control and sample transport outside the DSP engine. A future
acquisition interface should expose:

- `open(config)`: select and initialize one receiver and return immutable
  source metadata, including the selected serial number.
- `start()`: begin acquisition and make blocks available to the caller.
- `read_block()`: return normalized complex IQ samples plus the callback
  wall-clock and monotonic timestamps and loss-accounting information.
- `stop()` and `close()`: stop streaming and release receiver resources
  independently, preserving failures from both operations.

The DSP engine should consume `complex64` blocks and explicit effective sample
rate, center frequency, and frequency-axis correction. It should not import a
receiver's native library or assume a particular USB device. During the first
refactoring, the Airspy path must continue to produce the same samples and
scientific outputs as the current implementation.

## Phase 1 implementation

- `acquisition.py` contains the existing bounded queue, acquisition and
  cleanup errors, `SampleBlock` (tuple-compatible with the previous callback
  result), and the recorder-facing `Receiver` protocol.
- `airspy_backend.py` contains the Airspy ctypes binding, native callback,
  lifecycle, queue and source-metadata implementation. Opening is still
  performed by its constructor; `blocks(stop_requested)` starts the
  stream, yields queued blocks and implements the established stop/drain
  behavior.
- `station_log.py` preserves the existing timestamp and log formatting.
- `detector.py` consumes the source metadata through the adapter and
  retains compatibility imports for the previously defined public types.
  No receiver selection CLI or new config keys are introduced in this phase.

The callback still copies native complex64 samples before enqueueing and
records the same callback-end wall/monotonic timestamps and the controller
loss count. Queue diagnostics remain in effective DSP sample units.
The original Airspy metadata schema is intentionally unchanged. The protocol
does not yet accept sources whose controller loss count is unsupported:
the next phase must define explicit handling and avoid substituting an
exact zero for unknown loss. Serial selection, native/effective-rate
metadata and receiver-specific calibration are also still pending.
The synthetic source retains its existing independent tuple path.

The existing recorder, FFT/science configuration and output schemas are
unchanged. New hardware-free tests cover tuple compatibility, sample
ownership, timestamps, reported losses, exact legacy metadata and
compatibility imports; the existing fake-source main-path test now supplies
metadata through the receiver interface. Hardware tests remain necessary
before deploying this refactor. Do not copy just detector.py into an
existing installation: the extracted modules must accompany it.

Development validation (Linux x86_64, Python 3.11.18, NumPy 1.24.4,
SciPy 1.10.1, Matplotlib 3.7.5): full unittest discovery ran 382 tests
in 45.675 s, 373 passed and nine optional browser tests were skipped
(no Playwright); zero failures. Three new contract tests passed. AST
comparison against the input snapshot confirmed that Recorder, synth,
cleanup_resources, config validation/loading and atomic NPZ/JSON operations
are unchanged. This is not ARM64, USB, real-time or receiver validation.


## Phase 2 implementation

See [RTL-SDR conditioning](rtl-conditioning.md) for the fixed 1.152 MS/s
to 192 kS/s decimator, byte normalization, sample-center mapping,
coefficient provenance and offline replay. These modules are independent
of both the Airspy adapter and the detector: they do not acquire hardware,
change the existing science path or modify observation schemas.
The maintainer reported all eight conditioning tests passing on the
32-bit WPSD Raspberry Pi 3 and exact count/digest agreement on a real
two-second RTL-SDR V4 capture. See the conditioning document for evidence.

## Phase 3 implementation

See [RTL-SDR transport diagnostic](rtl-transport-diagnostic.md).
The native binding and transport expose a fixed-size owned raw-IQ queue,
driver-acknowledged settings/readback, native-operation return codes and
explicit sample accounting. The separate diagnostic consumes that queue
through Phase 2 conditioning. It stops on detected malformed callbacks,
overflow, native errors and timeout; no synthetic sample replacement.
The standard native callback does not include an ADC counter or precise
controller-loss count. The diagnostic records this as unsupported, not
zero. The standalone transport diagnostic does not produce observation data.
A ten-second real Blog V4 run on the separate Pi 3 passed the functional
gates; see the diagnostic document for the maintainer's reported evidence.

## Phase 4 implementation

See [RTL recorder test](rtl-recorder-test.md) for the separately guarded
recorder-facing bridge, configuration, nominal UTC convention,
native/effective accounting and read-only archive audit. The existing
FFT/window/overlap, normalization algorithm, thresholds and candidate
logic are unchanged. Airspy remains the default with its existing config
and source metadata. RTL test sessions have their own version and suffix;
no scientific rates or campaign admission are enabled. The reported Pi 3
first trial overflowed at 16 blocks and the second finite trial passed
the integrity audit at 32 blocks (peak 29). Combined serial processing
wall time exceeded nominal sample duration in both runs. See the Phase 4
test document for exact evidence and the intended Pi 4 qualification
sequence.

## Receiver-specific adapters

### Airspy HF+ Discovery

Use the native `libairspyhf` API. Record the library and firmware versions,
selected device serial, supported and actual sample rates, tuning frequency,
requested gain controls and their return codes, and the driver's reported
sample-loss count. Treat controller-reported losses as a separate category
from samples rejected by the application queue.

### RTL-SDR Blog V3/V4

Use `librtlsdr` in a separate adapter. Select devices by serial number rather
than enumeration order. Record tuner, driver/library version, actual sample
rate, center frequency, gain mode and selected gain, frequency correction,
and any loss or discontinuity indicators the API actually provides.

RTL-SDR should not be assumed to provide the current Airspy path's 192 kS/s
stream directly. Acquire at a supported higher rate, apply a validated
low-pass anti-alias filter with passband covering the analyzed band and a
documented transition band, then decimate to the DSP input rate. Record the
input/output rates, rational decimation ratio, filter design/version, and
filter parameters in session metadata. Verify passband ripple, alias
rejection, timing, and CPU cost before using this path for observations.

### Optional SoapySDR

Consider SoapySDR only as a later optional adapter. Keep it out of the
Airspy/RTL-SDR core dependencies, and preserve the same source metadata and
loss-reporting distinctions. Do not silently route all receivers through a
generic API if that hides device-specific controls or error semantics.

## Common block and metadata contract

Each delivered block should describe:

- normalized complex IQ samples and the scale convention used;
- actual input and effective DSP sample rates;
- tuned center frequency and unapplied frequency-axis correction;
- wall-clock and monotonic callback timestamps, without silently rewriting
  the existing timestamp policy;
- device model, serial, firmware, native library/driver version, and
  receiver-specific gain/calibration settings;
- controller-reported dropped samples, application-discarded samples,
  queued-but-pending samples, estimated loss if a defensible estimate exists,
  and an explicit unknown-loss indication otherwise.

Do not label an estimate as exact. A receiver that cannot report precise
sample loss must say so in its metadata and health records.

## Calibration and compatibility

Keep hardware tuning, receiver calibration, and DSP frequency-axis correction
as distinct concepts. Record which correction was applied and at which stage.
Preserve the amplitude normalization and effective sample rate expected by the
existing FFT engine; do not claim calibrated dBFS or gain equivalence between
different receivers without measurements.

Any decimator or other conditioning stage must be versioned and recorded. Its
output must be tested against deterministic tones, broadband noise, weak
signals near the analyzed band edges, and out-of-band interferers.

## Implementation and validation sequence

1. Define and test the common acquisition contract with a fake source.
2. Wrap the current Airspy code without changing its default data path.
3. Compare output timestamps, spectra, loss events, and observation-file
   schemas against the existing regression baseline.
4. Implement and test a standalone RTL-SDR transport and conditioning
   diagnostic, then validate real hardware, loss semantics and the Raspberry
   Pi CPU budget before admitting it to the recorder.
5. Consider SoapySDR separately and only if it preserves access to required
   controls and diagnostics.

Live observation files and original live detections must remain immutable.
Future offline reprocessing should write versioned results to a separate
location with source-session and source-file provenance.
