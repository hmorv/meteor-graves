#!/usr/bin/env python3
"""Compatibility entry point for meteor_graves.reporting.review."""
import sys

if __name__ == "__main__":
    from runpy import run_module

    run_module("meteor_graves.reporting.review", run_name="__main__", alter_sys=True)
else:
    from meteor_graves.reporting import review as _implementation

    sys.modules[__name__] = _implementation
