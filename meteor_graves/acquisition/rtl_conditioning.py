"""Streaming, versioned conditioning for the nominal RTL-SDR 1.152 MS/s path.

This module is independent of the receiver and recorder. It does not claim
hardware timing accuracy or calibrated amplitude equivalence with Airspy.
"""
import hashlib
from typing import NamedTuple

import numpy as np
from scipy.signal import upfirdn


INPUT_RATE = 1_152_000
OUTPUT_RATE = 192_000
DECIMATION = 6
PASSBAND_HZ = 40_000
STOPBAND_HZ = 96_000
FILTER_VERSION = "rtl-1152k-192k-fir-v1"

# Offline design: scipy.signal.firwin(109, 68000, fs=1152000,
# window=("kaiser", 7.85726)), rounded once to float32. Keeping the
# coefficients fixed avoids changes on different SciPy/ARM installations.
_TAPS = np.array((
    1.4555796042259317e-05, 1.9153159882989712e-05, 1.714097561489325e-05, 3.824446594080655e-06,
    -2.4329929146915674e-05, -6.795772060286254e-05, -0.00012318094377405941, -0.00018061959417536855,
    -0.00022553482267539948, -0.0002394726761849597, -0.0002035066281678155, -0.00010280275455443189,
    6.818097608629614e-05, 0.00030091049848124385, 0.0005696647567674518, 0.0008313280413858593,
    0.001028996892273426, 0.0010997101198881865, 0.0009857852710410953, 0.000648335088044405,
    8.07156611699611e-05, -0.0006808828329667449, -0.0015525725902989507, -0.0024060169234871864,
    -0.0030811058823019266, -0.003407818963751197, -0.0032352085690945387, -0.0024636494927108288,
    -0.0010750966612249613, 0.0008445896091870964, 0.0030969027429819107, 0.0053798179142177105,
    0.007316709030419588, 0.008503874763846397, 0.008572127670049667, 0.007254781201481819,
    0.0044521139934659, 0.00028147350531071424, -0.004897068254649639, -0.010487105697393417,
    -0.0156979039311409, -0.01962057128548622, -0.021331535652279854, -0.020011715590953827,
    -0.015066157095134258, -0.006227522157132626, 0.006372380536049604, 0.022175483405590057,
    0.04022183641791344, 0.05922582373023033, 0.07769733667373657, 0.09409457445144653,
    0.10699012130498886, 0.11522965133190155, 0.11806286871433258, 0.11522965133190155,
    0.10699012130498886, 0.09409457445144653, 0.07769733667373657, 0.05922582373023033,
    0.04022183641791344, 0.022175483405590057, 0.006372380536049604, -0.006227522157132626,
    -0.015066157095134258, -0.020011715590953827, -0.021331535652279854, -0.01962057128548622,
    -0.0156979039311409, -0.010487105697393417, -0.004897068254649639, 0.00028147350531071424,
    0.0044521139934659, 0.007254781201481819, 0.008572127670049667, 0.008503874763846397,
    0.007316709030419588, 0.0053798179142177105, 0.0030969027429819107, 0.0008445896091870964,
    -0.0010750966612249613, -0.0024636494927108288, -0.0032352085690945387, -0.003407818963751197,
    -0.0030811058823019266, -0.0024060169234871864, -0.0015525725902989507, -0.0006808828329667449,
    8.07156611699611e-05, 0.000648335088044405, 0.0009857852710410953, 0.0010997101198881865,
    0.001028996892273426, 0.0008313280413858593, 0.0005696647567674518, 0.00030091049848124385,
    6.818097608629614e-05, -0.00010280275455443189, -0.0002035066281678155, -0.0002394726761849597,
    -0.00022553482267539948, -0.00018061959417536855, -0.00012318094377405941, -6.795772060286254e-05,
    -2.4329929146915674e-05, 3.824446594080655e-06, 1.714097561489325e-05, 1.9153159882989712e-05,
    1.4555796042259317e-05,
), dtype=np.float32)
_TAPS.setflags(write=False)
FILTER_LENGTH = len(_TAPS)
GROUP_DELAY_INPUT_SAMPLES = (FILTER_LENGTH - 1) // 2


