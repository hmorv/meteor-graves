#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.synchronization.remote_observation_sync."""
import sys

from meteor_graves.synchronization import remote_observation_sync as _implementation

if __name__ == "__main__":
    sys.exit(_implementation.main())
else:
    sys.modules[__name__] = _implementation
