"""Compatibility entry point for meteor_graves.reporting.report_v3."""
import sys

from meteor_graves.reporting import report_v3 as _implementation

sys.modules[__name__] = _implementation
