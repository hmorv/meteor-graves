#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.analysis.prepare_independent_v03_review."""
import sys

from meteor_graves.analysis import prepare_independent_v03_review as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
