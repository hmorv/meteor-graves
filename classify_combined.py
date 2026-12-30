#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.analysis.classify_combined."""
import sys

from meteor_graves.analysis import classify_combined as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
