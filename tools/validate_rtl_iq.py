#!/usr/bin/env python3
"""Read an offline raw RTL IQ file; never open a receiver or modify the file."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from rtl_conditioning import (
    conditioning_metadata, normalize_u8_iq, StreamingDecimator, DECIMATION,
)


def replay(path, chunk_bytes=262144, expected_sha256=None):
    if chunk_bytes < 2 or chunk_bytes % 2:
        raise ValueError("chunk_bytes must be a positive even integer")
    path = Path(path)
    before = path.stat()
    if not path.is_file() or before.st_size == 0 or before.st_size % 2:
        raise ValueError("Require a nonempty raw file containing complete IQ pairs")
    decimator = StreamingDecimator()
    digest = hashlib.sha256()
    outputs = 0
    source_bytes = 0
    rail_codes = 0
    power = 0.0
    first_center = last_center = None
    start = time.perf_counter()
    with path.open("rb") as stream:
        while payload := stream.read(chunk_bytes):
            digest.update(payload)
            source_bytes += len(payload)
            codes = np.frombuffer(payload, dtype=np.uint8)
            rail_codes += int(np.count_nonzero((codes == 0) | (codes == 255)))
            block = decimator.process(normalize_u8_iq(payload))
            if len(block.samples):
                if first_center is None:
                    first_center = block.first_input_center_index
                elif block.first_input_center_index != last_center + DECIMATION:
                    raise RuntimeError("Conditioned sample index discontinuity")
                last_center = block.first_input_center_index + (len(block.samples)-1)*DECIMATION
                outputs += len(block.samples)
                power += float(np.sum(np.abs(block.samples)**2, dtype=np.float64))
    elapsed = time.perf_counter() - start
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (
            after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError("Source file changed during replay")
    if source_bytes != before.st_size:
        raise ValueError("Source file size changed during replay")
    if expected_sha256 and digest.hexdigest() != expected_sha256.lower():
        raise ValueError("Source SHA-256 does not match expected value")
    return {
        "source_file": str(path),
        "source_sha256": digest.hexdigest(),
        "source_bytes": source_bytes,
        "raw_complex_samples": source_bytes // 2,
        "output_complex_samples": outputs,
        "first_input_center_index": first_center,
        "last_input_center_index": last_center,
        "adc_rail_code_fraction": rail_codes / source_bytes,
        "output_rms_normalized": (power / outputs)**0.5 if outputs else None,
        "offline_processing_seconds": elapsed,
        "conditioning": conditioning_metadata(),
        "scope": "offline conditioning replay only; no RF or USB timing validation",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_iq", type=Path)
    parser.add_argument("--chunk-bytes", type=int, default=262144)
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    print(json.dumps(replay(args.input_iq, args.chunk_bytes,
                            args.expected_sha256), indent=2))


if __name__ == "__main__":
    main()