def filter_coefficients():
    """Return an independent copy of the exact fixed FIR coefficients."""
    return _TAPS.copy()


def conditioning_metadata():
    return {
        "filter_version": FILTER_VERSION,
        "input_sample_rate": INPUT_RATE,
        "effective_sample_rate": OUTPUT_RATE,
        "decimation_factor": DECIMATION,
        "passband_hz": PASSBAND_HZ,
        "stopband_hz": STOPBAND_HZ,
        "filter_taps": FILTER_LENGTH,
        "group_delay_input_samples": GROUP_DELAY_INPUT_SAMPLES,
        "filter_sha256_le_float32": hashlib.sha256(
            _TAPS.astype("<f4", copy=False).tobytes()).hexdigest(),
        "iq_normalization": "(unsigned interleaved I,Q - 127.5) / 128",
        "startup_policy": "only full-support causal FIR outputs; no padding",
        "end_policy": "no synthesized filter tail",
    }


def normalize_u8_iq(payload):
    """Convert interleaved unsigned I,Q bytes to independently owned complex64."""
    raw = np.frombuffer(payload, dtype=np.uint8)
    if raw.size % 2:
        raise ValueError("RTL-SDR IQ payload must contain complete I,Q pairs")
    values = raw.astype(np.float32)
    values -= np.float32(127.5)
    values *= np.float32(1 / 128)
    return values.view(np.complex64)


class ConditionedBlock(NamedTuple):
    samples: np.ndarray
    first_input_center_index: int | None
    input_end_index: int  # exclusive, cumulative since reset

    @property
    def effective_end_offset_s(self):
        """Offset to add to the raw callback-end timestamp for Recorder.

        The sample clock is defined on a grid; end means exclusive end of
        the effective output block, with the FIR group delay removed.
        A real receiver must separately account for USB/callback latency.
        """
        if self.first_input_center_index is None:
            return None
        effective_end = self.first_input_center_index + len(self.samples) * DECIMATION
        return (effective_end - self.input_end_index) / INPUT_RATE


class StreamingDecimator:
    """Fixed integer decimator with FIR history and a persistent sample phase.

    Output sample n is a causal convolution at an input index divisible by
    DECIMATION, and represents input center index n - GROUP_DELAY. We
    discard outputs lacking full real input history. The caller must reset
    at a known discontinuity and may never bridge unknown loss histories.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self._history = np.empty(0, dtype=np.complex64)
        self.input_count = 0

    def process(self, samples):
        if not isinstance(samples, np.ndarray) or samples.ndim != 1 or samples.dtype != np.complex64:
            raise ValueError("Expected one-dimensional complex64 IQ")
        start = self.input_count
        end = start + len(samples)
        if not len(samples):
            return ConditionedBlock(np.empty(0, np.complex64), None, end)

        combined = np.concatenate((self._history, samples))
        origin = start - len(self._history)
        # Keep enough real history for the complete FIR plus any phase trim.
        aligned = origin + (-origin % DECIMATION)
        earliest = max(start, FILTER_LENGTH - 1)
        first = earliest + (-earliest % DECIMATION)
        result = np.empty(0, np.complex64)
        center = None

        if first < end:
            if first - aligned < FILTER_LENGTH - 1:
                raise RuntimeError("Insufficient decimator FIR history")
            count = (end - 1 - first) // DECIMATION + 1
            base = upfirdn(_TAPS, combined[aligned-origin:], down=DECIMATION)
            offset = (first - aligned) // DECIMATION
            # Copy so the returned block does not retain extra convolution tail.
            result = base[offset:offset+count].astype(np.complex64, copy=True)
            if len(result) != count:
                raise RuntimeError("Decimator output count mismatch")
            center = first - GROUP_DELAY_INPUT_SAMPLES

        history_length = FILTER_LENGTH - 1 + DECIMATION - 1
        self._history = combined[-history_length:].copy()
        self.input_count = end
        return ConditionedBlock(result, center, end)
