#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.reporting.update_reports."""
import sys

from meteor_graves.reporting import update_reports as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
