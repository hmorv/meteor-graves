"""Compatibility entry point for meteor_graves.reporting.report_suggestions."""
import sys

from meteor_graves.reporting import report_suggestions as _implementation

sys.modules[__name__] = _implementation
