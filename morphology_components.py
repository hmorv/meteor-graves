#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.analysis.morphology_components."""
import sys

from meteor_graves.analysis import morphology_components as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
