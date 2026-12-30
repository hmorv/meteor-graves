"""Compatibility entry point for meteor_graves.reporting.report_assets."""
import sys

from meteor_graves.reporting import report_assets as _implementation

sys.modules[__name__] = _implementation
