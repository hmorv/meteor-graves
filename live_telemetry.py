#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.monitoring.live_telemetry."""
import sys

from meteor_graves.monitoring import live_telemetry as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
