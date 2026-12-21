# Proposed multi-SDR architecture

**Status:** proposal only. This document does not add a receiver backend or
change the current acquisition or DSP behavior.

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
4. Implement an RTL-SDR adapter only after its rate, filtering, loss
   semantics, and Raspberry Pi CPU budget are validated.
5. Consider SoapySDR separately and only if it preserves access to required
   controls and diagnostics.

Live observation files and original live detections must remain immutable.
Future offline reprocessing should write versioned results to a separate
location with source-session and source-file provenance.
