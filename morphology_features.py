#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.analysis.morphology_features."""
import sys

from meteor_graves.analysis import morphology_features as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
