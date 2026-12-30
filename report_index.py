"""Compatibility entry point for meteor_graves.reporting.report_index."""
import sys

from meteor_graves.reporting import report_index as _implementation

sys.modules[__name__] = _implementation
